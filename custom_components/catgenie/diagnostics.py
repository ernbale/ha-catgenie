"""Diagnostics: the raw cloud JSON with personal data removed."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant

from .const import CONF_PHONE, CONF_SIGNING_SECRET
from .coordinator import CatGenieConfigEntry

TO_REDACT = {
    CONF_TOKEN,
    CONF_PHONE,
    CONF_SIGNING_SECRET,
    "macAddress",
    "bleConnectionId",
    "serialNumber",
    "phone",
    "phoneNumber",
    "email",
    "certificate",
    "certificatePem",
    "privateKey",
    "token",
    "refreshToken",
    "imageUrl",
    "name",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CatGenieConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data
    activity = data.activity if data else None
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "base_url": coordinator.client.base_url,
        "has_signing_secret": bool(coordinator.client.signing_secret),
        "devices": [
            async_redact_data(g.raw, TO_REDACT) for g in (data.devices if data else {}).values()
        ],
        "activity": async_redact_data(activity.raw, TO_REDACT) if activity else None,
    }
