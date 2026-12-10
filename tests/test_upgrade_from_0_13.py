"""An entry Robot Vacuum Map 0.13.x created sets up unchanged on Better's code.

0.13.8 is the last release before the integration was rebased on Better Xiaomi Cloud Map Extractor.
Its config flow wrote the entry, options and stored cloud session below, and its platforms registered
the entities below. The upgrade must keep every one of them: the same entity ids, on the same device,
with no duplicate, and the stored session reused without a new login.

The shapes are written out rather than built from the current code, so that a change to the code
cannot change what they say 0.13.8 left behind. Values are made up.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.robot_vacuum_map.const import DOMAIN

from .const import HOST, MAC, PASSWORD, TOKEN, USERNAME

DEVICE_ID = "123456789"

# What 0.13.8's `async_step_confirm_data` stored for a vacuum, an S20+ here.
DATA_0_13 = {
    "host": HOST,
    "token": TOKEN,
    "device_id": DEVICE_ID,
    "model": "xiaomi.vacuum.b108gl",
    "mac": MAC,
    "name": "Living room vacuum",
    "username": USERNAME,
    "password": PASSWORD,
    "server": "de",
    "used_map_api": "XIAOMI",
}
# 0.13.8's default options: the map drawn at 4x, the sizes multiplied to match, and the drawables it
# turned on by default.
OPTIONS_0_13 = {
    "image_config": {"scale": 4, "rotate": 0, "trim_left": 0, "trim_right": 0, "trim_top": 0, "trim_bottom": 0},
    "colors": {
        "color_map_inside": [32, 115, 185, 255],
        "color_map_outside": [19, 87, 148, 255],
        "color_map_wall": [100, 196, 254, 255],
        "color_map_wall_v2": [93, 109, 126, 255],
        "color_grey_wall": [93, 109, 126, 255],
        "color_cleaned_area": [127, 127, 127, 127],
        "color_path": [147, 194, 238, 255],
        "color_goto_path": [0, 255, 0, 255],
        "color_predicted_path": [255, 255, 0, 255],
        "color_zones": [173, 216, 255, 143],
        "color_zones_outline": [173, 216, 255, 255],
        "color_virtual_walls": [255, 0, 0, 255],
        "color_new_discovered_area": [64, 64, 64, 255],
        "color_carpets": [169, 247, 169, 255],
        "color_no_carpet_zones": [255, 33, 55, 127],
        "color_no_carpet_zones_outline": [255, 0, 0, 255],
        "color_no_go_zones": [255, 33, 55, 127],
        "color_no_go_zones_outline": [255, 0, 0, 255],
        "color_mop_path": [255, 255, 255, 72],
        "color_no_mop_zones": [163, 130, 211, 127],
        "color_no_mop_zones_outline": [163, 130, 211, 255],
        "color_charger": [102, 254, 218, 127],
        "color_charger_outline": [102, 254, 218, 127],
        "color_robo": [255, 255, 255, 255],
        "color_robo_outline": [0, 0, 0, 255],
        "color_room_names": [0, 0, 0, 255],
        "color_obstacle": [0, 0, 0, 128],
        "color_ignored_obstacle": [0, 0, 0, 128],
        "color_obstacle_with_photo": [0, 0, 0, 128],
        "color_ignored_obstacle_with_photo": [0, 0, 0, 128],
        "color_unknown": [0, 0, 0, 255],
        "color_scan": [223, 223, 223, 255],
    },
    "room_colors": {},
    "drawables": [
        "charger",
        "cleaned_area",
        "goto_path",
        "mop_path",
        "no_go_zones",
        "no_mopping_zones",
        "obstacles",
        "obstacles_with_photo",
        "path",
        "predicted_path",
        "vacuum_position",
        "virtual_walls",
        "zones",
    ],
    "sizes": {
        "vacuum_radius": 24,
        "path_width": 4,
        "ignored_obstacle_radius": 12,
        "ignored_obstacle_with_photo_radius": 12,
        "mop_path_width": 64,
        "obstacle_radius": 12,
        "obstacle_with_photo_radius": 12,
        "charger_radius": 24,
    },
    "texts": [],
}
# What 0.13.8's `save_connector_config` wrote: `asdict` of its session, the expiration naive.
SESSION_0_13 = {
    "connector_config": {
        "username": USERNAME,
        "password": PASSWORD,
        "server": "de",
        "user_id": "2",
        "c_user_id": "made-up-c-user-id",
        "service_token": "made-up-service-token",
        "expiration": "2030-01-01T00:00:00",
        "ssecurity": "made-up-ssecurity",
        "device_id": "ABCDEFGHIJKLMNOP",
        "pass_token": "made-up-pass-token",
    }
}
# Every entity 0.13.8 registered for a vacuum, as (entity domain, key), and the entity id it got.
# Unique ids are `<device_id>_<entity domain>_<key>`.
SENSOR_KEYS_0_13 = [
    "charger_position",
    "cleaned_rooms_ids",
    "goto_path",
    "goto_position",
    "goto_predicted_path",
    "ignored_obstacles",
    "ignored_obstacles_with_photo",
    "map_name",
    "mop_path",
    "no_carpet_areas",
    "no_go_areas",
    "no_mopping_areas",
    "obstacles",
    "obstacles_with_photo",
    "path",
    "rooms",
    "vacuum_position",
    "vacuum_room_id",
    "vacuum_room_name",
    "walls",
    "zones",
]
ENTITIES_0_13 = {
    ("binary_sensor", "is_map_empty"): "binary_sensor.living_room_vacuum_map_empty",
    ("button", "force_update"): "button.living_room_vacuum_force_map_update",
    ("camera", "live_map"): "camera.living_room_vacuum_live_map",
    ("image", "live_map"): "image.living_room_vacuum_live_map",
    ("switch", "auto_update"): "switch.living_room_vacuum_update_map",
    **{("sensor", key): f"sensor.living_room_vacuum_{key}" for key in SENSOR_KEYS_0_13},
}
# Enabled on a typical install; 0.13.8 registered the rest disabled by the integration.
ENABLED_0_13 = {("image", "live_map"), ("switch", "auto_update"), ("sensor", "rooms")}


def add_0_13_entry(hass: HomeAssistant, hass_storage: dict[str, Any]) -> MockConfigEntry:
    """The entry, device, entities and stored session 0.13.8 leaves behind."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        source=SOURCE_USER,
        unique_id=MAC,
        title="Living room vacuum",
        data=DATA_0_13,
        options=OPTIONS_0_13,
    )
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, MAC)},
        identifiers={(DOMAIN, DEVICE_ID)},
        name="Living room vacuum",
    )
    registry = er.async_get(hass)
    for (domain, key), entity_id in ENTITIES_0_13.items():
        registry.async_get_or_create(
            domain,
            DOMAIN,
            f"{DEVICE_ID}_{domain}_{key}",
            config_entry=entry,
            device_id=device.id,
            suggested_object_id=entity_id.split(".", 1)[1],
            disabled_by=None if (domain, key) in ENABLED_0_13 else er.RegistryEntryDisabler.INTEGRATION,
        )
    key = f"{DOMAIN}_{MAC}"
    hass_storage[key] = {"version": 1, "key": key, "data": SESSION_0_13}
    return entry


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
