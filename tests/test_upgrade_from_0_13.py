"""An entry Robot Vacuum Map 0.13.x created sets up unchanged on Better's code.

0.13.8 is the last release before the integration was rebased on Better Xiaomi Cloud Map Extractor.
Its config flow wrote the entry, options and stored cloud session of `former_releases.py`, and its platforms
registered the entities there. The upgrade must keep every one of them: the same entity ids, on the same device,
with no duplicate, and the stored session reused without a new login.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.robot_vacuum_map.const import DOMAIN

from .const import MAC
from .former_releases import (
    DATA_0_13,
    DEVICE_ID,
    ENABLED_0_13,
    ENTITIES_0_13,
    OPTIONS_0_13,
    SESSION_0_13,
    add_0_13_entry,
)

async def test_entry_from_0_13_sets_up_with_its_options(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock
) -> None:
    entry = add_0_13_entry(hass, hass_storage)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id == MAC
    assert dict(entry.data) == DATA_0_13
    assert dict(entry.options) == OPTIONS_0_13
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_entry_from_0_13_keeps_its_entity_ids_and_device(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock
) -> None:
    entry = add_0_13_entry(hass, hass_storage)
    devices = dr.async_get(hass)
    [device] = dr.async_entries_for_config_entry(devices, entry.entry_id)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert {e.entity_id for e in entities} == set(ENTITIES_0_13.values())
    for (domain, key), entity_id in ENTITIES_0_13.items():
        registry_entry = registry.async_get(entity_id)
        assert registry_entry.unique_id == f"{DEVICE_ID}_{domain}_{key}"
        assert registry_entry.platform == DOMAIN
        assert registry_entry.device_id == device.id
    assert dr.async_entries_for_config_entry(devices, entry.entry_id) == [devices.async_get(device.id)]
    for entity_id in (ENTITIES_0_13[key] for key in ENABLED_0_13):
        assert hass.states.get(entity_id) is not None


async def test_entry_from_0_13_reuses_its_stored_session(
    hass: HomeAssistant, hass_storage: dict[str, Any], map_connector: MagicMock
) -> None:
    """The session 0.13.8 stored, its passToken included, reaches the connector, so no login is needed."""
    from custom_components.robot_vacuum_map import XiaomiCloudMapExtractorConnector

    entry = add_0_13_entry(hass, hass_storage)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    [call] = XiaomiCloudMapExtractorConnector.call_args_list
    restored = call.args[2]
    stored = SESSION_0_13["connector_config"]
    assert restored.service_token == stored["service_token"]
    assert restored.ssecurity == stored["ssecurity"]
    assert restored.pass_token == stored["pass_token"]
    assert restored.expiration.isoformat() == stored["expiration"]
