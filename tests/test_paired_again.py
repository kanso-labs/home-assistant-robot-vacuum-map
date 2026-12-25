"""A vacuum paired again in Xiaomi Home: the same MAC under a new device id (#199).

Entity unique ids start with the device id, so once the login or the repair stored the new one,
Home Assistant registered a second set of entities and the first went unavailable. The suite checked
that the new device id is stored, never what happens to the entities.
"""

from __future__ import annotations

import datetime
from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.repairs import repairs_flow_manager
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.robot_vacuum_map.connector.utils.exceptions import DeviceNotFoundException
from custom_components.robot_vacuum_map.const import DOMAIN
from custom_components.robot_vacuum_map.issues import FAILURE_THRESHOLD
from custom_components.robot_vacuum_map.store import save_connector_config

from .cloud import DEVICE_ID, list_vacuum_in, other_regions_empty, stored_session, vacuum_cloud
from .const import PASSWORD, USERNAME
from .entries import make_device, make_entry
from .harness import MockConfigEntry

NEW_ID = "555000111"
MAC = "60:1d:9d:3b:87:37"


async def _set_up(hass: HomeAssistant, entry: MockConfigEntry | None = None) -> MockConfigEntry:
    entry = entry or make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def _entities(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, er.RegistryEntry]:
    return {e.entity_id: e for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}


def _devices(hass: HomeAssistant, entry: MockConfigEntry) -> list[dr.DeviceEntry]:
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


async def _log_in_again(hass: HomeAssistant, entry: MockConfigEntry, cloud_connector: MagicMock, **device) -> None:
    listed = {"device_id": NEW_ID, "mac": MAC.upper(), "token": "0" * 32, "local_ip": "192.168.1.14", **device}
    cloud_connector.get_devices.return_value = [make_device(**listed)]
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "auth_credentials"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"username": USERNAME, "password": PASSWORD}
    )
    assert result.get("reason") == "reauth_successful", result
    await hass.async_block_till_done()


async def _repair(hass: HomeAssistant, entry: MockConfigEntry, map_connector: MagicMock) -> None:
    cloud = vacuum_cloud()
    other_regions_empty(cloud)
    list_vacuum_in(cloud, "de", did=NEW_ID)
    session = stored_session(expires_in=datetime.timedelta(days=20))
    cloud.valid_service_tokens.add(session.service_token)
    await save_connector_config(hass, MAC, session)
    assert await async_setup_component(hass, "repairs", {})
    works, map_connector.get_data.side_effect = map_connector.get_data.side_effect, DeviceNotFoundException()
    for _ in range(FAILURE_THRESHOLD):
        await entry.runtime_data.coordinator.async_refresh()
    map_connector.get_data.side_effect = works
    [issue_id] = [issue_id for domain, issue_id in ir.async_get(hass).issues if domain == DOMAIN]
    with patch(
        "custom_components.robot_vacuum_map.repairs.async_create_clientsession",
        lambda hass: cloud.session_creator(),
    ):
        manager = repairs_flow_manager(hass)
        assert manager is not None
        result = await manager.async_init(DOMAIN, data={"issue_id": issue_id})
        assert result["step_id"] == "confirm_device"
        result = await manager.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


@pytest.mark.parametrize("path", ["login", "repair"])
async def test_a_vacuum_paired_again_keeps_its_entities_and_device(
    hass: HomeAssistant, cloud_connector: MagicMock, no_store: AsyncMock, map_connector: MagicMock, path: str
) -> None:
    entry = await _set_up(hass)
    registry = er.async_get(hass)
    live_map = registry.async_get_entity_id("image", DOMAIN, f"{DEVICE_ID}_image_live_map")
    assert live_map is not None
    registry.async_update_entity(live_map, new_entity_id="image.my_map", name="My map")
    [device] = _devices(hass, entry)
    dr.async_get(hass).async_update_device(device.id, name_by_user="Robot")
    await hass.async_block_till_done()
    before = _entities(hass, entry)

    if path == "login":
        await _log_in_again(hass, entry, cloud_connector)
    else:
        await _repair(hass, entry, map_connector)

    assert entry.data["device_id"] == NEW_ID
    assert entry.state is ConfigEntryState.LOADED
    after = _entities(hass, entry)
    assert after.keys() == before.keys()
    for entity_id, old in before.items():
        assert after[entity_id].id == old.id
        assert after[entity_id].unique_id == old.unique_id.replace(DEVICE_ID, NEW_ID, 1)
        assert after[entity_id].disabled_by == old.disabled_by
    assert after["image.my_map"].name == "My map"
    state = hass.states.get("image.my_map")
    assert state is not None and state.state != "unavailable"
    [same] = _devices(hass, entry)
    assert (same.id, same.name_by_user) == (device.id, "Robot")
    assert (DOMAIN, NEW_ID) in same.identifiers


