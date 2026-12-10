"""Every entry for a vacuum whose MAC is known gets that MAC (`format_mac`) as unique id.

Without it Home Assistant can't tell the vacuum is already set up (duplicates in the user flow),
and reauth can't check it's the same vacuum. v3.0.0-alpha-24's v2 YAML import created entries
without one.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.robot_vacuum_map.const import DOMAIN

from .const import HOST, MAC, PASSWORD, TOKEN, USERNAME
from .original_entries import OPTIONS

# The cloud reports MACs in upper case; how a stored one is written must not matter.
YAML_DATA = {
    "host": HOST,
    "token": TOKEN,
    "device_id": "428789378",
    "model": "viomi.vacuum.v8",
    "mac": MAC.upper(),
    "name": "Living room vacuum",
    "username": USERNAME,
    "password": PASSWORD,
    "server": "de",
    "used_map_api": None,
}


async def test_setup_fills_in_a_missing_unique_id_from_the_stored_mac(
    hass: HomeAssistant, map_connector: MagicMock
) -> None:
    """Entries already imported by 0.1.0 without a unique id get it at the next start."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id=None, data=YAML_DATA, options=OPTIONS)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.unique_id == MAC


async def test_setup_leaves_the_unique_id_empty_when_another_entry_has_the_mac(
    hass: HomeAssistant, map_connector: MagicMock
) -> None:
    other = MockConfigEntry(domain=DOMAIN, unique_id=MAC, source=config_entries.SOURCE_IGNORE, data={})
    other.add_to_hass(hass)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=None, data=YAML_DATA, options=OPTIONS)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.unique_id is None
    assert other.unique_id == MAC
