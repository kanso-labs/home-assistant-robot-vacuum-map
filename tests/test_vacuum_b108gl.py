"""The S20+ (b108gl) drawn as Robot Vacuum Map draws it on top of Better (`vacuum_xiaomi_extended.py`).

Its restricted areas and walls as 2-11 and 2-12 list them, the robot on its dock while docked, each mop run
as a line of its own, the map and trajectory downloaded only when their index moves, and the raw properties
in diagnostics. Most cases run on what a real S20+ gave: `tests/fixtures/b108gl` holds its map, decrypted,
and the properties of two diagnostics downloads taken during one clean, with the room names replaced and
the object names redacted as diagnostics gave them. The cloud and the vacuum are the fakes of
`test_xiaomi_live_data.py`.
"""

from __future__ import annotations

import base64
import json
import math
import struct
import zlib
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from vacuum_map_parser_base.config.color import ColorsPalette, SupportedColor
from vacuum_map_parser_base.config.drawable import Drawable
from vacuum_map_parser_base.config.image_config import ImageConfig
from vacuum_map_parser_base.config.size import Size, Sizes
from vacuum_map_parser_base.map_data import Point

from custom_components.robot_vacuum_map.connector.utils.exceptions import FailedMapParseException
from custom_components.robot_vacuum_map.connector.vacuums.base.model import VacuumConfig
from custom_components.robot_vacuum_map.connector.vacuums.vacuum_xiaomi_extended import (
    ExtendedXiaomiCloudVacuum,
)
from custom_components.robot_vacuum_map.connector.vacuums.xiaomi_miot_extended import (
    charger_position,
    mop_runs,
    mopped,
    with_restricted_regions,
)

from .conftest import make_device
from .fake_miio import FakeLanVacuum, lan_vacuum
from .test_vacuum_xiaomi import DEVICE_ID, USER_ID, encrypt_xiaomi_map
from .test_xiaomi_live_data import TOKEN, Cloud

B108GL = "xiaomi.vacuum.b108gl"
SWEEPING, CHARGED = 4, 8
FIXTURES = Path(__file__).parent / "fixtures" / "b108gl"
CAPTURED_MAP = json.loads((FIXTURES / "map.json").read_text())
CAPTURE_SWEEPING, CAPTURE_GOING_HOME = json.loads((FIXTURES / "captures.json").read_text())
# The same S20+ on 0.13.1, with two no-go areas, two no-mop areas and two virtual walls set in the Xiaomi app.
# The map lists the same areas and walls as 2-11 and 2-12 do, as fb_regions and fb_walls.
RESTRICTED = json.loads((FIXTURES / "restricted.json").read_text())
RESTRICTED_NO_GO = [
    [1220, 85, 1220, -3475, 2560, -3475, 2560, 85],
    [-3405, -1030, -3405, -2305, -2130, -2305, -2130, -1030],
]
RESTRICTED_NO_MOP = [
    [-3585, -3650, -3585, -4925, -2310, -4925, -2310, -3650],
    [-90, -4255, -90, -5530, 1185, -5530, 1185, -4255],
]
RESTRICTED_WALLS = [[-1960, -9090, -1935, -7635], [480, -7705, 2880, -7705]]


def make_vacuum(cloud: Cloud, model: str = B108GL, **config: Any) -> ExtendedXiaomiCloudVacuum:
    return ExtendedXiaomiCloudVacuum(VacuumConfig(**{
        "connector": cloud.connector,
        "device_info": make_device(model=model, device_id=DEVICE_ID, user_id=USER_ID),
        "server": "de",
        "device_id": DEVICE_ID,
        "host": "192.168.1.50",
        "token": TOKEN,
        "model": model,
        "palette": ColorsPalette(),
        "drawables": list(Drawable),
        "image_config": ImageConfig(),
        "sizes": Sizes(),
        "texts": [],
        **config,
    }))


