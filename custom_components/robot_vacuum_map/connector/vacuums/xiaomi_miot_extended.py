"""What Robot Vacuum Map adds to Better's reading of the Xiaomi map payload (`xiaomi_miot.py`).

The Xiaomi Robot Vacuum S20+ (xiaomi.vacuum.b108gl) publishes, beside its cloud map, the restricted areas and
walls set in the Xiaomi app as properties 2-11 and 2-12, and marks the points of its trajectory it mopped. The
functions here put those into the map payload, in the shape vacuum_map_parser_xiaomi reads, and draw the mop
runs the parser cannot, as the S20+ was confirmed to need. `vacuum_xiaomi_extended.py` calls them.

The restricted areas, walls and trajectory reading were ported from xiaomi_miot_enrichment.py in upstream pull
request #750, by almirus.
"""

from __future__ import annotations

import base64
import contextlib
import json
import logging
import math
import re
import zlib
from typing import Any

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from PIL.Image import Transpose
from vacuum_map_parser_base.config.color import ColorsPalette, SupportedColor
from vacuum_map_parser_base.config.drawable import Drawable
from vacuum_map_parser_base.config.size import Size, Sizes
from vacuum_map_parser_base.image_generator import ImageGenerator
from vacuum_map_parser_base.map_data import MapData, Path, Point

from .xiaomi_miot import _IV, _TRAJECTORY_RECORD, _inflate, decode_trajectory

_LOGGER = logging.getLogger(__name__)

# --- the dock ----------------------------------------------------------------------------------------------


def charger_position(payload: dict[str, Any]) -> dict[str, Any] | None:
    """The dock's position in the map payload, in the shape of the vacuum-position property.

    Its yaw goes in radians, as `vacuum_position` gives it, from the milliradians of pile_yaw. A real S20+ reported a pile_yaw of 1753, 100.4°, while it
    sat docked facing 99.6°.
    """
    if not payload.get("have_pile"):
        return None
    try:
        x, y = float(payload["pile_x"]), float(payload["pile_y"])
    except (KeyError, TypeError, ValueError):
        return None
    try:
        yaw = float(payload.get("pile_yaw", 0)) / 1000
    except (TypeError, ValueError):
        yaw = 0
    return {"x": x, "y": y, "yaw": yaw}


def on_the_dock(payload: dict[str, Any]) -> dict[str, Any]:
    """The payload with the robot drawn on its dock, facing the way the dock does; as it was without a dock."""
    if (dock := charger_position(payload)) is None:
        return payload
    return {**payload, "position": dock}


# --- cloud objects -----------------------------------------------------------------------------------------


def cloud_object_index(value: Any) -> int | None:
    """The index a property gives the cloud object it names: the b108gl moves it each time the object changes.

    Only the JSON form carries one; a bare name or path has none.
    """
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return None
    if not isinstance(value, dict):
        return None
    index = value.get("index")
    if isinstance(index, int) and not isinstance(index, bool):
        return index
    return None


def redacted(value: Any, *identifiers: Any) -> Any:
    """A property value with the account and device ids taken out, as object names carry both."""
    if not isinstance(value, str):
        return value
    for identifier in identifiers:
        if identifier:
            value = re.sub(rf"\b{re.escape(str(identifier))}\b", "**REDACTED**", value)
    return value


# --- mop runs ----------------------------------------------------------------------------------------------

# The trajectory record marker of a point the robot mopped; 2 is a point it only swept.
TRAJECTORY_MOP_POINT = 0x03
# A mop run breaks where two of its points lie further apart than this, in millimetres, and a run shorter than
# MIN_MOP_RUN_POINTS is not drawn.
MAX_MOP_RUN_GAP = 500
MIN_MOP_RUN_POINTS = 3


