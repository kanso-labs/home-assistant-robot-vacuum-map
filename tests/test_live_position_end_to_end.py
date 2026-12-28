"""The S20+'s live position through everything Better 1.7.0 moved: setup, the real connector, its update policy
and the vacuum's class, with Xiaomi Home's entities beside them.

The other tests stand in for one side or the other. Here only the Xiaomi cloud and the vacuum on the LAN are fakes,
so a hook that is still defined but no longer reached fails.
"""

from __future__ import annotations

import json

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from .ijai_map import DEVICE_ID
from .vacuum_home import IMAGE, VENDORS
from .xiaomi_home_vacuum import POSITION, VACUUM, add_xiaomi_home

S20_PLUS = next(vendor for vendor in VENDORS if vendor.model == "xiaomi.vacuum.b108gl")


async def _move(hass: HomeAssistant, x: int, y: int) -> None:
    hass.states.async_set(POSITION, json.dumps({"position": [x, y, 0]}))
    await hass.async_block_till_done(wait_background_tasks=True)


def _robot(vacuum) -> tuple[float, float]:
    position = vacuum.entry.runtime_data.coordinator.data.map_data.vacuum_position
    return position.x, position.y


async def test_each_position_xiaomi_home_reports_redraws_the_map(
    hass: HomeAssistant, setup_vacuum, freezer: FrozenDateTimeFactory
) -> None:
    add_xiaomi_home(hass, DEVICE_ID)
    hass.states.async_set(VACUUM, "cleaning")
    await _move(hass, 10, 10)
    vacuum = setup_vacuum(S20_PLUS, ["charger", "path", "vacuum_position"])
    vacuum.home.start_cleaning()
    await vacuum.setup()
    assert _robot(vacuum) == (10, 10)
    downloads, lan_calls = vacuum.home.downloads, len(vacuum.home.lan.calls)
    requests = len(vacuum.home.cloud.requests)
    shown, image = hass.states.get(IMAGE).state, vacuum.entry.runtime_data.coordinator.data.map_image

    freezer.tick(2)
    await _move(hass, 200, 100)

    assert _robot(vacuum) == (200, 100)
    assert vacuum.entry.runtime_data.coordinator.data.map_image != image
    assert hass.states.get(IMAGE).state != shown, "the frontend is told the image changed"
    assert (vacuum.home.downloads, len(vacuum.home.lan.calls)) == (downloads, lan_calls)
    assert len(vacuum.home.cloud.requests) == requests, "nothing is asked of Xiaomi Cloud"


async def test_the_update_policy_takes_the_status_from_xiaomi_home(
    hass: HomeAssistant, setup_vacuum, freezer: FrozenDateTimeFactory
) -> None:
    """The vacuum on the LAN says it cleans all along; Xiaomi Home's activity is what counts."""
    add_xiaomi_home(hass, DEVICE_ID)
    hass.states.async_set(VACUUM, "docked")
    await _move(hass, 10, 10)
    vacuum = setup_vacuum(S20_PLUS)
    vacuum.home.start_cleaning()
    await vacuum.setup()
    await vacuum.cycles(freezer, 8)  # past the updates a vacuum that stopped still gets
    docked = vacuum.home.downloads

    await vacuum.cycles(freezer, 5)
    assert vacuum.home.downloads == docked, "a docked vacuum's map is not downloaded again"
    assert not [
        p for call in vacuum.home.lan.calls if call.command == "get_properties" for p in call.parameters
        if (p["siid"], p["piid"]) == (2, 1)
    ], "the status is not asked of the vacuum"

    hass.states.async_set(VACUUM, "cleaning")
    await vacuum.cycles(freezer, 3)
    assert vacuum.home.downloads > docked


async def test_the_map_is_not_redrawn_while_update_map_is_off(hass: HomeAssistant, setup_vacuum) -> None:
    add_xiaomi_home(hass, DEVICE_ID)
    hass.states.async_set(VACUUM, "cleaning")
    await _move(hass, 10, 10)
    vacuum = setup_vacuum(S20_PLUS)
    vacuum.home.start_cleaning()
    await vacuum.setup()

    await vacuum.entry.runtime_data.coordinator.set_auto_updating(False)
    await _move(hass, 200, 100)

    assert _robot(vacuum) == (10, 10)
