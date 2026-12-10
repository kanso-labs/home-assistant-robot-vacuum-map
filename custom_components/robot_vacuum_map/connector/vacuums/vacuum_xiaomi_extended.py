"""What Robot Vacuum Map adds to Better's Xiaomi-format vacuum (`vacuum_xiaomi.py`).

Kept in a module of its own, so that `vacuum_xiaomi.py` and `xiaomi_miot.py` stay as Better has them and
sync from it without conflicts. `platforms.py` picks this class for the Xiaomi map format; on a model none
of the additions below cover, it behaves exactly as Better's class does.

- Xiaomi Home: when Xiaomi's own integration has the vacuum, the status and the live properties are read
  from its entities before the vacuum is asked (`xiaomi_home.py`), and the robot is drawn again each time
  Xiaomi Home reports it moved, between map downloads.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Self

from vacuum_map_parser_base.map_data import MapData

from .base.model import VacuumConfig
from .vacuum_xiaomi import XiaomiCloudVacuum
from .xiaomi_miot import Property, as_int, layout_for, vacuum_position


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

    async def _prepare_get_map(self: Self) -> None:
        await super()._prepare_get_map()
        if self._layout.vacuum_position:
            self._drawn_position = (self._state or {}).get(self._layout.vacuum_position)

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
