"""The stored Xiaomi session, which must never print its secrets."""

import datetime

from custom_components.robot_vacuum_map.connector.xiaomi_cloud.session import XiaomiCloudConnectorConfig

PASSWORD = "hunter2-password"
SERVICE_TOKEN = "t0k3n-service"
SSECURITY = "s3cr3t-ssecurity"
PASS_TOKEN = "p4ss-token"
USERNAME = "user@example.com"


def test_keeps_the_secrets_out_of_the_connector_config_repr() -> None:
    config = XiaomiCloudConnectorConfig(
        username=USERNAME,
        password=PASSWORD,
        server="de",
        user_id="42",
        c_user_id="c-42",
        service_token=SERVICE_TOKEN,
        expiration=datetime.datetime(2026, 1, 1),
        ssecurity=SSECURITY,
        device_id="abcdef",
        pass_token=PASS_TOKEN,
    )

    text = repr(config)

    for secret in (USERNAME, PASSWORD, SERVICE_TOKEN, SSECURITY, PASS_TOKEN):
        assert secret not in text
    assert "server='de'" in text
