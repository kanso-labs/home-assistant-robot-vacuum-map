"""What Robot Vacuum Map adds to Better's Xiaomi-format vacuum (`vacuum_xiaomi.py`).

Kept in a module of its own, so that `vacuum_xiaomi.py` and `xiaomi_miot.py` stay as Better has them and
sync from it without conflicts. `platforms.py` picks this class for the Xiaomi map format; on a model none
of the additions below cover, it behaves exactly as Better's class does.

- Xiaomi Home: when Xiaomi's own integration has the vacuum, the status and the live properties are read
  from its entities before the vacuum is asked (`xiaomi_home.py`), and the robot is drawn again each time
  Xiaomi Home reports it moved, between map downloads.
- The S20+ (b108gl), as confirmed on one: the restricted areas and walls of 2-11 and 2-12 replace the map's
  own, so one removed in the app goes before the map is uploaded again; the robot is drawn on its dock while
  docked; each mop run is drawn as a line of its own; the map and trajectory are downloaded again only when
  the index their property gives them moves; and diagnostics carry the properties and trajectory as read.
- The qv41cn: the pixels its additional map layer marks unreachable are cleared (#178).
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Self

from vacuum_map_parser_base.map_data import MapData

from .base.lan import LAN_FAILURES
from .base.model import VacuumConfig
from .base.vacuum_base import MapDownload
from .vacuum_xiaomi import XiaomiCloudVacuum
from .xiaomi_miot import Property, as_int, layout_for, object_name, vacuum_position
from .xiaomi_miot_extended import (
    UNREACHABLE_LAYER_MODELS,
    cloud_object_index,
    draw_mop_runs,
    mask_unreachable,
    mop_runs,
    mopped,
    on_the_dock,
    redacted,
    with_restricted_regions,
)


@dataclass(frozen=True)
class XiaomiHomeMapping:
    """How a model's status reads from Xiaomi Home, which reports the vacuum entity's activity instead."""

    # The status each activity of Xiaomi Home's vacuum entity stands for.
    status_by_activity: dict[str, int]
    # The status for a robot Xiaomi Home calls idle while it moves, which is how a robot driven by
    # remote control reads.
    status_while_moved: int


_XIAOMI_HOME: dict[str, XiaomiHomeMapping] = {
    # As Xiaomi Home reports the S20+'s statuses: Remote (7) reads as idle, and BreakCharging (3), on the
    # dock, as an error.
    "xiaomi.vacuum.b108gl": XiaomiHomeMapping(
        status_by_activity={"cleaning": 4, "returning": 6, "paused": 5, "docked": 2, "error": 3, "idle": 1},
        status_while_moved=7,
    ),
}


@dataclass(frozen=True)
class RestrictedRegions:
    """The properties a model publishes its restricted areas and walls in, as they stand in the app."""

    areas: Property
    walls: Property


# The models drawn as the S20+ was confirmed to need (module docstring).
_S20_FAMILY: dict[str, RestrictedRegions] = {
    "xiaomi.vacuum.b108gl": RestrictedRegions(areas=(2, 11), walls=(2, 12)),
}


class _ParserHooks:
    """The map parser Better's `decode_and_parse` calls, with this class's changes around `parse`."""

    def __init__(self, vacuum: ExtendedXiaomiCloudVacuum) -> None:
        self._vacuum = vacuum
        self._parser = XiaomiCloudVacuum.map_data_parser.fget(vacuum)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._parser, name)

    def parse(self, payload: Any) -> MapData:
        vacuum = self._vacuum
        if isinstance(payload, dict):
            payload = vacuum.adjusted_payload(payload)
        map_data = self._parser.parse(payload)
        if map_data is not None and map_data.path is not None:
            vacuum.draw_mop_runs(map_data)
        return map_data


class ExtendedXiaomiCloudVacuum(XiaomiCloudVacuum):
    def __init__(self: Self, vacuum_config: VacuumConfig) -> None:
        super().__init__(vacuum_config)
        self._xiaomi_home_mapping = _XIAOMI_HOME.get(self.model)
        self._xiaomi_home = vacuum_config.live_properties if self._xiaomi_home_mapping is not None else None
        # The position Xiaomi Home gave when the status was last read for the run state, to tell a robot
        # under remote control from an idle one.
        self._xiaomi_home_position: Any = None
        self._reading_run_state = False
        # The last status read, from the vacuum or Xiaomi Home, and the position value last drawn.
        self._status: int | None = None
        self._drawn_position: Any = None
        self._s20 = _S20_FAMILY.get(self.model)
        # What the mop runs are drawn with, over the map the parser drew.
        self._drawables = vacuum_config.drawables
        self._sizes = vacuum_config.sizes
        self._palette = vacuum_config.palette
        self._parser_hooks = _ParserHooks(self)
        # 2-11 and 2-12 as last read, None where they could not be.
        self._areas: Any = None
        self._walls: Any = None
        # The index each cloud object's property gives it, and the last download of each, with its index.
        self._indexes: dict[str, int] = {}
        self._downloads: dict[str, tuple[int, bytes]] = {}
        self._raw_trajectory: bytes | None = None

    @property
    def map_data_parser(self) -> Any:
        return self._parser_hooks

    @staticmethod
    def position_property(model: str) -> Property | None:
        if model not in _XIAOMI_HOME:
            return None
        return layout_for(model).vacuum_position

    async def should_update_map(self: Self) -> bool | None:
        with self._run_state():
            return await super().should_update_map()

    @contextlib.contextmanager
    def _run_state(self: Self) -> Iterator[None]:
        self._reading_run_state = True
        try:
            yield
        finally:
            self._reading_run_state = False

    async def _read_lan(self: Self, properties: list[Property]) -> dict[Property, Any]:
        """Xiaomi Home's values first; the vacuum is asked only for what Xiaomi Home cannot tell."""
        values = self._from_xiaomi_home(properties)
        if missing := [p for p in properties if p not in values]:
            values = {**await super()._read_lan(missing), **values}
        if (status := as_int(values.get(self._layout.status))) is not None:
            self._status = status
        return values

    def _from_xiaomi_home(self: Self, properties: list[Property]) -> dict[Property, Any]:
        if self._xiaomi_home is None:
            return {}
        values: dict[Property, Any] = {}
        for prop in properties:
            if prop == self._layout.status:
                value = self._xiaomi_home_status()
            else:
                value = self._xiaomi_home.value(*prop)
            if value is not None:
                values[prop] = value
        return values

    def _xiaomi_home_status(self: Self) -> int | None:
        """The status Xiaomi Home's activity stands for, or None to ask the vacuum.

        Xiaomi Home reads a robot driven by remote control as idle, so while the run state is read, an
        idle robot whose position moved since the last time counts as moving, which keeps the map
        refreshing.
        """
        mapping = self._xiaomi_home_mapping
        status = mapping.status_by_activity.get(self._xiaomi_home.activity())
        if status is None or not self._reading_run_state or not self._layout.vacuum_position:
            return status
        position = self._xiaomi_home.value(*self._layout.vacuum_position)
        moved = position is not None and self._xiaomi_home_position is not None \
            and position != self._xiaomi_home_position
        if position is not None:
            self._xiaomi_home_position = position
        if moved and status == mapping.status_by_activity.get("idle"):
            return mapping.status_while_moved
        return status

    async def redraw(self: Self, raw_map: bytes) -> MapData | None:
        """The map parsed again, with the robot where Xiaomi Home now puts it.

        Only Xiaomi Home is read, never the vacuum or the cloud. Each new position extends the path until
        the next download brings the trajectory again. On the dock the robot is not drawn from its
        position, so it is not redrawn.
        """
        layout = self._layout
        if self._xiaomi_home is None or not layout.vacuum_position or self._status in layout.docked_at:
            return None
        value = self._xiaomi_home.value(*layout.vacuum_position)
        if value is None or value == self._drawn_position:
            return None
        self._drawn_position = value
        if (position := vacuum_position(value)) is None:
            return None
        self._live_position = position
        self._live_path = [*self._live_path, {"x": position["x"], "y": position["y"]}]
        return await asyncio.to_thread(self.decode_and_parse, raw_map)

    # --- the S20+ ----------------------------------------------------------------------------------------

    async def get_map(self: Self, *, map_needed: bool = False) -> MapDownload:
        try:
            return await super().get_map(map_needed=map_needed)
        except Exception:
            # What failed may be a download kept from an earlier update, so the next downloads everything.
            self._downloads.clear()
            raise

    async def _read_state(self: Self) -> dict[Property, Any]:
        state = await super()._read_state()
        if self._s20 is None:
            return state
        self._indexes = {
            name: index
            for prop in (self._layout.map_obj_name, self._layout.trajectory_obj_name)
            if prop and (name := object_name(state.get(prop))) is not None
            and (index := cloud_object_index(state.get(prop))) is not None
        }
        self._downloads = {name: kept for name, kept in self._downloads.items() if name in self._indexes}
        regions_properties = [self._s20.areas, self._s20.walls]
        if self._state_source != "lan":
            # The vacuum just failed to answer on the LAN: asking again would wait out a second timeout.
            regions = self._from_xiaomi_home(regions_properties)
        else:
            try:
                regions = await self._read_lan(regions_properties)
            except LAN_FAILURES:
                regions = {}  # the map's own areas and walls stand
        self._areas, self._walls = regions.get(self._s20.areas), regions.get(self._s20.walls)
        return state

    async def _download_object(
        self: Self, map_name: str | None, *, record_map_url: bool
    ) -> tuple[bytes | None, str, bool]:
        """The object downloaded again only once the index its property gives it has moved.

        The b108gl moves an object's index each time the object changes, so while the index holds, the last
        download is still the object. A property with no index, such as Xiaomi Home's bare 7-2, downloads
        every time.
        """
        index = self._indexes.get(map_name) if self._s20 is not None and map_name is not None else None
        kept = self._downloads.get(map_name) if index is not None else None
        if kept is not None and kept[0] == index:
            raw, path_source, had_url = kept[1], "unchanged", True
        else:
            raw, path_source, had_url = await super()._download_object(map_name, record_map_url=record_map_url)
            if raw is not None and index is not None:
                self._downloads[map_name] = (index, raw)
            elif map_name is not None:
                self._downloads.pop(map_name, None)
        if self._s20 is not None and map_name is not None and map_name == object_name(
                (self._state or {}).get(self._layout.trajectory_obj_name)):
            self._raw_trajectory = raw
        return raw, path_source, had_url

    async def _prepare_get_map(self: Self) -> None:
        self._raw_trajectory = None
        await super()._prepare_get_map()
        if self._layout.vacuum_position:
            self._drawn_position = (self._state or {}).get(self._layout.vacuum_position)

    def _docked(self: Self) -> bool:
        return as_int((self._state or {}).get(self._layout.status)) in self._layout.docked_at

    def _parse_cache_extra(self: Self) -> bytes:
        extra = super()._parse_cache_extra()
        if self._s20 is None:
            return extra
        return extra + json.dumps((self._areas, self._walls, self._docked()), sort_keys=True).encode()

    def adjusted_payload(self: Self, payload: dict[str, Any]) -> dict[str, Any]:
        """The decoded map payload, with this class's changes, before the parser draws it."""
        if self.model in UNREACHABLE_LAYER_MODELS:
            payload = mask_unreachable(payload)
        if self._s20 is not None:
            payload = with_restricted_regions(payload, self._areas, self._walls)
            if self._docked():
                payload = on_the_dock(payload)
        return payload

    def draw_mop_runs(self: Self, map_data: MapData) -> None:
        if self._s20 is None or not self._raw_trajectory or not self._live_path:
            return
        flags = mopped(self._raw_trajectory, self._map_key())
        draw_mop_runs(map_data, mop_runs(self._live_path, flags), self._drawables, self._sizes, self._palette)

    def additional_data(self: Self) -> dict[str, Any]:
        data = super().additional_data()
        if self._s20 is None:
            return data
        properties = {**(self._state or {}), self._s20.areas: self._areas, self._s20.walls: self._walls}
        return {
            **data,
            # Redacted, as diagnostics are made to be attached to public issues.
            "miot_properties": {
                f"{siid}-{piid}": redacted(value, self._user_id, self._device_id)
                for (siid, piid), value in sorted(properties.items())
            },
            "trajectory_raw": self._raw_trajectory and base64.b64encode(self._raw_trajectory).decode(),
        }
