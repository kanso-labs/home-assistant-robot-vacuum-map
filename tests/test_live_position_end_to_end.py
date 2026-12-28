"""The S20+'s live position through everything Better 1.7.0 moved: setup, the real connector, its update policy
and the vacuum's class, with Xiaomi Home's entities beside them.

The other tests stand in for one side or the other. Here only the Xiaomi cloud and the vacuum on the LAN are fakes,
so a hook that is still defined but no longer reached fails.
"""

from __future__ import annotations

import json

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.robot_vacuum_map.xiaomi_home import XIAOMI_HOME_DOMAIN

from .harness import MockConfigEntry
from .ijai_map import DEVICE_ID
from .vacuum_home import IMAGE, VENDORS

S20_PLUS = next(vendor for vendor in VENDORS if vendor.model == "xiaomi.vacuum.b108gl")
VACUUM, POSITION = "vacuum.s20", "sensor.s20_position"


def _xiaomi_home(hass: HomeAssistant) -> None:
    """Xiaomi Home's vacuum and position sensor for the S20+."""
    entry = MockConfigEntry(domain=XIAOMI_HOME_DOMAIN)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(XIAOMI_HOME_DOMAIN, f"de_{DEVICE_ID}")}
    )
    prefix = f"xiaomi_home.xiaomi_de_{DEVICE_ID}_b108gl"
    for entity_id, unique_id in ((VACUUM, f"{prefix}_s_2_vacuum"), (POSITION, f"{prefix}_vacuum_position_p_7_4")):
        domain, object_id = entity_id.split(".")
        er.async_get(hass).async_get_or_create(
            domain, XIAOMI_HOME_DOMAIN, unique_id, config_entry=entry, device_id=device.id,
            suggested_object_id=object_id,
        )


async def _move(hass: HomeAssistant, x: int, y: int) -> None:
    hass.states.async_set(POSITION, json.dumps({"position": [x, y, 0]}))
    await hass.async_block_till_done(wait_background_tasks=True)


def _robot(vacuum) -> tuple[float, float]:
    position = vacuum.entry.runtime_data.coordinator.data.map_data.vacuum_position
    return position.x, position.y


async def test_each_position_xiaomi_home_reports_redraws_the_map(
    hass: HomeAssistant, setup_vacuum, freezer: FrozenDateTimeFactory
) -> None:
    _xiaomi_home(hass)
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
    _xiaomi_home(hass)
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
    _xiaomi_home(hass)
    hass.states.async_set(VACUUM, "cleaning")
    await _move(hass, 10, 10)
    vacuum = setup_vacuum(S20_PLUS)
    vacuum.home.start_cleaning()
    await vacuum.setup()

    await vacuum.entry.runtime_data.coordinator.set_auto_updating(False)
    await _move(hass, 200, 100)

    assert _robot(vacuum) == (10, 10)
