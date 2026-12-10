"""Entries without a unique id: v3.0.0-alpha-24's v2 YAML import created them with only the MAC in `data`.

What is left of Better's `migration.py`, whose import from the original integration Robot Vacuum Map does not carry.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_MAC
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import format_mac

from .const import DOMAIN


def unique_id_taken(hass: HomeAssistant, unique_id: str, entry_id: str | None = None) -> bool:
    """Whether an entry of this integration other than `entry_id` (ignored ones too) has this unique id."""
    return any(
        entry.unique_id == unique_id and entry.entry_id != entry_id
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=True)
    )


@callback
def async_fill_unique_id(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Give an entry without unique id the stored MAC (`format_mac`), unless another entry has it."""
    if entry.unique_id is not None or not (mac := entry.data.get(CONF_MAC)):
        return
    if unique_id_taken(hass, mac := format_mac(mac), entry.entry_id):
        return
    hass.config_entries.async_update_entry(entry, unique_id=mac)
