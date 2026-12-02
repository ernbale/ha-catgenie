"""Fixtures for the CatGenie tests."""

from __future__ import annotations

import copy
from collections.abc import Generator
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "catgenie"
MID = "CGR0000001"

THING: dict[str, Any] = {
    "manufacturerId": MID,
    "type": 0,
    "name": "Lettiera automatica ",
    "macAddress": "FC0FE7000001",
    "fwVersion": "8.7.205R",
    "hwRevision": "3",
    "reportedStatus": "connected",
    "connectionMode": "WIFI",
    "lastClean": "2026-12-01T20:15:00",
    "remainingSaniSolution": 72,
    "totalSaniSolution": 120,
    "activeErrors": [],
    "mainErrorType": None,
    "lowHeater": False,
    "fanShutter": False,
    "operationStatus": {"state": 0, "progress": 255},
    "configuration": {
        "mode": 0,
        "manual": 0,
        "schedule": ["06:00:00", "18:00:00"],
        "dndFrom": "21:00:00",
        "dndTo": "05:00:00",
        "catDelay": 600,
        "childLock": 0,
        "autoLock": 0,
        "volumeLevel": 7,
        "catSense": 16,
        "extraDry": True,
        "binaryElements": {"EXTRA_WASH": True, "EXTRA_SHAKE": True},
        "activation": {"count": 1234},
    },
}


def _visit(moment, device="FC0FE7000001", **extra) -> dict[str, Any]:
    """A visit record shaped like the real cloud answer (rtcStart is naive UTC)."""
    return {
        "timestamp": int(moment.timestamp() * 1000),
        "type": "visit",
        "fields": {
            "rtcStart": moment.replace(tzinfo=None, microsecond=0).isoformat(),
            "durationSeconds": 35,
            "deviceId": device,
        },
        **extra,
    }


def statistics() -> dict[str, Any]:
    """Two visits today on this unit, one older, one on another unit."""
    now = dt_util.utcnow()
    return {
        "visitResponses": [
            _visit(now - timedelta(minutes=50)),
            _visit(now - timedelta(minutes=5), petId=7),
            _visit(now - timedelta(days=3)),
            _visit(now, device="AABBCCDDEEFF"),
        ],
        "flushResponses": [
            {
                "type": "endofcycle",
                "fields": {
                    "rtcEnd": (now - timedelta(minutes=30)).replace(tzinfo=None).isoformat(),
                    "deviceId": "FC0FE7000001",
                    "aborted": 0,
                },
            },
        ],
        "petResponses": [{"id": 7, "name": "Micio"}],
    }


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/catgenie."""
    return


@pytest.fixture
def thing() -> dict[str, Any]:
    return copy.deepcopy(THING)


@pytest.fixture
def mock_client(thing) -> Generator[AsyncMock]:
    """Patch the cloud client used by the integration."""
    with (
        patch(
            "custom_components.catgenie.CatGenieClient", autospec=True
        ) as client_cls,
        patch("custom_components.catgenie.coordinator.asyncio.sleep", AsyncMock()),
    ):
        client = client_cls.return_value
        client.refresh_token = "refresh-1"
        client.signing_secret = None
        client.base_url = "https://iot.petnovations.com"
        client.get_devices.return_value = [thing]
        client.get_pet_statistics.return_value = statistics()
        yield client


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """An entry shaped like the ones kclif9/hasscatgenie creates."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="CatGenie (3330000000)",
        unique_id="00000000-0000-0000-0000-000000000001",
        data={"token": "refresh-1"},
    )
