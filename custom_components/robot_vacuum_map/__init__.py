from __future__ import annotations

import logging
from enum import Enum
from typing import Any

from aiohttp import ClientSession
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.const import (
    CONF_HOST,
    CONF_TOKEN,
    CONF_MAC,
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_MODEL,
    CONF_DEVICE_ID
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from vacuum_map_parser_base.config.color import ColorsPalette, SupportedColor
from vacuum_map_parser_base.config.drawable import Drawable
from vacuum_map_parser_base.config.image_config import ImageConfig, TrimConfig
from vacuum_map_parser_base.config.size import Sizes, Size
from vacuum_map_parser_base.config.text import Text

from .button import FORCE_UPDATE_KEY
from .connector import XiaomiCloudMapExtractorConnector
from .connector.model import XiaomiCloudMapExtractorConnectorConfiguration
from .connector.xiaomi_cloud.client import XiaomiCloudClientConfig
from .connector.vacuums.base.model import VacuumApi, unsupported_cause
from .const import (
    CONF_SERVER,
    CONF_USED_MAP_API,
    PLATFORMS,
    CONF_SIZES,
    CONF_COLORS,
    CONF_DRAWABLES,
    CONF_IMAGE_CONFIG,
    CONF_IMAGE_CONFIG_SCALE,
    CONF_IMAGE_CONFIG_ROTATE,
    CONF_IMAGE_CONFIG_TRIM_LEFT,
    CONF_IMAGE_CONFIG_TRIM_RIGHT,
    CONF_IMAGE_CONFIG_TRIM_TOP,
    CONF_IMAGE_CONFIG_TRIM_BOTTOM,
    CONF_IMAGE_CONFIG_FIT_TO_EXPLORED,
    CONF_ROOM_COLORS,
    DOMAIN,
)
from .coordinator import XiaomiCloudMapExtractorDataUpdateCoordinator
from .issues import (
    async_check_format_upgrade,
    async_check_settings,
    async_check_unsupported,
    async_clear_entry_state,
    async_warn_unknown_format,
    issue_ids,
)
from .store import (
    STAGED_LOGINS,
    login_guard,
    has_committed_owner,
    owns_session,
    UNSAVED_SESSIONS,
    parse_session_data,
    remove_connector_config,
    restore_connector_config,
    save_connector_config,
)
from .types import XiaomiCloudMapExtractorConfigEntry, XiaomiCloudMapExtractorRuntimeData
from .unique_id import async_fill_unique_id, async_follow_device_id
from .xiaomi_home import XiaomiHomeProperties, xiaomi_home_device_id

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@callback
def _async_enable_force_update_button(
    hass: HomeAssistant, entry: XiaomiCloudMapExtractorConfigEntry
) -> None:
    """Re-enable the force_update button when it was only disabled or hidden by the integration."""
    device_id = entry.data.get(CONF_DEVICE_ID)
    if not device_id:
        return
    expected_unique_id = f"{device_id}_{BUTTON_DOMAIN}_{FORCE_UPDATE_KEY}"
    registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity_entry.domain != BUTTON_DOMAIN or entity_entry.unique_id != expected_unique_id:
            continue
        if entity_entry.disabled_by is er.RegistryEntryDisabler.USER:
            continue
        updates: dict[str, Any] = {}
        if entity_entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION:
            updates["disabled_by"] = None
        if entity_entry.hidden_by is er.RegistryEntryHider.INTEGRATION:
            updates["hidden_by"] = None
        if updates:
            registry.async_update_entity(entity_entry.entity_id, **updates)


async def async_setup_entry(hass: HomeAssistant, entry: XiaomiCloudMapExtractorConfigEntry) -> bool:
    if entry.entry_id in hass.data.get(STAGED_LOGINS, {}):
        raise ConfigEntryNotReady("Waiting for the first login to finish")
    unreadable_session: list[str] = []
    async_fill_unique_id(hass, entry)
    async_follow_device_id(hass, entry)
    _async_enable_force_update_button(hass, entry)
    async_warn_unknown_format(hass, entry)
    async_check_format_upgrade(hass, entry)
    async_check_unsupported(hass, entry)
    async_check_settings(hass, entry)
    settings = entry.data
    xcme_configuration = to_configuration(entry)
    # Xiaomi Home, when it has the same vacuum: its device is the map device's via_device, and its entities
    # tell the vacuum's status and live properties before the vacuum is asked (xiaomi_home.py).
    via_device_id = xiaomi_home_device_id(hass, xcme_configuration.server, xcme_configuration.device_id)
    xiaomi_home = None
    if via_device_id is not None:
        xiaomi_home = XiaomiHomeProperties(hass, via_device_id)
        xcme_configuration.live_properties = xiaomi_home
    # Only a YAML import the cloud lookup failed for lacks the MAC, and to_configuration starts reauth for it.
    mac = xcme_configuration.mac
    assert mac is not None

    def session_creator() -> ClientSession:
        return async_create_clientsession(hass)

    current = login_guard(hass, mac)
    # A session an earlier setup could not store: it is newer than the stored one.
    unsaved = hass.data.get(UNSAVED_SESSIONS, {}).get(entry.entry_id)
    session_config = None
    if unsaved is None:
        try:
            session_config = await restore_connector_config(hass, mac, unreadable_session.append)
        except (HomeAssistantError, OSError) as err:
            unreadable_session.append(type(err).__name__)
    else:
        session_config = parse_session_data(unsaved, unreadable_session.append)

    async def session_saver(config: XiaomiCloudClientConfig) -> None:
        # Renewed sessions and background logins must survive a restart, otherwise every restart
        # after the stored session expires means another password login (and another captcha).
        try:
            await save_connector_config(hass, mac, config, owner=entry, current=current)
        except Exception:
            if current() and owns_session(hass, entry, mac):
                hass.data.setdefault(UNSAVED_SESSIONS, {})[entry.entry_id] = config
            raise

    xcme_connector = XiaomiCloudMapExtractorConnector(
        session_creator, xcme_configuration, session_config, session_saver
    )
    if unsaved is not None:
        try:
            await save_connector_config(
                hass, mac, unsaved, owner=entry,
                current=lambda: current() and hass.data.get(UNSAVED_SESSIONS, {}).get(entry.entry_id) is unsaved,
            )
        except Exception as err:
            error_type = type(err).__name__
            xcme_connector.health.record(
                "cloud_session", "degraded", "session_save_failed", {"error_type": error_type}
            )
            _LOGGER.warning("Could not save the Xiaomi Cloud session (%s). Using it in memory", error_type)
    for error_type in unreadable_session:
        xcme_connector.health.record(
            "cloud_session", "degraded", "stored_session_unreadable", {"error_type": error_type}
        )
    xcme_update_coordinator = XiaomiCloudMapExtractorDataUpdateCoordinator(hass, xcme_connector, entry, settings)
    # Set before the first refresh so a reauth flow started by it can read why it was started.
    entry.runtime_data = XiaomiCloudMapExtractorRuntimeData(xcme_update_coordinator, via_device_id)
    await xcme_update_coordinator.async_config_entry_first_refresh()
    if xiaomi_home is not None and (position := xcme_connector.position_property()):
        # Xiaomi Home reports the robot's position far more often than the map is downloaded, so each
        # report redraws the map from its last download.
        entry.async_on_unload(xiaomi_home.async_watch(*position, xcme_update_coordinator.async_redraw))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: XiaomiCloudMapExtractorConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: XiaomiCloudMapExtractorConfigEntry) -> None:
    async_clear_entry_state(hass, entry.entry_id)
    for issue_id in issue_ids(entry.entry_id):
        ir.async_delete_issue(hass, DOMAIN, issue_id)
    hass.data.get(UNSAVED_SESSIONS, {}).pop(entry.entry_id, None)
    mac = entry.data.get(CONF_MAC) or hass.data.get(STAGED_LOGINS, {}).get(entry.entry_id)
    if mac and not has_committed_owner(hass, mac, excluding=entry):
        # The stored session holds the password and session tokens; it must not outlive the entry.
        await remove_connector_config(hass, mac)


