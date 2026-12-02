"""Polling coordinator for the CatGenie integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CatGenieAuthError, CatGenieClient, CatGenieError
from .const import (
    CONF_BASE_URL,
    CONF_SCAN_INTERVAL,
    CONF_SIGNING_SECRET,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FAST_SCAN_INTERVAL,
    LOGGER,
    STATISTICS_DAYS,
    STATISTICS_INTERVAL,
)
from .models import Activity, CatGenie

type CatGenieConfigEntry = ConfigEntry[CatGenieCoordinator]


@dataclass
class CatGenieData:
    """What the entities read."""

    devices: dict[str, CatGenie] = field(default_factory=dict)
    activity: Activity | None = None


class CatGenieCoordinator(DataUpdateCoordinator[CatGenieData]):
    """Fetch every CatGenie on the account, plus the visit history."""

    config_entry: CatGenieConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: CatGenieConfigEntry, client: CatGenieClient
    ) -> None:
        self._normal_interval = timedelta(
            seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=self._normal_interval,
        )
        self.client = client
        self.options_snapshot: dict[str, Any] = dict(entry.options)
        self._activity: Activity | None = None
        self._activity_due = True
        self._was_cleaning: set[str] = set()

    async def _async_update_data(self) -> CatGenieData:
        try:
            things = await self.client.get_devices()
        except CatGenieAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="authentication_failed"
            ) from err
        except CatGenieError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="communication_error",
                translation_placeholders={"error": str(err)},
            ) from err

        devices = {g.manufacturer_id: g for g in (CatGenie(t) for t in things)}

        cleaning = {mid for mid, g in devices.items() if g.is_cleaning}
        # A cycle that just started or ended means a fresh visit/cycle record.
        if cleaning != self._was_cleaning:
            self._activity_due = True
        self._was_cleaning = cleaning

        now = dt_util.utcnow()
        if (
            self._activity_due
            or self._activity is None
            or self._activity.fetched is None
            or (now - self._activity.fetched).total_seconds() >= STATISTICS_INTERVAL
        ):
            await self._async_fetch_activity()

        # Poll faster while a cycle runs so progress looks live.
        self.update_interval = (
            timedelta(seconds=min(FAST_SCAN_INTERVAL, self._normal_interval.total_seconds()))
            if cleaning
            else self._normal_interval
        )
        return CatGenieData(devices=devices, activity=self._activity)

    async def _async_fetch_activity(self) -> None:
        """Visit history is a bonus: a failure here never fails the update."""
        start = dt_util.start_of_local_day() - timedelta(days=STATISTICS_DAYS - 1)
        try:
            raw = await self.client.get_pet_statistics(start)
        except CatGenieError as err:
            LOGGER.debug("Could not read the visit history: %s", err)
            return
        self._activity = Activity(raw=raw, fetched=dt_util.utcnow())
        self._activity_due = False

    # ------------------------------------------------------------- commands
    async def async_operation(self, manufacturer_id: str, state: int) -> None:
        await self._call(self.client.set_operation(manufacturer_id, state))

    async def async_set_configuration(
        self, manufacturer_id: str, configuration: dict[str, Any]
    ) -> None:
        await self._call(self.client.set_configuration(manufacturer_id, configuration))

    async def _call(self, coro) -> None:
        try:
            await coro
        except CatGenieAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="authentication_failed"
            ) from err
        except CatGenieError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        # The cloud relays the command to the unit over MQTT: give it a moment.
        await asyncio.sleep(2)
        await self.async_request_refresh()


def persist_credentials(
    hass: HomeAssistant, entry: ConfigEntry, client: CatGenieClient
) -> None:
    """Save a rotated refresh token, the signing secret and the base URL."""
    data = {
        **entry.data,
        CONF_TOKEN: client.refresh_token,
        CONF_SIGNING_SECRET: client.signing_secret,
        CONF_BASE_URL: client.base_url,
    }
    if data != dict(entry.data):
        hass.config_entries.async_update_entry(entry, data=data)
