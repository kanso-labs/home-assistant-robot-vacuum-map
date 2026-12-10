"""Setting the integration up beside Xiaomi Home: the map's device names Xiaomi Home's as its via device, and
each position Xiaomi Home reports redraws the map without a download."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components import robot_vacuum_map
from custom_components.robot_vacuum_map.connector import XiaomiCloudMapExtractorConnector
from custom_components.robot_vacuum_map.connector.model import (
    XiaomiCloudMapExtractorConnectorStatus,
    XiaomiCloudMapExtractorData,
)
from custom_components.robot_vacuum_map.const import DOMAIN
from custom_components.robot_vacuum_map.coordinator import XiaomiCloudMapExtractorDataUpdateCoordinator
from custom_components.robot_vacuum_map.xiaomi_home import XIAOMI_HOME_DOMAIN, XiaomiHomeProperties

from .const import ENTRY_DATA, MAC
from .original_entries import OPTIONS

DEVICE_ID = ENTRY_DATA["device_id"]
POSITION_UNIQUE_ID = f"xiaomi_home.xiaomi_de_{DEVICE_ID}_b108gl_vacuum_position_p_7_4"


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=MAC, title="Living room vacuum", data=ENTRY_DATA,
                            options=OPTIONS)
    entry.add_to_hass(hass)
    return entry


def _xiaomi_home_vacuum(hass: HomeAssistant) -> tuple[MockConfigEntry, dr.DeviceEntry]:
    entry = MockConfigEntry(domain=XIAOMI_HOME_DOMAIN)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(XIAOMI_HOME_DOMAIN, f"de_{DEVICE_ID}")}, name="S20+"
    )
    return entry, device


def _configuration():
    """The configuration setup built the connector with, read from the class `map_connector` patches."""
    return robot_vacuum_map.XiaomiCloudMapExtractorConnector.call_args.args[1]


def _map_device(hass: HomeAssistant, entry: MockConfigEntry) -> dr.DeviceEntry:
    return dr.async_get(hass).async_get_device_by_identifier((DOMAIN, DEVICE_ID), entry.entry_id)


async def test_without_xiaomi_home_nothing_changes(hass: HomeAssistant, map_connector: MagicMock) -> None:
    entry = _entry(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert _map_device(hass, entry).via_device_id is None
    assert entry.runtime_data.via_device_id is None
    assert _configuration().live_properties is None
    map_connector.position_property.assert_not_called()


async def test_connects_the_map_via_xiaomi_home_s_vacuum(hass: HomeAssistant, map_connector: MagicMock) -> None:
    _, vacuum = _xiaomi_home_vacuum(hass)
    map_connector.position_property.return_value = None
    entry = _entry(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device = _map_device(hass, entry)
    assert device.via_device_id == vacuum.id
    assert device.id != vacuum.id
    assert entry.runtime_data.via_device_id == vacuum.id
    assert isinstance(_configuration().live_properties, XiaomiHomeProperties)


async def test_redraws_the_map_each_time_xiaomi_home_moves_the_robot(
        hass: HomeAssistant, map_connector: MagicMock
) -> None:
    """Xiaomi Home's position sensor redraws the map and nothing is downloaded; unloading stops it."""
    xiaomi_home, vacuum = _xiaomi_home_vacuum(hass)
    position = er.async_get(hass).async_get_or_create(
        "sensor", XIAOMI_HOME_DOMAIN, POSITION_UNIQUE_ID, config_entry=xiaomi_home, device_id=vacuum.id
    )
    hass.states.async_set(position.entity_id, '{"position":[0,0,0]}')
    map_connector.position_property.return_value = (7, 4)
    redrawn = XiaomiCloudMapExtractorData(status=XiaomiCloudMapExtractorConnectorStatus.OK, map_image=b"moved")
    map_connector.redraw.return_value = redrawn
    entry = _entry(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    map_connector.get_data.reset_mock()

    hass.states.async_set(position.entity_id, '{"position":[400,0,0]}')
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.data is redrawn
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set(position.entity_id, '{"position":[800,0,0]}')
    await hass.async_block_till_done()

    map_connector.redraw.assert_awaited_once()
    map_connector.get_data.assert_not_awaited()


@pytest.mark.parametrize("redrawn", [True, False])
async def test_redraws_without_putting_the_next_refresh_off(hass: HomeAssistant, redrawn: bool) -> None:
    """The robot moves every couple of seconds, and the downloads keep their pace.

    A coordinator reschedules its refresh whenever it is handed new data, so a redraw that did would hold
    the downloads off for as long as the robot moved.
    """
    data = XiaomiCloudMapExtractorData() if redrawn else None
    connector = MagicMock()
    connector.redraw = AsyncMock(return_value=data)
    coordinator = XiaomiCloudMapExtractorDataUpdateCoordinator(hass, connector)
    listener = MagicMock()
    remove_listener = coordinator.async_add_listener(listener)

    with patch.object(coordinator, "_schedule_refresh") as schedule_refresh:
        coordinator.async_redraw(MagicMock())
        await hass.async_block_till_done()
    remove_listener()

    assert listener.called is redrawn
    assert coordinator.data is data
    schedule_refresh.assert_not_called()



def _extractor(redrawn) -> XiaomiCloudMapExtractorConnector:
    """A connector holding a downloaded map, whose vacuum redraws it as `redrawn`."""
    extractor = XiaomiCloudMapExtractorConnector(MagicMock(), MagicMock(), None)
    extractor._vacuum_connector = MagicMock()
    extractor._vacuum_connector.redraw = AsyncMock(return_value=redrawn)
    extractor._map_cache.map_data = MagicMock(map_name="3")
    extractor._map_cache.map_data_raw = b"raw map"
    extractor._map_cache.map_image = b"before"
    return extractor


async def test_connector_redraws_from_the_last_download() -> None:
    """The redrawn map keeps the downloaded map's name, and the image's date moves with the image."""
    redrawn = MagicMock(map_name=None)
    extractor = _extractor(redrawn)

    with patch("custom_components.robot_vacuum_map.connector.to_image", return_value=b"after"):
        data = await extractor.redraw()

    extractor._vacuum_connector.redraw.assert_awaited_once_with(b"raw map")
    assert data.map_data is redrawn
    assert redrawn.map_name == "3"
    assert data.map_image == b"after"
    assert data.last_real_update_timestamp is not None
    assert data is not extractor._map_cache


async def test_connector_keeps_the_date_of_an_image_that_did_not_change() -> None:
    extractor = _extractor(MagicMock())

    with patch("custom_components.robot_vacuum_map.connector.to_image", return_value=b"before"):
        data = await extractor.redraw()

    assert data.last_real_update_timestamp is None


async def test_connector_redraws_nothing_while_automatic_updates_are_off() -> None:
    extractor = _extractor(MagicMock())
    extractor.set_auto_updating(False)

    assert await extractor.redraw() is None
    extractor._vacuum_connector.redraw.assert_not_awaited()


async def test_connector_redraws_nothing_the_vacuum_does_not_redraw() -> None:
    assert await _extractor(None).redraw() is None
