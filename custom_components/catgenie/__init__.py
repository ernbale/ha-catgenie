"""The CatGenie integration (cloud)."""

from __future__ import annotations

from datetime import time

import voluptuous as vol
from homeassistant.const import CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .api import CatGenieAuthError, CatGenieClient, CatGenieError
from .const import CONF_BASE_URL, CONF_SIGNING_SECRET, DOMAIN, MAX_SCHEDULE_ENTRIES
from .coordinator import CatGenieConfigEntry, CatGenieCoordinator, persist_credentials
from .models import local_hm_to_utc

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ATTR_DEVICE_ID = "device_id"
SERVICE_SET_SCHEDULE = "set_schedule"
SERVICE_SET_DND = "set_do_not_disturb"
SERVICE_SET_CONFIGURATION = "set_configuration"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions."""
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CatGenieConfigEntry) -> bool:
    """Set up CatGenie from a config entry."""
    client = CatGenieClient(
        refresh_token=entry.data.get(CONF_TOKEN),
        signing_secret=entry.data.get(CONF_SIGNING_SECRET),
        base_url=entry.data.get(CONF_BASE_URL),
    )
    client.on_credentials_changed = lambda: hass.loop.call_soon_threadsafe(
        persist_credentials, hass, entry, client
    )

    try:
        await client.refresh_access_token()
    except CatGenieAuthError as err:
        await client.async_close()
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="authentication_failed"
        ) from err
    except CatGenieError as err:
        await client.async_close()
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="communication_error",
            translation_placeholders={"error": str(err)},
        ) from err

    coordinator = CatGenieCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.async_close()
        raise
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CatGenieConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.client.async_close()
    return unload_ok


async def _async_options_updated(hass: HomeAssistant, entry: CatGenieConfigEntry) -> None:
    """Reload on option changes, not when tokens are saved into entry.data."""
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None or dict(entry.options) != coordinator.options_snapshot:
        await hass.config_entries.async_reload(entry.entry_id)


# ------------------------------------------------------------------ actions


def _resolve(hass: HomeAssistant, device_id: str) -> tuple[CatGenieCoordinator, str]:
    device = dr.async_get(hass).async_get(device_id)
    if device is not None:
        for domain, ident in device.identifiers:
            if domain != DOMAIN:
                continue
            for entry_id in device.config_entries:
                entry = hass.config_entries.async_get_entry(entry_id)
                coordinator = getattr(entry, "runtime_data", None) if entry else None
                if (
                    entry
                    and entry.domain == DOMAIN
                    and coordinator
                    and coordinator.data
                    and ident in coordinator.data.devices
                ):
                    return coordinator, ident
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="unknown_device"
    )


def _register_services(hass: HomeAssistant) -> None:
    async def set_schedule(call: ServiceCall) -> None:
        coordinator, mid = _resolve(hass, call.data[ATTR_DEVICE_ID])
        tz = dt_util.get_default_time_zone()
        times: list[time] = call.data["times"]
        cfg = coordinator.data.devices[mid].configuration
        cfg["schedule"] = sorted(local_hm_to_utc(t, tz) for t in times)
        if call.data["activate"]:
            cfg.update(mode=1, manual=0)
        await coordinator.async_set_configuration(mid, cfg)

    async def set_dnd(call: ServiceCall) -> None:
        coordinator, mid = _resolve(hass, call.data[ATTR_DEVICE_ID])
        tz = dt_util.get_default_time_zone()
        cfg = coordinator.data.devices[mid].configuration
        cfg["dndFrom"] = local_hm_to_utc(call.data["start"], tz)
        cfg["dndTo"] = local_hm_to_utc(call.data["end"], tz)
        await coordinator.async_set_configuration(mid, cfg)

    async def set_configuration(call: ServiceCall) -> None:
        coordinator, mid = _resolve(hass, call.data[ATTR_DEVICE_ID])
        cfg = coordinator.data.devices[mid].configuration
        cfg.update(call.data["configuration"])
        await coordinator.async_set_configuration(mid, cfg)

    device_schema = {vol.Required(ATTR_DEVICE_ID): cv.string}
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_SCHEDULE,
        set_schedule,
        vol.Schema(
            {
                **device_schema,
                vol.Required("times"): vol.All(
                    cv.ensure_list, [cv.time], vol.Length(max=MAX_SCHEDULE_ENTRIES)
                ),
                vol.Optional("activate", default=True): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_DND,
        set_dnd,
        vol.Schema(
            {**device_schema, vol.Required("start"): cv.time, vol.Required("end"): cv.time}
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_CONFIGURATION,
        set_configuration,
        vol.Schema({**device_schema, vol.Required("configuration"): dict}),
    )