def mopped(raw: bytes, key: bytes | None) -> list[bool]:
    """Whether the robot mopped each point `decode_trajectory` reads from the same object, in the same order.

    Better's decoder reads the points without their markers; this one finds the same records again and keeps
    the marker. The two agree on what a record is, so the lists line up.
    """
    points = decode_trajectory(raw, key)
    if not points:
        return []
    data = _records(raw, key)
    flags: list[bool] = []
    i = 0
    for point in points:
        while i + _TRAJECTORY_RECORD.size <= len(data):
            marker, x, y = _TRAJECTORY_RECORD.unpack_from(data, i)
            if (x, y) == (point["x"], point["y"]) and marker in (2, TRAJECTORY_MOP_POINT):
                flags.append(marker == TRAJECTORY_MOP_POINT)
                i += _TRAJECTORY_RECORD.size
                break
            i += 1
        else:
            return []
    return flags


def _records(raw: bytes, key: bytes | None) -> bytes:
    """The trajectory's records as `decode_trajectory` reads them, unwrapped and inflated."""
    try:
        raw = base64.b64decode(json.loads(raw)["data"])
    except (ValueError, KeyError, TypeError):
        with contextlib.suppress(ValueError):
            raw = base64.b64decode(raw, validate=True)
    data = _inflate(raw)
    if data is None and key is not None and raw and len(raw) % AES.block_size == 0:
        try:
            data = _inflate(unpad(AES.new(key, AES.MODE_CBC, _IV).decrypt(raw), AES.block_size))
        except ValueError:
            data = None
    return raw if data is None else data


def mop_runs(points: list[dict[str, Any]], flags: list[bool]) -> list[list[Point]]:
    """The mopped points, split into the runs the robot mopped them in.

    A run ends at a point the robot did not mop, or where two mopped points lie more than MAX_MOP_RUN_GAP
    apart. Runs of fewer than MIN_MOP_RUN_POINTS points are dropped.
    """
    runs: list[list[Point]] = []
    run: list[Point] = []

    def end_run() -> None:
        if len(run) >= MIN_MOP_RUN_POINTS:
            runs.append(run.copy())
        run.clear()

    for point, mop in zip(points, flags, strict=False):
        if not mop:
            end_run()
            continue
        current = Point(point["x"], point["y"])
        if run and math.hypot(current.x - run[-1].x, current.y - run[-1].y) > MAX_MOP_RUN_GAP:
            end_run()
        run.append(current)
    end_run()
    return runs


# The transposes the image generator rotates a map by, for the rotations it does exactly, and the transposes
# that undo them.
_ROTATE = {90: Transpose.ROTATE_90, 180: Transpose.ROTATE_180, 270: Transpose.ROTATE_270}
_UNROTATE = {90: Transpose.ROTATE_270, 180: Transpose.ROTATE_180, 270: Transpose.ROTATE_90}


def draw_mop_runs(
    map_data: MapData, runs: list[list[Point]], drawables: list[Drawable], sizes: Sizes, palette: ColorsPalette
) -> None:
    """Draw each mop run as a line of its own, on the image the parser drew.

    The parser would join every mopped point into one line, across the gaps between runs. For a quarter turn
    the rotation is undone first, which a transpose does exactly, so the runs land on the same pixels as the
    path, and then redone. Point.rotated() would put them a pixel off, because it maps x to w - x where a
    transpose maps it to w - 1 - x. Any other angle the parser rotates by resampling, which no transpose undoes,
    so there the points are rotated instead.
    """
    if not runs:
        return
    map_data.mop_path = Path(sum(len(run) for run in runs), 1, 0, runs)
    image = map_data.image
    if Drawable.MOP_PATH not in drawables or image is None or image.is_empty:
        return

    width = int(sizes.get_size(Size.MOP_PATH_WIDTH))
    color = palette.get_color(SupportedColor.MOP_PATH)
    rotation = image.dimensions.rotation

    def to_image(point: Point) -> Point:
        point = point.to_img(image.dimensions)
        if rotation and rotation not in _UNROTATE:
            point = point.rotated(image.dimensions)
        return point

    def draw_runs(draw) -> None:
        for run in runs:
            start = to_image(run[0])
            for point in run[1:]:
                end = to_image(point)
                draw.line([start.x, start.y, end.x, end.y], width=width, fill=color)
                if width > 4:
                    radius = width / 2
                    draw.pieslice(
                        ((end.x - radius, end.y - radius), (end.x + radius, end.y + radius)),
                        0, 360, outline=color, fill=color,
                    )
                start = end

    if rotation in _UNROTATE:
        image.data = image.data.transpose(_UNROTATE[rotation])
    ImageGenerator._draw_on_new_layer(image, draw_runs, ImageGenerator._use_transparency(color))
    if rotation in _ROTATE:
        image.data = image.data.transpose(_ROTATE[rotation])


