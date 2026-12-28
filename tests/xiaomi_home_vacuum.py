"""Xiaomi Home's device and entities for the S20+, as its registries hold them beside this integration's."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.robot_vacuum_map.xiaomi_home import XIAOMI_HOME_DOMAIN

from .harness import MockConfigEntry

VACUUM, POSITION = "vacuum.s20", "sensor.s20_position"


def add_xiaomi_home(hass: HomeAssistant, device_id: str) -> dr.DeviceEntry:
    """Xiaomi Home's device for the vacuum, with its vacuum entity and position sensor."""
    entry = MockConfigEntry(domain=XIAOMI_HOME_DOMAIN)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(XIAOMI_HOME_DOMAIN, f"de_{device_id}")}
    )
    prefix = f"xiaomi_home.xiaomi_de_{device_id}_b108gl"
    for entity_id, unique_id in ((VACUUM, f"{prefix}_s_2_vacuum"), (POSITION, f"{prefix}_vacuum_position_p_7_4")):
        domain, object_id = entity_id.split(".")
        er.async_get(hass).async_get_or_create(
            domain, XIAOMI_HOME_DOMAIN, unique_id, config_entry=entry, device_id=device.id,
            suggested_object_id=object_id,
        )
    return device
