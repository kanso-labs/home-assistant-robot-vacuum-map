"""The S20+ read through Xiaomi Home: its status and live properties, and the robot redrawn between downloads.

Robot Vacuum Map's addition to Better's Xiaomi class (`vacuum_xiaomi_extended.py`). Xiaomi Home stands in
for the vacuum on the LAN, which is asked only for what Xiaomi Home cannot tell. The cloud, the vacuum and
the map are the synthetic ones of `xiaomi_cleaning.py`.
"""

from __future__ import annotations

import json
from typing import Any

from vacuum_map_parser_base.config.color import ColorsPalette
from vacuum_map_parser_base.config.image_config import ImageConfig
from vacuum_map_parser_base.config.size import Sizes

from custom_components.robot_vacuum_map.connector.platforms import AVAILABLE_VACUUM_PLATFORMS
from custom_components.robot_vacuum_map.connector.vacuums.base.lan import OFF_UPDATES
from custom_components.robot_vacuum_map.connector.vacuums.base.model import VacuumApi, VacuumConfig
from custom_components.robot_vacuum_map.connector.vacuums.vacuum_xiaomi_extended import (
    ExtendedXiaomiCloudVacuum,
)

from .entries import make_device
from .fake_miio import FakeLanVacuum, lan_vacuum
from .xiaomi_cleaning import CLEANING, PATH, TOKEN, cleaning_cloud
from .xiaomi_map import DEVICE_ID, USER_ID

B108GL = "xiaomi.vacuum.b108gl"
STATUS, POSITION = (2, 1), (7, 4)


def position(x: int, y: int) -> str:
    return json.dumps({"position": [x, y, 0]})


class FakeXiaomiHome:
    """Xiaomi Home's entities for the vacuum: a value per property, and the vacuum entity's activity."""

    def __init__(self, activity: str | None = "cleaning", **values: Any) -> None:
        self.activity_value = activity
        self.values: dict[tuple[int, int], Any] = {
            (7, 1): CLEANING[B108GL][(7, 1)],
            (7, 2): CLEANING[B108GL][(7, 2)],
            POSITION: position(300, 200),
            (2, 11): '{"forbidden_regions":[]}',
            (2, 12): '{"restricted_walls":[]}',
            **{tuple(int(n) for n in key.split("_")[1:]): value for key, value in values.items()},
        }

    def value(self, siid: int, piid: int) -> Any:
        return self.values.get((siid, piid))

    def activity(self) -> str | None:
        return self.activity_value


def make_vacuum(cloud, xiaomi_home: FakeXiaomiHome | None, model: str = B108GL) -> ExtendedXiaomiCloudVacuum:
    return ExtendedXiaomiCloudVacuum(VacuumConfig(
        client=cloud.connector,
        device_info=make_device(model=model, device_id=DEVICE_ID, user_id=USER_ID),
        server="de",
        device_id=DEVICE_ID,
        host="192.168.1.50",
        token=TOKEN,
        model=model,
        palette=ColorsPalette(),
        drawables=[],
        image_config=ImageConfig(),
        sizes=Sizes(),
        texts=[],
        live_properties=xiaomi_home,
    ))


def asked(lan: FakeLanVacuum) -> list[tuple[int, int]]:
    """The properties the vacuum was asked for on the LAN."""
    return [(p["siid"], p["piid"]) for call in lan.calls if call.command == "get_properties" for p in call.parameters]


def robot(map_data) -> tuple[float, float]:
    return map_data.vacuum_position.x, map_data.vacuum_position.y


def path(map_data) -> list[tuple[float, float]]:
    return [(p.x, p.y) for p in map_data.path.path[0]]


def test_the_xiaomi_format_uses_the_extended_class() -> None:
    assert AVAILABLE_VACUUM_PLATFORMS[VacuumApi.XIAOMI] is ExtendedXiaomiCloudVacuum
    assert ExtendedXiaomiCloudVacuum.position_property(B108GL) == POSITION
    assert ExtendedXiaomiCloudVacuum.position_property("xiaomi.vacuum.ov81gl") is None


async def test_reads_the_status_from_xiaomi_home() -> None:
    lan = FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))
    with lan_vacuum(lan):
        vacuum = make_vacuum(cleaning_cloud(B108GL), FakeXiaomiHome("cleaning"))
        assert await vacuum.should_update_map() is True

    assert lan.calls == []


async def test_counts_an_idle_robot_that_moved_as_remote_controlled() -> None:
    """Xiaomi Home calls a robot driven by remote control idle; its moving position keeps the map updating."""
    xiaomi_home = FakeXiaomiHome("idle")
    with lan_vacuum(FakeLanVacuum(B108GL)):
        vacuum = make_vacuum(cleaning_cloud(B108GL), xiaomi_home)
        answers = []
        for x in range(OFF_UPDATES + 2):
            xiaomi_home.values[POSITION] = position(100 + x, 0)
            answers.append(await vacuum.should_update_map())

    assert answers == [True] * (OFF_UPDATES + 2)