# --- restricted areas and walls ----------------------------------------------------------------------------

# The keys an object may list restricted areas or walls under, and the keys a region may list its points
# under, as upstream pull request #750 reads them, with fb_point added, the key vacuum_map_parser_xiaomi reads
# an area's corners from, and forbidden_regions, the key a real S20+ lists its areas under in 2-11.
_REGION_LIST_KEYS = (
    "areas", "forbidden_regions", "zones", "regions", "walls", "restricted_areas", "restricted_walls", "value",
)
_POINT_LIST_KEYS = ("points", "fb_point", "area_points", "region_points", "wall_points", "coordinates", "vertices")
# The fb_attr value marking an area as no-mop rather than no-go, as vacuum_map_parser_xiaomi reads it.
_FB_ATTR_NO_MOP = 1


def with_restricted_regions(payload: dict[str, Any], areas: Any, walls: Any) -> dict[str, Any]:
    """The map payload with the restricted areas and walls the properties list in place of the map's own.

    They go into "fb_regions", the forbidden regions vacuum_map_parser_xiaomi draws. Each area becomes a region
    of four corners, no-mop where its fb_attr says so and no-go otherwise, and each wall a region of type
    "wall", whose ends the parser reads from its first and third points.

    A real S20+ carries the same areas in its map, as "fb_regions", and the same walls, as "fb_walls". The
    properties are read at every update and the map only as of its last upload, so where a property lists its
    regions, even none, they replace the map's own: an area removed in the app goes at once. Where it cannot be
    read, the map's stay. With nothing to add or replace, the payload comes back as it was.
    """
    area_regions = [{"type": _area_type(item), "points": corners} for item, corners in _regions(areas, 4)]
    wall_regions = [{"type": "wall", "points": [ends[0], ends[0], ends[1], ends[1]]} for _, ends in _regions(walls, 2)]
    replace_areas = bool(area_regions) or _lists_regions(areas)
    replace_walls = bool(wall_regions) or _lists_regions(walls)

    existing = payload.get("fb_regions")
    if not isinstance(existing, list):
        existing = []
    kept = [
        region for region in existing
        if not ((replace_areas and _is_map_area(region)) or (replace_walls and _is_map_wall(region)))
    ]
    drop_walls = replace_walls and bool(payload.get("fb_walls"))
    if not area_regions and not wall_regions and kept == existing and not drop_walls:
        return payload

    updated = {**payload, "fb_regions": [*kept, *area_regions, *wall_regions]}
    if drop_walls:
        updated["fb_walls"] = []
    return updated


def _regions(value: Any, corners: int) -> list[tuple[Any, list[dict[str, float]]]]:
    """Each region a restricted area or wall property lists, with its points."""
    return [
        (item, points) for item in _region_items(value, corners)
        if (points := _region_points(item, corners)) is not None
    ]