def captured(properties: dict[str, Any]) -> dict[tuple[int, int], Any]:
    """Captured properties as the vacuum answers them, with the redacted ids put back."""
    return {
        tuple(int(part) for part in key.split("-")): (
            value.replace("**REDACTED**/**REDACTED**", f"{USER_ID}/{DEVICE_ID}") if isinstance(value, str) else value
        )
        for key, value in properties.items()
    }


async def updated(vacuum: ExtendedXiaomiCloudVacuum, lan: FakeLanVacuum):
    with lan_vacuum(lan):
        assert await vacuum.should_update_map()
        map_data, _ = await vacuum.get_map()
    return map_data


def as_lists(regions: list[Any]) -> list[list[float]]:
    return [region.as_list() for region in regions]


# --- a captured clean ----------------------------------------------------------------------------------------


def capture_cloud(capture: dict[str, Any]) -> Cloud:
    return Cloud({"3": encrypt_xiaomi_map(json.dumps(CAPTURED_MAP), B108GL, DEVICE_ID),
                  "1": capture["trajectory"].encode()})


@pytest.mark.parametrize(
    ("capture", "points", "mop_run_lengths"),
    [(CAPTURE_SWEEPING, 139, [125]), (CAPTURE_GOING_HOME, 218, [189])],
    ids=["sweeping", "going home"],
)
async def test_draws_a_captured_clean(capture: dict[str, Any], points: int, mop_run_lengths: list[int]) -> None:
    """The real map, path, mop run and position come out as the robot had them."""
    cloud = capture_cloud(capture)

    map_data = await updated(make_vacuum(cloud), FakeLanVacuum(B108GL, properties=captured(capture["properties"])))

    assert len(map_data.rooms) == 11
    assert (map_data.charger.x, map_data.charger.y) == (200, 134)
    assert len(map_data.path.path[0]) == points
    assert [len(run) for run in map_data.mop_path.path] == mop_run_lengths
    x, y, yaw = json.loads(capture["properties"]["7-4"])["position"]
    assert (map_data.vacuum_position.x, map_data.vacuum_position.y) == (x, y)
    assert map_data.vacuum_position.a == pytest.approx(math.degrees(yaw / 1000))


async def test_puts_the_robot_on_the_captured_dock_once_charged() -> None:
    """Docked, the robot sits on the real dock, facing the way it does, with no path left over (#86)."""
    cloud = capture_cloud(CAPTURE_GOING_HOME)
    properties = {**captured(CAPTURE_GOING_HOME["properties"]), (2, 1): CHARGED}

    map_data = await updated(make_vacuum(cloud), FakeLanVacuum(B108GL, properties=properties))

    assert cloud.downloaded() == ["3"]
    assert map_data.path is None
    assert map_data.mop_path is None
    assert (map_data.vacuum_position.x, map_data.vacuum_position.y) == (200, 134)
    # The dock's pile_yaw, 1753, is 100.4 degrees in milliradians.
    assert map_data.vacuum_position.a == pytest.approx(math.degrees(1.753))


# --- restricted areas and walls --------------------------------------------------------------------------------


async def restricted(overrides: dict[tuple[int, int], Any] | None = None):
    """The captured map, with the captured 2-11, 2-12 and 7-4 unless overridden; None leaves one unread."""
    properties = {
        key: value for key, value in captured(RESTRICTED["properties"]).items()
        if key in ((2, 1), (2, 11), (2, 12), (7, 4))
    } | (overrides or {})
    properties = {key: value for key, value in properties.items() if value is not None}
    properties[(7, 1)] = json.dumps({"index": 1, "obj_name": f"{USER_ID}/{DEVICE_ID}/3"})
    cloud = Cloud({"3": encrypt_xiaomi_map(json.dumps(RESTRICTED["map"]), B108GL, DEVICE_ID)})
    return await updated(make_vacuum(cloud), FakeLanVacuum(B108GL, properties=properties))


async def test_draws_each_captured_area_and_wall_once() -> None:
    map_data = await restricted()

    assert as_lists(map_data.no_go_areas) == RESTRICTED_NO_GO
    assert as_lists(map_data.no_mopping_areas) == RESTRICTED_NO_MOP
    assert as_lists(map_data.walls) == RESTRICTED_WALLS