async def async_reload_entry(hass: HomeAssistant, entry: XiaomiCloudMapExtractorConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def to_configuration(entry: XiaomiCloudMapExtractorConfigEntry) -> XiaomiCloudMapExtractorConnectorConfiguration:
    host = entry.data[CONF_HOST]
    token = entry.data[CONF_TOKEN]
    device_id = entry.data[CONF_DEVICE_ID]
    if device_id is None:
        # Imported from YAML while the cloud lookup failed: logging in once fills in the device.
        raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="vacuum_not_looked_up")
    model = entry.data[CONF_MODEL]
    mac = entry.data[CONF_MAC]
    username = entry.data[CONF_USERNAME]
    password = entry.data[CONF_PASSWORD]
    server = entry.data[CONF_SERVER]
    used_api = VacuumApi.configured(entry.data[CONF_USED_MAP_API], model)

    scale = entry.options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_SCALE]
    rotate = entry.options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_ROTATE]
    trim_left = entry.options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_TRIM_LEFT]
    trim_right = entry.options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_TRIM_RIGHT]
    trim_top = entry.options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_TRIM_TOP]
    trim_bottom = entry.options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_TRIM_BOTTOM]
    image_config = ImageConfig(scale, rotate, TrimConfig(trim_left, trim_right, trim_top, trim_bottom))
    fit_to_explored = entry.options[CONF_IMAGE_CONFIG].get(CONF_IMAGE_CONFIG_FIT_TO_EXPLORED, False)

    # Options written by a newer parser or another fork may name keys the installed parser doesn't
    # know: they are skipped with one warning instead of failing setup.
    unknown: list[str] = []
    colors = ColorsPalette(
        {color: tuple(v) for k, v in entry.options[CONF_COLORS].items()
         if (color := _known(SupportedColor, k, unknown)) is not None},
        {k: tuple(v) for k, v in entry.options[CONF_ROOM_COLORS].items()},
    )
    drawables = [
        drawable for e in entry.options[CONF_DRAWABLES]
        if (drawable := _known(Drawable, e, unknown)) is not None
    ]
    sizes = Sizes({
        size: v for k, v in entry.options[CONF_SIZES].items()
        if (size := _known(Size, k, unknown)) is not None
    })
    if unknown:
        _LOGGER.warning(
            "Skipping map options this version doesn't know (%s); open the options to save them again",
            ", ".join(sorted(unknown)),
        )
    texts: list[Text] = []

    return XiaomiCloudMapExtractorConnectorConfiguration(
        host=host,
        token=token,
        username=username,
        password=password,
        server=server,
        used_api=used_api,
        device_id=device_id,
        mac=mac,
        model=model,
        image_config=image_config,
        colors=colors,
        drawables=drawables,
        sizes=sizes,
        texts=texts,
        fit_to_explored=fit_to_explored,
        unsupported_cause=unsupported_cause(entry.data[CONF_USED_MAP_API], model),
    )


def _known[E: Enum](kind: type[E], value: Any, unknown: list[str]) -> E | None:
    try:
        return kind(value)
    except ValueError:
        unknown.append(str(value))
        return None
