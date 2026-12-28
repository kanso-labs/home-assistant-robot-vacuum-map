"""An entry Robot Vacuum Map 0.14.2 created sets up unchanged on Better 1.7.0's code.

0.14.2 is the last release before the sync with Better 1.7.0, which moved the settings to Reconfigure, split the
cloud connector up and gave entities a way to follow a new device id. What 0.14.2 stored is in
`former_releases.py`. The entry, its options, entities and device, and the stored session must all come through.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.robot_vacuum_map.const import DOMAIN

from .const import MAC
from .fake_miio import lan_vacuum
from .fake_xiaomi import C_USER_ID, SERVICE_LOGIN, SERVICE_LOGIN_AUTH2, SSECURITY, USER_ID
from .former_releases import (
    DATA_0_13 as DATA_0_14,  # 0.14.2 stored the same
    DEVICE_ID,
    ENABLED_0_14,
    ENTITIES_0_14,
    OPTIONS_0_13 as OPTIONS_0_14,  # 0.14.2 stored the same
    SESSION_0_14,
    add_0_14_entry,
)
from .harness import mock_restore_cache_with_extra_data
from .vacuum_home import VENDORS, VacuumHome
from .xiaomi_home_vacuum import POSITION, VACUUM, add_xiaomi_home

S20_PLUS = next(vendor for vendor in VENDORS if vendor.model == DATA_0_14["model"])


async def _set_up(hass: HomeAssistant, entry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_entry_from_0_14_sets_up_with_its_options(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock
) -> None:
    entry = add_0_14_entry(hass, hass_storage)

    await _set_up(hass, entry)

    assert (entry.version, entry.minor_version, entry.unique_id) == (1, 1, MAC)
    assert dict(entry.data) == DATA_0_14
    assert dict(entry.options) == OPTIONS_0_14
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert not ir.async_get(hass).issues


@pytest.mark.parametrize("xiaomi_home", [False, True])
async def test_entry_from_0_14_keeps_its_entity_ids_and_device(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock, xiaomi_home: bool
) -> None:
    """Also beside Xiaomi Home, whose device 0.14.2 stored as the map device's via device."""
    map_connector.position_property.return_value = (7, 4)
    entry = add_0_14_entry(hass, hass_storage)
    devices, registry = dr.async_get(hass), er.async_get(hass)
    [device] = dr.async_entries_for_config_entry(devices, entry.entry_id)
    via_device_id = None
    if xiaomi_home:
        via_device_id = add_xiaomi_home(hass, DEVICE_ID).id
        devices.async_update_device(device.id, via_device_id=via_device_id)
    before = {e.entity_id: (e.id, e.unique_id, e.disabled_by) for e in er.async_entries_for_config_entry(
        registry, entry.entry_id)}

    await _set_up(hass, entry)

    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert {e.entity_id: (e.id, e.unique_id, e.disabled_by) for e in entities} == before
    assert {e.unique_id: e.entity_id for e in entities} == {
        f"{DEVICE_ID}_{domain}_{key}": entity_id for (domain, key), entity_id in ENTITIES_0_14.items()
    }
    assert {e.device_id for e in entities} == {device.id}
    assert [d.id for d in dr.async_entries_for_config_entry(devices, entry.entry_id)] == [device.id]
    assert devices.async_get(device.id).via_device_id == via_device_id
    for key in ENABLED_0_14:
        assert hass.states.get(ENTITIES_0_14[key]) is not None


async def test_entities_from_0_14_follow_a_vacuum_paired_again(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock
) -> None:
    """Better 1.5.0: a new device id for the same MAC takes the entities along instead of adding a second set."""
    entry = add_0_14_entry(hass, hass_storage)
    hass.config_entries.async_update_entry(entry, data={**DATA_0_14, "device_id": "987654321"})

    await _set_up(hass, entry)

    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {e.unique_id: e.entity_id for e in entities} == {
        f"987654321_{domain}_{key}": entity_id for (domain, key), entity_id in ENTITIES_0_14.items()
    }


@pytest.mark.parametrize("updating", [True, False])
async def test_the_update_map_switch_of_0_14_keeps_its_choice(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock, updating: bool
) -> None:
    """0.14.2 kept the switch's state alone, with no extra data beside it."""
    switch = ENTITIES_0_14["switch", "auto_update"]
    mock_restore_cache_with_extra_data(hass, [(State(switch, "on" if updating else "off"), None)])
    entry = add_0_14_entry(hass, hass_storage)

    await _set_up(hass, entry)

    map_connector.set_auto_updating.assert_called_once_with(updating)


@pytest.mark.parametrize("xiaomi_home", [False, True])
async def test_the_session_of_0_14_downloads_the_map_without_a_login(
    hass: HomeAssistant, hass_storage: dict[str, Any], xiaomi_home: bool
) -> None:
    """On the real connector: the stored token goes to the cloud, and the map comes back drawn.

    With Xiaomi Home, the robot is where its position sensor says, and moves when that does.
    """
    if xiaomi_home:
        add_xiaomi_home(hass, DEVICE_ID)
        hass.states.async_set(VACUUM, "cleaning")
        hass.states.async_set(POSITION, '{"position":[10,10,0]}')
    entry = add_0_14_entry(hass, hass_storage)
    session = {**SESSION_0_14["connector_config"], "user_id": USER_ID, "c_user_id": C_USER_ID, "ssecurity": SSECURITY}
    hass_storage[f"{DOMAIN}_{MAC}"]["data"] = {"connector_config": session}
    home = VacuumHome(S20_PLUS)
    home.cloud.valid_service_tokens = {session["service_token"]}

    with (
        patch(
            "custom_components.robot_vacuum_map.async_create_clientsession",
            side_effect=lambda _hass: home.cloud.session_creator(),
        ),
        lan_vacuum(home.lan),
    ):
        await _set_up(hass, entry)

    coordinator = entry.runtime_data.coordinator
    assert coordinator.last_update_success
    assert coordinator.data.map_image
    assert home.downloads == 1
    if xiaomi_home:
        robot = coordinator.data.map_data.vacuum_position
        assert (robot.x, robot.y) == (10, 10)
        hass.states.async_set(POSITION, '{"position":[200,100,0]}')
        await hass.async_block_till_done(wait_background_tasks=True)
        robot = coordinator.data.map_data.vacuum_position
        assert (robot.x, robot.y) == (200, 100)
        assert home.downloads == 1
    assert not home.cloud.calls(SERVICE_LOGIN)
    assert not home.cloud.calls(SERVICE_LOGIN_AUTH2)
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