def _lists_regions(value: Any) -> bool:
    """Whether a property's value is a list of regions, even an empty one."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return False
    if isinstance(value, dict):
        return any(isinstance(value.get(key), list) for key in _REGION_LIST_KEYS)
    return isinstance(value, list)


def _is_map_area(region: Any) -> bool:
    return isinstance(region, dict) and ("fb_point" in region or region.get("type") in ("no_go", "no_mop"))


def _is_map_wall(region: Any) -> bool:
    return isinstance(region, dict) and region.get("type") == "wall"


def _area_type(item: Any) -> str:
    if isinstance(item, dict) and item.get("fb_attr") == _FB_ATTR_NO_MOP:
        return "no_mop"
    return "no_go"


def _region_items(value: Any, corners: int) -> list[Any]:
    """A property's value split into one item per region.

    The value may be JSON text, a list of regions, one flat list of numbers holding them all, or an object
    listing them under one of _REGION_LIST_KEYS. An object that lists none stands for one region itself.
    """
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    if isinstance(value, dict):
        for key in _REGION_LIST_KEYS:
            if key in value and (items := _region_items(value[key], corners)):
                return items
        return [value]
    if isinstance(value, list):
        size = corners * 2
        if value and len(value) % size == 0 and _pairs(value) is not None:
            return [value[index : index + size] for index in range(0, len(value), size)]
        return value
    return []


def _region_points(item: Any, corners: int) -> list[dict[str, float]] | None:
    """One region read into its points, or None without `corners` of them.

    A region is an object with its points as x0, y0, x1, y1 and so on, an area's two opposite corners as x1,
    y1, x2, y2, or its points under one of _POINT_LIST_KEYS. Or it is a list, of the points or of their
    coordinates one after another.
    """
    if isinstance(item, dict):
        keys = [f"{axis}{index}" for index in range(corners) for axis in "xy"]
        if all(key in item for key in keys):
            return _pairs([item[key] for key in keys])
        if corners == 4 and all(key in item for key in ("x1", "y1", "x2", "y2")):
            x1, y1, x2, y2 = (_number(item[key]) for key in ("x1", "y1", "x2", "y2"))
            if None in (x1, y1, x2, y2):
                return None
            return [{"x": x1, "y": y1}, {"x": x2, "y": y1}, {"x": x2, "y": y2}, {"x": x1, "y": y2}]
        for key in _POINT_LIST_KEYS:
            if key in item and (points := _region_points(item[key], corners)):
                return points
        return None
    if not isinstance(item, (list, tuple)):
        return None
    if len(item) == corners * 2 and (points := _pairs(item)) is not None:
        return points
    points = [_point(value) for value in item[:corners]]
    if len(points) < corners or None in points:
        return None
    return points


def _point(value: Any) -> dict[str, float] | None:
    if isinstance(value, dict):
        x = _number(_first(value, "x", "pos_x", "x0"))
        y = _number(_first(value, "y", "pos_y", "y0"))
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        x, y = _number(value[0]), _number(value[1])
    else:
        return None
    if x is None or y is None:
        return None
    return {"x": x, "y": y}


def _pairs(values: list[Any]) -> list[dict[str, float]] | None:
    """Coordinates listed one after another, read into points."""
    numbers = [_number(value) for value in values]
    if len(numbers) % 2 or None in numbers:
        return None
    return [{"x": x, "y": y} for x, y in zip(numbers[::2], numbers[1::2], strict=True)]


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first(data: dict[str, Any], *keys: str) -> Any:
    return next((data[key] for key in keys if key in data), None)


# --- the qv41cn's unreachable pixels -----------------------------------------------------------------------

# Models that mark unreachable pixels with 2 in their additional map layer (#178).
UNREACHABLE_LAYER_MODELS = ("xiaomi.vacuum.qv41cn",)


def mask_unreachable(payload: dict[str, Any]) -> dict[str, Any]:
    """The payload with the pixels its additional layer marks unreachable cleared, keeping the walls."""
    try:
        width, height = payload["width"], payload["height"]
        if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
            return payload
        pixels = zlib.decompress(base64.b64decode(payload["map_data"], validate=True))
        extra = zlib.decompress(base64.b64decode(payload["additional_map_data"], validate=True))
        if len(pixels) != width * height or len(extra) != len(pixels):
            return payload
        # The Xiaomi JSON parser treats values above 63 as walls.
        masked = bytes(0 if flag == 2 and value <= 63 else value for value, flag in zip(pixels, extra, strict=True))
        return {**payload, "map_data": base64.b64encode(zlib.compress(masked)).decode("ascii")}
    except (TypeError, ValueError, KeyError, zlib.error):
        _LOGGER.debug("Could not apply the additional map layer")
        return payload
