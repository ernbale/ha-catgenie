"""Config flow: phone number, then the SMS code, as in the app."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_CODE, CONF_COUNTRY_CODE, CONF_TOKEN
from homeassistant.core import callback

from .api import (
    CatGenieAuthError,
    CatGenieClient,
    CatGenieConnectionError,
    CatGenieError,
)
from .const import (
    CONF_BASE_URL,
    CONF_PHONE,
    CONF_SCAN_INTERVAL,
    CONF_SIGNING_SECRET,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    LOGGER,
)


def to_e164(country_code: str | int, phone: str) -> str:
    """'+' + country code + national number without leading zeros."""
    cc = re.sub(r"\D", "", str(country_code))
    num = re.sub(r"\D", "", str(phone)).lstrip("0")
    if num.startswith(cc) and len(num) > 10:  # the full number was typed
        num = num[len(cc) :]
    return f"+{cc}{num}"


class CatGenieConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for CatGenie."""

    VERSION = 1

    def __init__(self) -> None:
        self._client: CatGenieClient | None = None
        self._country = ""
        self._number = ""
        self._phone = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the phone number and send the SMS code."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._country = str(user_input[CONF_COUNTRY_CODE])
            self._number = user_input[CONF_PHONE]
            self._phone = to_e164(self._country, self._number)
            if self._client:
                await self._client.async_close()
            self._client = CatGenieClient()
            try:
                await self._client.discover_base_url()
                await self._client.request_login_code(self._phone)
            except CatGenieConnectionError:
                errors["base"] = "cannot_connect"
            except CatGenieError:
                LOGGER.exception("Requesting the login code failed")
                errors["base"] = "unknown"
            else:
                return await self.async_step_code()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_COUNTRY_CODE, default=self._country): str,
                    vol.Required(CONF_PHONE, default=self._number): str,
                }
            ),
            errors=errors,
        )

    async def async_step_code(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Exchange the SMS code for a login."""
        errors: dict[str, str] = {}
        if user_input is not None and self._client:
            try:
                await self._client.login_with_code(self._phone, user_input[CONF_CODE])
            except CatGenieConnectionError:
                errors["base"] = "cannot_connect"
            except CatGenieAuthError:
                errors["base"] = "invalid_auth"
            except CatGenieError:
                LOGGER.exception("Login failed")
                errors["base"] = "unknown"
            else:
                client = self._client
                data = {
                    CONF_TOKEN: client.refresh_token,
                    CONF_PHONE: self._phone,
                    CONF_COUNTRY_CODE: self._country,
                    CONF_BASE_URL: client.base_url,
                    CONF_SIGNING_SECRET: client.signing_secret,
                }
                await client.async_close()
                await self.async_set_unique_id(client.user_id or self._phone)
                if self.source == "reauth":
                    if client.user_id:
                        self._abort_if_unique_id_mismatch(reason="wrong_account")
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data_updates=data
                    )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"CatGenie ({self._phone})", data=data)

        return self.async_show_form(
            step_id="code",
            data_schema=vol.Schema({vol.Required(CONF_CODE): str}),
            errors=errors,
            description_placeholders={"phone": self._phone},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The cloud no longer accepts the saved login."""
        self._country = str(entry_data.get(CONF_COUNTRY_CODE, ""))
        phone = str(entry_data.get(CONF_PHONE, ""))
        self._number = phone.removeprefix(f"+{self._country}") if self._country else ""
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options: how often to poll the cloud."""
        return CatGenieOptionsFlow()


class CatGenieOptionsFlow(OptionsFlow):
    """Polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=10, max=600)
                    ),
                }
            ),
        )