async def test_drops_the_map_s_areas_once_2_11_and_2_12_list_none() -> None:
    """Removed in the app, they are gone before the map is uploaded again (#197)."""
    map_data = await restricted({(2, 11): '{"forbidden_regions":[]}', (2, 12): '{"restricted_walls":[]}'})

    assert map_data.no_go_areas == []
    assert map_data.no_mopping_areas == []
    assert map_data.walls == []


async def test_draws_the_map_s_areas_while_2_11_and_2_12_are_unread() -> None:
    map_data = await restricted({(2, 11): None, (2, 12): None})

    assert as_lists(map_data.no_go_areas) == RESTRICTED_NO_GO
    assert as_lists(map_data.no_mopping_areas) == RESTRICTED_NO_MOP
    assert as_lists(map_data.walls) == RESTRICTED_WALLS


async def test_draws_the_map_again_when_only_the_areas_changed() -> None:
    """The map object is the same, but an area removed in the app must still go."""
    properties = {
        (2, 1): SWEEPING,
        (7, 1): json.dumps({"index": 1, "obj_name": f"{USER_ID}/{DEVICE_ID}/3"}),
        (2, 11): RESTRICTED["properties"]["2-11"],
        (2, 12): RESTRICTED["properties"]["2-12"],
    }
    cloud = Cloud({"3": encrypt_xiaomi_map(json.dumps(RESTRICTED["map"]), B108GL, DEVICE_ID)})
    vacuum = make_vacuum(cloud)
    lan = FakeLanVacuum(B108GL, properties=properties)
    before = await updated(vacuum, lan)
    lan.properties[(2, 11)] = '{"forbidden_regions":[]}'

    after = await updated(vacuum, lan)

    assert as_lists(before.no_go_areas) == RESTRICTED_NO_GO
    assert after.no_go_areas == []
    assert cloud.downloaded() == ["3"]


async def test_asks_the_lan_once_per_update_while_the_vacuum_is_off_it() -> None:
    """Off the LAN, the state comes from the cloud, and 2-11 and 2-12 are not asked for a second timeout."""
    properties = {
        (2, 1): SWEEPING,
        (7, 1): json.dumps({"index": 1, "obj_name": f"{USER_ID}/{DEVICE_ID}/3"}),
        (2, 11): RESTRICTED["properties"]["2-11"],
        (2, 12): RESTRICTED["properties"]["2-12"],
    }
    lan = FakeLanVacuum(B108GL, properties=properties, reachable=False)
    cloud = Cloud({"3": encrypt_xiaomi_map(json.dumps(RESTRICTED["map"]), B108GL, DEVICE_ID)}, vacuum=lan)
    vacuum = make_vacuum(cloud)

    with lan_vacuum(lan):
        map_data, _ = await vacuum.get_map()

    assert [call.command for call in lan.calls].count("get_properties") == 1
    assert [call["method"] for call in lan.cloud_calls] == ["get_properties"]
    assert as_lists(map_data.no_go_areas) == RESTRICTED_NO_GO  # the map's own


@pytest.mark.parametrize(
    "areas",
    [
        '{"forbidden_regions":[{"id":2,"fb_attr":0,"fb_point":[100,100,400,100,400,300,100,300]}]}',
        "[[100, 100, 400, 100, 400, 300, 100, 300]]",
        "[100, 100, 400, 100, 400, 300, 100, 300]",
        '[{"x1": 100, "y1": 100, "x2": 400, "y2": 300}]',
        '{"areas": [{"points": [[100, 100], [400, 100], [400, 300], [100, 300]]}]}',
    ],
    ids=["s20 plus", "list of lists", "flat list", "two corners", "points"],
)
def test_reads_each_form_of_a_restricted_area(areas: str) -> None:
    payload = with_restricted_regions({}, areas, None)

    assert payload["fb_regions"] == [{"type": "no_go", "points": [
        {"x": 100, "y": 100}, {"x": 400, "y": 100}, {"x": 400, "y": 300}, {"x": 100, "y": 300}]}]


