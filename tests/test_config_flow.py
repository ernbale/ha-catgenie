"""Config flow: SMS login and re-authentication."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.catgenie.api import CatGenieAuthError


@pytest.fixture
def flow_client():
    with (
        patch("custom_components.catgenie.config_flow.CatGenieClient", autospec=True) as cls,
        patch("custom_components.catgenie.async_setup_entry", AsyncMock(return_value=True)),
    ):
        client = cls.return_value
        client.refresh_token = "refresh-new"
        client.user_id = "user-1"
        client.base_url = "https://iot.petnovations.com"
        client.signing_secret = "s" * 84
        yield client


async def test_login(hass: HomeAssistant, flow_client) -> None:
    result = await hass.config_entries.flow.async_init("catgenie", context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"country_code": "39", "phone": "3330000000"}
    )
    flow_client.request_login_code.assert_awaited_once_with("+393330000000")
    assert result["step_id"] == "code"

    flow_client.login_with_code.side_effect = CatGenieAuthError("bad")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "1"})
    assert result["errors"] == {"base": "invalid_auth"}

    flow_client.login_with_code.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "123456"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["token"] == "refresh-new"
    assert result["result"].unique_id == "user-1"


async def test_reauth_updates_token(hass: HomeAssistant, flow_client, config_entry) -> None:
    config_entry.add_to_hass(hass)
    flow_client.user_id = config_entry.unique_id
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"country_code": "39", "phone": "3330000000"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"code": "123456"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data["token"] == "refresh-new"
