"""The ids an entry and its entities are known by.

- An entry without a unique id: v3.0.0-alpha-24's v2 YAML import created them with only the MAC in `data`.
- A vacuum paired again in Xiaomi Home, whose new device id its entities follow.

What is left of Better's `migration.py`, whose import from the original integration Robot Vacuum Map does not carry.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE_ID, CONF_MAC
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, format_mac

from .const import DOMAIN
from .store import STAGED_LOGINS

_LOGGER = logging.getLogger(__name__)


def unique_id_taken(hass: HomeAssistant, unique_id: str, entry_id: str | None = None) -> bool:
    """Whether an entry of this integration other than `entry_id` (ignored ones too) has this unique id."""
    return any(
        entry.unique_id == unique_id and entry.entry_id != entry_id
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=True)
    )


@callback
def async_fill_unique_id(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Give an entry without unique id the stored MAC (`format_mac`), unless another entry has it."""
    if entry.unique_id is not None or entry.entry_id in hass.data.get(STAGED_LOGINS, {}):
        return
    if not (mac := entry.data.get(CONF_MAC)):
        return
    if unique_id_taken(hass, mac := format_mac(mac), entry.entry_id):
        return
    hass.config_entries.async_update_entry(entry, unique_id=mac)


def _split_unique_id(registry_entry: er.RegistryEntry) -> tuple[str, str]:
    """The device id in an entity's unique id, and the rest of it (`_<entity domain>_<key>`)."""
    device_id, separator, key = registry_entry.unique_id.partition(f"_{registry_entry.domain}_")
    return device_id, separator + key


@callback
def async_follow_device_id(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Move the vacuum's entities to the device id in `entry`, keeping their entity ids and history.

    A vacuum paired again in Xiaomi Home keeps its MAC and can get a new device id, which unique ids
    start with: without this, setup registers a second set of entities and the first goes unavailable. Runs at
    every setup rather than where the device id is stored, so a crash between saving the entry and the
    registry can't leave them apart.

    Nothing moves once an entity has the current device id: users who already got a second set keep the one
    in use. Of several older sets the newest moves: nothing records which one was in use, and it was, unless
    Xiaomi had given back an older device id. An entry can be given another vacuum's settings, so only
    entities of a device with the entry's MAC move.
    """
    device_id, mac = entry.data.get(CONF_DEVICE_ID), entry.data.get(CONF_MAC)
    if not device_id or not mac:
        return
    registry = er.async_get(hass)
    ours = [e for e in er.async_entries_for_config_entry(registry, entry.entry_id) if e.platform == DOMAIN]
    if any(_split_unique_id(e)[0] == device_id for e in ours):
        return
    connection = (CONNECTION_NETWORK_MAC, format_mac(mac))
    vacuum_devices = {
        device.id
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        if connection in device.connections
    }
    same_vacuum = [e for e in ours if e.device_id in vacuum_devices]
    if not same_vacuum:
        return
    previous_id = _split_unique_id(max(same_vacuum, key=lambda e: e.created_at))[0]
    moved = False
    for registry_entry in same_vacuum:
        old_id, key = _split_unique_id(registry_entry)
        unique_id = f"{device_id}{key}"
        if old_id != previous_id or registry.async_get_entity_id(registry_entry.domain, DOMAIN, unique_id):
            continue
        registry.async_update_entity(registry_entry.entity_id, new_unique_id=unique_id)
        moved = True
    if moved:
        _LOGGER.info("Kept the entities of %s, which has a new device id in Xiaomi Cloud", entry.title)