def test_reads_a_no_mop_area_by_its_fb_attr() -> None:
    payload = with_restricted_regions({}, '[{"fb_attr": 1, "fb_point": [0, 0, 1, 0, 1, 1, 0, 1]}]', None)

    assert [region["type"] for region in payload["fb_regions"]] == ["no_mop"]


def test_reads_a_wall_into_the_shape_the_parser_reads() -> None:
    payload = with_restricted_regions({}, None, '{"restricted_walls":[{"id":0,"wall_points":[1,2,3,4]}]}')

    a, b = {"x": 1, "y": 2}, {"x": 3, "y": 4}
    assert payload["fb_regions"] == [{"type": "wall", "points": [a, a, b, b]}]


@pytest.mark.parametrize("value", [None, "not json", "{}", 5])
def test_leaves_the_map_s_regions_for_what_lists_none(value: Any) -> None:
    payload = {"fb_regions": [{"fb_point": [0, 0, 1, 0, 1, 1, 0, 1]}], "fb_walls": [[0, 0, 1, 1]]}

    assert with_restricted_regions(payload, value, value) is payload


# --- mop runs ------------------------------------------------------------------------------------------------


def trajectory(*points: tuple[int, int, int]) -> bytes:
    """A trajectory object: zlib of a header and `<u8 marker, i32 x, i32 y>` records."""
    return zlib.compress(struct.pack("<HH", 1, len(points)) + b"".join(struct.pack("<Bii", *p) for p in points))


# Swept across, then two mop runs a single line would join.
TRAJECTORY = trajectory(
    (2, 100, 100), (2, 200, 100), (3, 300, 100), (3, 400, 100), (3, 500, 100),
    (2, 600, 100), (3, 700, 800), (3, 800, 800), (3, 900, 800),
)


def points(*xs: int, y: int = 0) -> list[dict[str, int]]:
    return [{"x": x, "y": y} for x in xs]


def test_reads_which_points_were_mopped() -> None:
    assert mopped(TRAJECTORY, None) == [False, False, True, True, True, False, True, True, True]
    assert mopped(base64.b64encode(TRAJECTORY), None)[2] is True
    assert mopped(b"not a trajectory", None) == []


def test_splits_mop_runs_where_the_robot_stopped_mopping_or_jumped() -> None:
    runs = mop_runs(points(0, 100, 200, 300, 2000, 2100, 2200, 2300), [True, True, True, False, True, True, True, True])

    assert [[(p.x, p.y) for p in run] for run in runs] == [
        [(0, 0), (100, 0), (200, 0)], [(2000, 0), (2100, 0), (2200, 0), (2300, 0)]]
    assert mop_runs(points(0, 100), [True, True]) == []
    assert mop_runs(points(0, 100, 200), [True, True, True]) == [[Point(0, 0), Point(100, 0), Point(200, 0)]]


RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 255)
SMALL_MAP = {
    "width": 20, "height": 20, "resolution": 50, "origin_x": 0, "origin_y": 0,
    "map_data": base64.b64encode(zlib.compress(bytes([1] * 400))).decode(),
    "have_pile": 1, "pile_x": 150, "pile_y": 250, "pile_yaw": 0,
}


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
async def test_draws_mop_runs_over_the_path_at_every_rotation(rotate: int) -> None:
    """With the path in red, the runs in blue and both as wide, a blue pixel off the red path would be a run
    drawn out of step with the rotation."""

    async def colours(raw_trajectory: bytes) -> tuple[set, set]:
        cloud = Cloud({"3": encrypt_xiaomi_map(json.dumps(SMALL_MAP), B108GL, DEVICE_ID), "traj": raw_trajectory})
        vacuum = make_vacuum(
            cloud,
            palette=ColorsPalette({SupportedColor.PATH: RED, SupportedColor.MOP_PATH: BLUE}),
            drawables=[Drawable.PATH, Drawable.MOP_PATH],
            image_config=ImageConfig(scale=4, rotate=rotate),
            sizes=Sizes({Size.PATH_WIDTH: 3, Size.MOP_PATH_WIDTH: 3}),
        )
        lan = FakeLanVacuum(B108GL, properties={
            (2, 1): SWEEPING,
            (7, 1): json.dumps({"obj_name": f"{USER_ID}/{DEVICE_ID}/3"}),
            (7, 2): json.dumps({"obj_name": f"{USER_ID}/{DEVICE_ID}/traj"}),
        })
        image = (await updated(vacuum, lan)).image.data.convert("RGBA")
        pixels = [((x, y), image.getpixel((x, y))) for x in range(image.width) for y in range(image.height)]
        return {xy for xy, c in pixels if c == BLUE}, {xy for xy, c in pixels if c == RED}

    swept_only = trajectory(*[(2, x, y) for _, x, y in struct.iter_unpack("<Bii", zlib.decompress(TRAJECTORY)[4:])])
    mop_pixels, _ = await colours(TRAJECTORY)
    _, path_pixels = await colours(swept_only)

    assert mop_pixels
    assert mop_pixels <= path_pixels


# --- downloads -----------------------------------------------------------------------------------------------


def indexed(index: int, name: str) -> str:
    return json.dumps({"index": index, "obj_name": f"{USER_ID}/{DEVICE_ID}/{name}"})


def cleaning_at(map_index: int, trajectory_index: int, x: int) -> dict[tuple[int, int], Any]:
    return {
        (2, 1): SWEEPING,
        (7, 1): indexed(map_index, "3"),
        (7, 2): indexed(trajectory_index, "traj"),
        (7, 4): json.dumps({"position": [x, 400, 0]}),
    }


def small_cloud() -> Cloud:
    return Cloud({"3": encrypt_xiaomi_map(json.dumps(SMALL_MAP), B108GL, DEVICE_ID), "traj": TRAJECTORY})


@pytest.mark.parametrize(
    ("map_index", "trajectory_index", "downloads"),
    [(10, 20, []), (11, 20, ["3"]), (10, 21, ["traj"]), (11, 21, ["traj", "3"])],
    ids=["neither changed", "the map changed", "the path changed", "both changed"],
)
async def test_downloads_only_what_changed(map_index: int, trajectory_index: int, downloads: list[str]) -> None:
    """An object whose index has not moved is not downloaded (#96); the robot is still drawn where it is now."""
    cloud = small_cloud()
    vacuum = make_vacuum(cloud)
    await updated(vacuum, FakeLanVacuum(B108GL, properties=cleaning_at(10, 20, x=600)))
    first = len(cloud.requested())

    map_data = await updated(vacuum, FakeLanVacuum(B108GL, properties=cleaning_at(map_index, trajectory_index, x=900)))

    assert cloud.downloaded()[first:] == downloads
    assert len(map_data.path.path[0]) == 9
    assert (map_data.vacuum_position.x, map_data.vacuum_position.y) == (900, 400)


async def test_downloads_an_object_with_no_index_every_time() -> None:
    """Xiaomi Home gives 7-2 as a bare path, with no index to go by."""
    cloud = small_cloud()
    vacuum = make_vacuum(cloud)
    properties = {**cleaning_at(10, 20, x=600), (7, 2): f"{USER_ID}/{DEVICE_ID}/traj"}

    for _ in range(2):
        await updated(vacuum, FakeLanVacuum(B108GL, properties=properties))

    assert cloud.downloaded() == ["traj", "3", "traj"]


async def test_downloads_everything_again_after_a_failed_update() -> None:
    """What was downloaded may be what failed, whatever its index says."""
    cloud = small_cloud()
    good_map = cloud.objects["3"]
    cloud.objects["3"] = b"not a map"
    vacuum = make_vacuum(cloud)
    with pytest.raises(FailedMapParseException):
        await updated(vacuum, FakeLanVacuum(B108GL, properties=cleaning_at(10, 20, x=600)))
    cloud.objects["3"] = good_map
    first = len(cloud.requested())

    await updated(vacuum, FakeLanVacuum(B108GL, properties=cleaning_at(10, 20, x=600)))

    assert cloud.downloaded()[first:] == ["traj", "3"]


