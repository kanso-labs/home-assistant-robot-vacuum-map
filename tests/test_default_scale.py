"""A new entry draws the map four times the size of the cloud map's grid, with the elements' sizes multiplied
to match (#76). At scale 1 the S20+'s map came out 144 x 245, too small for a card. An entry set up earlier
keeps the scale and sizes its options hold."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from vacuum_map_parser_base.config.size import Size, Sizes

from custom_components.robot_vacuum_map.const import (
    CONF_IMAGE_CONFIG,
    CONF_IMAGE_CONFIG_SCALE,
    CONF_SIZES,
    CONF_USED_MAP_API,
    DOMAIN,
)
from custom_components.robot_vacuum_map.types import XiaomiCloudMapExtractorConfigEntry

from .const import HOST, PASSWORD, TOKEN, USERNAME
from .former_releases import DATA_0_13, OPTIONS_0_13


async def test_a_new_entry_draws_at_four_times_the_grid(
        hass: HomeAssistant, cloud_connector: MagicMock, no_store: MagicMock
) -> None:
    configure = hass.config_entries.flow.async_configure
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    await configure(flow["flow_id"], {"next_step_id": "auth_credentials"})
    await configure(flow["flow_id"], {"username": USERNAME, "password": PASSWORD})
    result = await configure(flow["flow_id"], {"host": HOST, "token": TOKEN, CONF_USED_MAP_API: "VIOMI"})

    options = result["options"]
    assert options[CONF_IMAGE_CONFIG][CONF_IMAGE_CONFIG_SCALE] == 4
    assert options[CONF_SIZES] == {size.value: value * 4 for size, value in Sizes.SIZES.items()}
    assert options[CONF_SIZES][Size.PATH_WIDTH.value] == 4
    assert options[CONF_SIZES][Size.VACUUM_RADIUS.value] == 24


def test_an_entry_keeps_the_scale_its_options_hold() -> None:
    """The default changes nothing for an entry that has options: they are read as stored."""
    from custom_components.robot_vacuum_map.connector.model import XiaomiCloudMapExtractorConnectorConfiguration
    from custom_components.robot_vacuum_map import to_configuration

    options = {**OPTIONS_0_13, CONF_IMAGE_CONFIG: {**OPTIONS_0_13[CONF_IMAGE_CONFIG], CONF_IMAGE_CONFIG_SCALE: 1}}
    entry = MagicMock(spec=XiaomiCloudMapExtractorConfigEntry, data=DATA_0_13, options=options)

    configuration = to_configuration(entry)

    assert isinstance(configuration, XiaomiCloudMapExtractorConnectorConfiguration)
    assert configuration.image_config.scale == 1
