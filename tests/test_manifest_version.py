"""manifest.json on main carries the last released version.

Home Assistant shows the manifest version. release-please writes it with each release, together with
the changelog entry; a version from anywhere else reads wrong in bug reports.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "custom_components" / "robot_vacuum_map" / "manifest.json"


def test_manifest_version_is_the_last_release_in_the_changelog() -> None:
    released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(), re.MULTILINE)

    assert json.loads(MANIFEST.read_text())["version"] == released[0]