async def test_other_models_download_as_better_does() -> None:
    model = "xiaomi.vacuum.ov81gl"
    cloud = Cloud({"3": encrypt_xiaomi_map(json.dumps(SMALL_MAP), model, DEVICE_ID)})
    vacuum = make_vacuum(cloud, model=model)
    properties = {(2, 1): "4.3.3_0016", (2, 2): 4, (10, 1): indexed(10, "3")}

    for _ in range(2):
        await updated(vacuum, FakeLanVacuum(model, properties=properties))

    assert cloud.downloaded() == ["3", "3"]
    assert "miot_properties" not in vacuum.additional_data()


# --- diagnostics ---------------------------------------------------------------------------------------------


async def test_keeps_its_raw_live_data_for_diagnostics() -> None:
    """Diagnostics carry each property as read and the trajectory as downloaded, without the account's ids."""
    vacuum = make_vacuum(small_cloud())
    properties = {**cleaning_at(10, 20, x=600), (2, 11): "[]", (2, 12): "[]"}
    await updated(vacuum, FakeLanVacuum(B108GL, properties=properties))

    data = vacuum.additional_data()

    assert data["miot_properties"]["7-1"] == '{"index": 10, "obj_name": "**REDACTED**/**REDACTED**/3"}'
    assert data["miot_properties"]["2-1"] == SWEEPING
    assert data["miot_properties"]["2-11"] == "[]"
    assert base64.b64decode(data["trajectory_raw"]) == TRAJECTORY


# --- the dock and the qv41cn ---------------------------------------------------------------------------------


def test_reads_the_dock_s_position_and_yaw() -> None:
    assert charger_position({"have_pile": 1, "pile_x": 1, "pile_y": 2, "pile_yaw": 1500}) == {
        "x": 1, "y": 2, "yaw": 1.5}
    assert charger_position({"have_pile": 0, "pile_x": 1, "pile_y": 2}) is None
    assert charger_position({"have_pile": 1}) is None


def compressed(values: list[int]) -> str:
    return base64.b64encode(zlib.compress(bytes(values))).decode()


@pytest.mark.parametrize(
    ("model", "masked"),
    [("xiaomi.vacuum.qv41cn", [3, 0, 0, 3, 0, 64, 128]), ("xiaomi.vacuum.qv41gl", [3, 3, 0, 3, 63, 64, 128])],
)
def test_the_qv41cn_clears_the_pixels_its_extra_layer_marks_unreachable(model: str, masked: list[int]) -> None:
    """Walls (above 63) stay (#178); other models parse their map as it comes."""
    payload = {"width": 7, "height": 1, "map_data": compressed([3, 3, 0, 3, 63, 64, 128]),
               "additional_map_data": compressed([0, 2, 2, 4, 2, 2, 2])}
    vacuum = make_vacuum(Cloud({}), model=model)
    parser = vacuum._xiaomi_map_data_parser
    parser.parse = MagicMock()

    vacuum.decode_and_parse(encrypt_xiaomi_map(json.dumps(payload), model, DEVICE_ID))

    parsed = parser.parse.call_args.args[0]
    assert list(zlib.decompress(base64.b64decode(parsed["map_data"]))) == masked


@pytest.mark.parametrize("extra", [None, "not base64", compressed([1])])
def test_the_qv41cn_keeps_a_map_whose_extra_layer_does_not_read(extra: str | None) -> None:
    payload = {"width": 7, "height": 1, "map_data": compressed([3] * 7), "additional_map_data": extra}

    vacuum = make_vacuum(Cloud({}), model="xiaomi.vacuum.qv41cn")

    assert vacuum.adjusted_payload(payload) == payload