async def test_lets_an_idle_robot_that_stands_still_stop_updating() -> None:
    with lan_vacuum(FakeLanVacuum(B108GL)):
        vacuum = make_vacuum(cleaning_cloud(B108GL), FakeXiaomiHome("idle"))
        answers = [await vacuum.should_update_map() for _ in range(OFF_UPDATES + 1)]

    assert answers == [True] * OFF_UPDATES + [False]


async def test_asks_the_vacuum_when_xiaomi_home_cannot_tell() -> None:
    lan = FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))
    with lan_vacuum(lan):
        vacuum = make_vacuum(cleaning_cloud(B108GL), FakeXiaomiHome(activity=None))
        assert await vacuum.should_update_map() is True

    assert asked(lan) == [STATUS]


async def test_draws_the_robot_where_xiaomi_home_reports_it() -> None:
    """Xiaomi Home's 7-1, 7-2, 7-4, 2-11 and 2-12 are used; the vacuum is asked only for its status."""
    lan = FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))
    with lan_vacuum(lan):
        vacuum = make_vacuum(cleaning_cloud(B108GL), FakeXiaomiHome(activity=None))
        map_data = (await vacuum.get_map()).map_data

    assert robot(map_data) == (300, 200)
    assert path(map_data) == PATH
    assert asked(lan) == [STATUS]


async def test_other_models_ask_the_vacuum_as_better_does() -> None:
    model = "xiaomi.vacuum.ov81gl"
    lan = FakeLanVacuum(model, properties=dict(CLEANING[model]))
    with lan_vacuum(lan):
        vacuum = make_vacuum(cleaning_cloud(model), FakeXiaomiHome(), model=model)
        map_data = (await vacuum.get_map()).map_data

    assert robot(map_data) == (120, -80)
    assert (2, 2) in asked(lan)


async def test_moves_the_robot_between_downloads() -> None:
    """Each position Xiaomi Home reports moves the robot and extends the path, with no download."""
    cloud = cleaning_cloud(B108GL)
    xiaomi_home = FakeXiaomiHome()
    lan = FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))
    with lan_vacuum(lan):
        vacuum = make_vacuum(cloud, xiaomi_home)
        raw = (await vacuum.get_map()).raw_map_data
        downloads, lan_calls = len(cloud.requested()), len(lan.calls)

        xiaomi_home.values[POSITION] = position(310, 210)
        first = await vacuum.redraw(raw)
        xiaomi_home.values[POSITION] = position(320, 220)
        second = await vacuum.redraw(raw)

    assert robot(first) == (310, 210)
    assert robot(second) == (320, 220)
    assert path(second) == [*PATH, (310, 210), (320, 220)]
    assert len(cloud.requested()) == downloads
    assert len(lan.calls) == lan_calls


async def test_hands_the_path_back_to_the_next_download() -> None:
    cloud = cleaning_cloud(B108GL)
    xiaomi_home = FakeXiaomiHome()
    with lan_vacuum(FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))):
        vacuum = make_vacuum(cloud, xiaomi_home)
        raw = (await vacuum.get_map()).raw_map_data
        xiaomi_home.values[POSITION] = position(310, 210)
        await vacuum.redraw(raw)
        map_data = (await vacuum.get_map()).map_data

    assert path(map_data) == PATH
    assert robot(map_data) == (310, 210)


async def test_redraws_only_a_robot_that_moved() -> None:
    xiaomi_home = FakeXiaomiHome()
    with lan_vacuum(FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))):
        vacuum = make_vacuum(cleaning_cloud(B108GL), xiaomi_home)
        raw = (await vacuum.get_map()).raw_map_data
        unmoved = await vacuum.redraw(raw)
        xiaomi_home.values[POSITION] = None
        unknown = await vacuum.redraw(raw)

    assert unmoved is None
    assert unknown is None


async def test_redraws_nothing_on_the_dock() -> None:
    xiaomi_home = FakeXiaomiHome("docked")
    with lan_vacuum(FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))):
        vacuum = make_vacuum(cleaning_cloud(B108GL), xiaomi_home)
        await vacuum.should_update_map()
        raw = (await vacuum.get_map()).raw_map_data
        xiaomi_home.values[POSITION] = position(310, 210)

        assert await vacuum.redraw(raw) is None


async def test_redraws_nothing_without_xiaomi_home() -> None:
    with lan_vacuum(FakeLanVacuum(B108GL, properties=dict(CLEANING[B108GL]))):
        vacuum = make_vacuum(cleaning_cloud(B108GL), None)
        raw = (await vacuum.get_map()).raw_map_data

        assert await vacuum.redraw(raw) is None
