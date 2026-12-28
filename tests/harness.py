"""The Home Assistant test harness, which Better's tests import from here.

Better runs its suite on two harnesses, for the oldest and the latest Home Assistant; Robot Vacuum Map runs
on Home Assistant's own, `pytest-homeassistant`, alone.
"""

from __future__ import annotations

from pytest_homeassistant.common import (
    MockConfigEntry,
    MockModule,
    async_capture_events,
    async_fire_time_changed,
    mock_integration,
    mock_platform,
    mock_restore_cache,
    mock_restore_cache_with_extra_data,
)
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

__all__ = [
    "ClientSessionGenerator",
    "MockConfigEntry",
    "MockModule",
    "async_capture_events",
    "async_fire_time_changed",
    "get_diagnostics_for_config_entry",
    "mock_integration",
    "mock_platform",
    "mock_restore_cache",
    "mock_restore_cache_with_extra_data",
]
