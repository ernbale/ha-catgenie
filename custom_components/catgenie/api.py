"""Async client for the PetNovations (CatGenie) cloud API.

Endpoints and payloads come from the official Android app (com.petnovations
1.8.250 and 1.8.253). The request signing is in ``crypto``. Requests go out
through curl_cffi with an Android TLS fingerprint: PetNovations' edge is known
to drop some requests made with the Python TLS stack (kclif9/catgenie-api).

This module has no Home Assistant dependency.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from curl_cffi.requests import AsyncSession
from curl_cffi.requests.exceptions import RequestException

from . import crypto
from .const import DEFAULT_BASE_URL, DEVICE_TYPE_GENIE, LOGGER

TIMEOUT = 20
TLS_IMPERSONATE = "chrome131_android"
BASE_HEADERS = {
    "User-Agent": "okhttp/4.9.2",
    "Accept": "application/json, text/plain, */*",
    "Accept-Encoding": "gzip",
    "Accept-Language": "en-US",
    "Connection": "Keep-Alive",
}

# (uri, method, requires auth): names follow the app's resource table
R_GET_BASE_URL = ("config/v1/url", "GET", False)
R_GENERATE_LOGIN_CODE = ("ums/v1/users/generateLoginCode/v2", "POST", False)
R_LOGIN_BY_PHONE = ("ums/v1/users/loginByPhoneNumber/v2", "POST", False)
R_REFRESH_TOKEN = ("mobile-user/refreshToken/v2", "POST", False)  # under /facade/v1
R_GET_MY_DEVICES = ("device/device/v2", "GET", True)
R_DEVICE_OPERATION = ("device/management", "POST", True)
R_DEVICE_CONFIG = ("device/management", "PUT", True)
R_PET_STATISTICS = ("device/history/account/pet/statistics", "GET", True)
R_GET_NOTIFICATIONS = ("notification/v1/push/user", "GET", True)


class CatGenieError(Exception):
    """Base error."""


class CatGenieConnectionError(CatGenieError):
    """The cloud could not be reached."""


class CatGenieAuthError(CatGenieError):
    """Login failed or the refresh token is no longer valid."""


class CatGenieApiError(CatGenieError):
    """The API answered with an error."""

    def __init__(self, status: int, body: Any) -> None:
        self.status = status
        self.body = body
        code = body.get("code") if isinstance(body, dict) else None
        msg = body.get("message") if isinstance(body, dict) else body
        super().__init__(f"HTTP {status}: {code or ''} {msg or ''}".strip())


def _find_key(obj: Any, *names: str) -> Any:
    """Depth-first search for the first non-empty matching key."""
    if isinstance(obj, dict):
        for name in names:
            if obj.get(name):
                return obj[name]
        for val in obj.values():
            if (found := _find_key(val, *names)) is not None:
                return found
    elif isinstance(obj, list):
        for val in obj:
            if (found := _find_key(val, *names)) is not None:
                return found
    return None


def _query_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class CatGenieClient:
    """Re-implementation of the app's ApiService."""

    def __init__(
        self,
        *,
        refresh_token: str | None = None,
        signing_secret: str | None = None,
        base_url: str | None = None,
        on_credentials_changed: Callable[[], None] | None = None,
    ) -> None:
        self.refresh_token = refresh_token
        self.signing_secret = signing_secret
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.access_token: str | None = None
        self.user_id: str | None = None
        self.on_credentials_changed = on_credentials_changed
        self._session: AsyncSession | None = None
        self._refresh_lock = asyncio.Lock()

    async def async_close(self) -> None:
        """Close the HTTP session."""
        if self._session is not None:
            await self._session.close()
            self._session = None

    # ------------------------------------------------------------------ core
    async def _raw_request(
        self,
        resource: tuple[str, str, bool],
        *,
        additional_path: str | None = None,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        base: str | None = None,
    ) -> tuple[int, Any]:
        uri, method, require_auth = resource
        path = uri if additional_path is None else f"{uri}/{additional_path}"
        url = f"{(base or self.base_url).rstrip('/')}/{path.lstrip('/')}"

        headers = dict(BASE_HEADERS)
        if require_auth:
            if not self.access_token:
                raise CatGenieAuthError("missing access token")
            headers["Authorization"] = f"Bearer {self.access_token}"
        headers.update(
            crypto.build_headers(
                uri=uri,
                method=method,
                data=data,
                params=params,
                secret=self.signing_secret,
                now_ms=int(time.time() * 1000),
            )
        )
        query = {k: _query_value(v) for k, v in (params or {}).items() if v is not None}
        body = None
        if data is not None and method != "GET":
            headers["Content-Type"] = "application/json"
            body = json.dumps(data, separators=(",", ":")).encode()

        if self._session is None:
            self._session = AsyncSession(impersonate=TLS_IMPERSONATE)
        LOGGER.debug("%s %s params=%s", method, url, query)
        try:
            resp = await self._session.request(
                method,
                url,
                headers=headers,
                params=query or None,
                data=body,
                timeout=TIMEOUT,
                impersonate=TLS_IMPERSONATE,
                default_headers=False,
            )
        except RequestException as err:
            raise CatGenieConnectionError(str(err)) from err

        self._capture_secret(resp.headers.get(crypto.SECRET_HEADER))
        try:
            result: Any = resp.json() if resp.content else {}
        except ValueError:
            result = resp.text
        LOGGER.debug("-> %s", resp.status_code)
        return resp.status_code, result

    def _capture_secret(self, header_value: str | None) -> None:
        secret = crypto.secret_from_header(header_value)
        if secret and secret != self.signing_secret:
            LOGGER.debug("Received a new request signing secret")
            self.signing_secret = secret
            self._notify()

    def _notify(self) -> None:
        if self.on_credentials_changed:
            self.on_credentials_changed()

    @staticmethod
    def _is_token_error(status: int, body: Any) -> bool:
        if status != 401:
            return False
        if not isinstance(body, dict):
            return True
        return body.get("code") == "TOKEN_NOT_VALID" or body.get("message") == "Unauthorized"

    async def request(self, resource: tuple[str, str, bool], **kwargs: Any) -> Any:
        """Send a request, refreshing the access token once if needed."""
        if resource[2] and not self.access_token:
            await self.refresh_access_token()
        status, body = await self._raw_request(resource, **kwargs)
        if resource[2] and self._is_token_error(status, body):
            await self.refresh_access_token()
            status, body = await self._raw_request(resource, **kwargs)
        if status >= 400:
            if status in (401, 403):
                raise CatGenieAuthError(str(CatGenieApiError(status, body)))
            raise CatGenieApiError(status, body)
        return body

    # ------------------------------------------------------------------ auth
    async def discover_base_url(self) -> str:
        """GET config/v1/url -> {"url": ..., "env": ...}; keeps the default on failure."""
        try:
            status, body = await self._raw_request(R_GET_BASE_URL, base=DEFAULT_BASE_URL)
        except CatGenieConnectionError as err:
            LOGGER.debug("Base URL discovery failed: %s", err)
            return self.base_url
        if status < 400 and isinstance(body, dict) and body.get("url"):
            self.base_url = str(body["url"]).rstrip("/")
        return self.base_url

    async def request_login_code(self, phone_e164: str) -> None:
        """Ask the cloud to send an SMS login code."""
        await self.request(
            R_GENERATE_LOGIN_CODE, data={"str1": crypto.encrypt_phone(phone_e164)}
        )

    async def login_with_code(self, phone_e164: str, code: str) -> None:
        """Exchange the SMS code for a refresh token and an access token."""
        status, body = await self._raw_request(
            R_LOGIN_BY_PHONE,
            data={"str1": crypto.encrypt_phone(phone_e164), "code": str(code).strip()},
        )
        refresh = _find_key(body, "refreshToken") if status < 400 else None
        if not refresh:
            raise CatGenieAuthError(f"login failed (HTTP {status})")
        self.refresh_token = refresh
        self.user_id = _find_key(body, "userId")
        access = _find_key(body, "accessToken", "token")
        if access and access != refresh:
            self.access_token = access
        self._notify()
        await self.refresh_access_token()

    async def refresh_access_token(self) -> None:
        """Get a new access token from the refresh token."""
        if not self.refresh_token:
            raise CatGenieAuthError("no refresh token")
        async with self._refresh_lock:
            status, body = await self._raw_request(
                R_REFRESH_TOKEN,
                data={"refreshToken": self.refresh_token},
                base=f"{self.base_url}/facade/v1",
            )
            if status in (400, 401, 403):
                raise CatGenieAuthError(f"token refresh rejected (HTTP {status})")
            if status >= 400:
                raise CatGenieApiError(status, body)
            token = _find_key(body, "token", "accessToken")
            if not token:
                raise CatGenieAuthError("refresh response had no token")
            self.access_token = token
            new_refresh = _find_key(body, "refreshToken")
            if new_refresh and new_refresh != self.refresh_token:
                self.refresh_token = new_refresh
                self._notify()

    # --------------------------------------------------------------- devices
    async def get_devices(self) -> list[dict[str, Any]]:
        """Every CatGenie on the account, as raw 'thing' dicts."""
        body = await self.request(
            R_GET_MY_DEVICES, params={"useFleetIndexAndGetRealConnectivity": True}
        )
        things = body.get("thingList") if isinstance(body, dict) else None
        if things is None:
            things = _find_key(body, "thingList") or []
        return [
            t
            for t in things
            if isinstance(t, dict) and t.get("type", DEVICE_TYPE_GENIE) == DEVICE_TYPE_GENIE
        ]

    async def set_operation(self, manufacturer_id: str, state: int) -> Any:
        """POST device/management/{id}/operation {"state": n}."""
        return await self.request(
            R_DEVICE_OPERATION,
            additional_path=f"{quote(str(manufacturer_id), safe='')}/operation",
            data={"state": int(state)},
        )

    async def set_configuration(
        self, manufacturer_id: str, configuration: dict[str, Any]
    ) -> Any:
        """PUT device/management/{id}/configuration with the whole configuration."""
        return await self.request(
            R_DEVICE_CONFIG,
            additional_path=f"{quote(str(manufacturer_id), safe='')}/configuration",
            data=configuration,
        )

    async def get_pet_statistics(self, start: datetime) -> dict[str, Any]:
        """Visit and cycle history since ``start`` (an aware datetime).

        The app sends startTime as an ISO string in UTC and reads
        visitResponses (time: fields.rtcStart), flushResponses
        (fields.rtcEnd) and petResponses.
        """
        iso = start.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        body = await self.request(R_PET_STATISTICS, params={"startTime": iso})
        return body if isinstance(body, dict) else {}

    async def get_notifications(self) -> Any:
        """Push notification history."""
        return await self.request(R_GET_NOTIFICATIONS)
