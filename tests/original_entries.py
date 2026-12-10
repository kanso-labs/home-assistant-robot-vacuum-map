"""Options and a stored session shaped as the original Xiaomi Cloud Map Extractor v3.0.0-alpha-24 (`688fe3e`) writes them.

Robot Vacuum Map does not carry Better's import from the original, so only the shapes its tests share are left here.
Values are made up.
"""

from __future__ import annotations

from custom_components.robot_vacuum_map.config_flow import XiaomiCloudMapExtractorFlowHandler

OPTIONS = {
    "image_config": XiaomiCloudMapExtractorFlowHandler._default_image_config(),
    "colors": XiaomiCloudMapExtractorFlowHandler._default_colors(),
    "room_colors": {"16": [10, 20, 30, 255]},
    "drawables": ["charger", "path", "room_names"],
    "sizes": {"charger_radius": 6},
    "texts": [],
}
# Shape written by store.save_connector_config (XiaomiCloudConnectorConfig); values are made up.
SESSION = {
    "connector_config": {
        "username": "user@example.com",
        "password": "made-up-password",
        "server": "de",
        "user_id": "2",
        "c_user_id": "c2",
        "service_token": "made-up-service-token",
        "expiration": "2030-01-01T00:00:00+00:00",
        "ssecurity": "made-up-ssecurity",
        "device_id": "ABCDEFGHIJKLMNOP",
    }
}