def _unique_ids(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, str]:
    return {entity_id: e.unique_id for entity_id, e in _entities(hass, entry).items()}


def _moved(unique_ids: dict[str, str], old: str = DEVICE_ID, new: str = NEW_ID) -> dict[str, str]:
    """The same entity ids, with the unique ids of the new device id."""
    return {entity_id: unique_id.replace(f"{old}_", f"{new}_", 1) for entity_id, unique_id in unique_ids.items()}


async def _store_device_id(hass: HomeAssistant, entry: MockConfigEntry, device_id: str) -> None:
    hass.config_entries.async_update_entry(entry, data={**entry.data, "device_id": device_id})
    await hass.async_block_till_done()


@pytest.mark.parametrize("first_update", ["works", "fails"])
async def test_a_device_id_stored_while_not_loaded_is_followed_at_the_next_setup(
    hass: HomeAssistant, map_connector: MagicMock, first_update: str
) -> None:
    """A disabled entry, or Home Assistant stopped before it saved the entity registry."""
    entry = await _set_up(hass)
    before = _unique_ids(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await _store_device_id(hass, entry, NEW_ID)
    if first_update == "fails":
        map_connector.get_data.side_effect = DeviceNotFoundException()

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert (entry.state is ConfigEntryState.LOADED) == (first_update == "works")
    assert _unique_ids(hass, entry) == _moved(before)


def _add_second_set(hass: HomeAssistant, entry: MockConfigEntry, device_id: str) -> dict[str, str]:
    """What 1.4.0 left after the vacuum was paired again: a set under each device id, on one device."""
    [device] = _devices(hass, entry)
    first = _entities(hass, entry)
    for entity in first.values():
        er.async_get(hass).async_get_or_create(
            entity.domain, DOMAIN, entity.unique_id.replace(DEVICE_ID, device_id, 1),
            config_entry=entry, device_id=device.id, suggested_object_id=f"second_{entity.entity_id.split('.')[1]}",
            disabled_by=entity.disabled_by,
        )
    return {entity_id: uid for entity_id, uid in _unique_ids(hass, entry).items() if entity_id not in first}


async def test_a_second_set_from_before_stays_and_the_one_in_use_follows(
    hass: HomeAssistant, map_connector: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Dashboards may use the second set by now: neither set is moved, merged or deleted by the upgrade."""
    entry = await _set_up(hass)
    first = _unique_ids(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(60)
    second = _add_second_set(hass, entry, NEW_ID)
    assert len(second) == len(first)
    # One entity of the set in use was deleted: its older twin must not take its place.
    er.async_get(hass).async_remove(deleted := next(e for e in second if e.startswith("sensor.")))
    deleted_unique_id = second.pop(deleted)
    await _store_device_id(hass, entry, NEW_ID)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    upgraded = _unique_ids(hass, entry)
    assert upgraded.items() >= {**first, **second}.items()
    assert [uid for e, uid in upgraded.items() if e not in {**first, **second}] == [deleted_unique_id]

    await _store_device_id(hass, entry, "777")

    in_use = {e: uid for e, uid in upgraded.items() if e not in first}
    assert _unique_ids(hass, entry) == {**first, **_moved(in_use, NEW_ID, "777")}


async def test_the_first_device_id_coming_back_mixes_no_sets(
    hass: HomeAssistant, map_connector: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """With a second set from before, the first set is in use again, as in 1.4.0; an entity the user deleted
    from it comes back as a new one instead of taking over its twin in the second set."""
    entry = await _set_up(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(60)
    second = _add_second_set(hass, entry, NEW_ID)
    registry = er.async_get(hass)
    deleted = registry.async_get_entity_id("sensor", DOMAIN, f"{DEVICE_ID}_sensor_rooms")
    assert deleted is not None
    registry.async_remove(deleted)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert _unique_ids(hass, entry).items() >= second.items()


async def test_another_vacuums_settings_in_the_entry_take_no_entities(
    hass: HomeAssistant, map_connector: MagicMock
) -> None:
    """The original's login could put another vacuum into an entry; its history is not this vacuum's."""
    entry = await _set_up(hass)
    before = _unique_ids(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "device_id": NEW_ID, "mac": "11:22:33:44:55:66"}
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert _unique_ids(hass, entry).items() >= before.items()
