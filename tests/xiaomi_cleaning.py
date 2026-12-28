"""The cloud and the clean of `test_xiaomi_live_data.py`, for the tests of Robot Vacuum Map's own Xiaomi class.

A test module may not import another (`test_suite_layout.py`), and that one stays as Better has it, so what
`test_vacuum_b108gl.py` and `test_vacuum_xiaomi_home.py` need of it is repeated here. Everything is synthetic.
"""

from __future__ import annotations

import json
import struct
import zlib
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from custom_components.robot_vacuum_map.connector.xiaomi_cloud.client import (
    ApiReply,
    FileDownload,
    XiaomiCloudClient,
)

from .fake_miio import FakeLanVacuum
from .xiaomi_map import DEVICE_ID, USER_ID, encrypt_xiaomi_map, fixture_map

OBJECT_URL = "https://example.invalid/objects/"
TOKEN = "0123456789abcdef0123456789abcdef"


def obj_name(name: str, uid: str = str(USER_ID)) -> str:
    return json.dumps({"index": 1770000000, "obj_name": f"{uid}/{DEVICE_ID}/{name}"})


def encode_trajectory(points: list[tuple[int, int]], marker: int = 2) -> bytes:
    """A trajectory object as PR #781 reads it: zlib of a header and `<u8 marker, i32 x, i32 y>` records."""
    header = struct.pack("<HH", 1, len(points))
    return zlib.compress(header + b"".join(struct.pack("<Bii", marker, x, y) for x, y in points))


class Cloud:
    """The Xiaomi cloud: the vacuum's objects, and `/v2/home/rpc` forwarded to the vacuum (`cloud_rpc`).

    The objects live under `<owner_uid>/<did>/<name>`. Like the real cloud (upstream #762), it signs a
    URL for a path under any uid, and the download of a path where no object is answers 404 (None).
    """

    def __init__(self, objects: dict[str, bytes], vacuum: FakeLanVacuum | None = None,
                 owner_uid: str = str(USER_ID)) -> None:
        self.objects = objects
        self.vacuum = vacuum
        self.owner_uid = owner_uid
        # The real cloud signs a URL for any name too (#80): only the download answers 404.
        self.signs_missing_objects = False
        # Shaped like the real connector: what it does not stub, a vendor class cannot read either.
        self.connector = MagicMock(spec=XiaomiCloudClient)
        self.connector.get_api_url = MagicMock(return_value="https://de.api.io.mi.com/app")
        self.connector.call_api = AsyncMock(side_effect=self._file_url)
        self.connector.download_file = AsyncMock(side_effect=self._download)
        self.connector.call_device_rpc = AsyncMock(side_effect=self._rpc)

    async def _file_url(self, _url: str, params: dict[str, str]) -> ApiReply:
        path = json.loads(params["data"])["obj_name"]
        if path.split("/")[-1] not in self.objects and not self.signs_missing_objects:
            return ApiReply({"code": 0, "result": {}})
        return ApiReply({"code": 0, "result": {"url": OBJECT_URL + path}})

    async def _download(self, url: str | None) -> FileDownload:
        """Like `download_file`: a failed download says why (here, always "404 Object Not Found")."""
        if url is None:
            return FileDownload(None)
        uid, did, name = url.removeprefix(OBJECT_URL).split("/")
        if (uid, did) != (self.owner_uid, DEVICE_ID) or name not in self.objects:
            return FileDownload(None, http_status=404)
        return FileDownload(self.objects[name])

    async def _rpc(self, did: str, method: str, parameters: list[dict[str, Any]]) -> dict[str, Any]:
        assert did == DEVICE_ID
        if self.vacuum is None:
            return {"code": -2, "message": "device offline"}
        return self.vacuum.cloud_rpc({"method": method, "params": parameters})

    def requested(self) -> list[str]:
        """The object paths whose download was tried."""
        return [c.args[0].removeprefix(OBJECT_URL) for c in self.connector.download_file.await_args_list if c.args[0]]

    def downloaded(self) -> list[str]:
        return [path.split("/")[-1] for path in self.requested()]


CLEANING = {
    # S20+: map service 7, status 2/1 where 4 is "Sweeping" (upstream PR #781).
    "xiaomi.vacuum.b108gl": {(2, 1): 4, (7, 1): obj_name("3"), (7, 2): obj_name("traj-17"),
                             (7, 4): json.dumps({"position": [120, -80, 1571]})},
    # S40 / X20+ family: map service 10, 2/1 is the firmware version, the status is 2/2.
    "xiaomi.vacuum.ov81gl": {(2, 1): "4.3.3_0016", (2, 2): 4, (10, 1): obj_name("3"),
                             (10, 2): obj_name("traj-17"), (10, 4): json.dumps({"position": [120, -80, 1571]})},
    # Map service 9, status 2/2 is only Idle / Busy / Delay.
    "xiaomi.vacuum.ov32gl": {(2, 1): "1.2.0_0001", (2, 2): 2, (9, 1): obj_name("3"),
                             (9, 2): obj_name("traj-17"), (9, 4): json.dumps({"position": [120, -80, 1571]})},
}
PATH = [(-100, -50), (0, 0), (120, -80)]


def cleaning_cloud(model: str, map_file: str = "map_without_live_data.json", **objects: bytes) -> Cloud:
    return Cloud({
        "3": encrypt_xiaomi_map(fixture_map(map_file), model, DEVICE_ID),
        "traj-17": encode_trajectory(PATH),
        **objects,
    })
