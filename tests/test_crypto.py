"""Request signing and payload helpers (no network)."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.catgenie import crypto
from custom_components.catgenie.config_flow import to_e164
from custom_components.catgenie.models import Activity, parse_timestamp


def test_aes_key_matches_the_app() -> None:
    assert crypto.AES_KEY == b"P-3Rp6d81Kw9a3Z-CyvWH0WXRieyITk6"


def test_timestamp_round_trip() -> None:
    plain = crypto.aes_decrypt_b64(crypto.encrypt_timestamp(1_700_000_000_000))
    ts, rand = plain.split("-")
    assert int(ts) // 100 % 2 == 0
    assert len(rand) == 8 and "Z" in rand


def test_phone_round_trip() -> None:
    plain = crypto.aes_decrypt_b64(crypto.encrypt_phone("+393330000000"))
    assert plain.startswith("+393330000000-")


def test_headers_without_secret_have_no_hmac() -> None:
    headers = crypto.build_headers(
        uri="device/device/v2", method="GET", data=None, params=None, secret=None, now_ms=1
    )
    assert headers["X-Render-T"] == "device/device/v2/1"
    assert "Y-PM-SG-B" not in headers


def test_headers_with_secret_are_signed() -> None:
    secret = "a" * 84
    headers = crypto.build_headers(
        uri="device/management", method="POST", data={"state": 4},
        params=None, secret=secret, now_ms=5,
    )
    key = crypto.hmac_key(secret)
    assert headers["Y-PM-SG-B"] == crypto.check_it(key, "4device/management/5")


def test_special_string_order() -> None:
    assert crypto.special_string({"b": "X Y", "a": 1, "imageContent": "z", "c": None}) == "xy1"


def test_e164() -> None:
    assert to_e164("39", "333 000 0000") == "+393330000000"
    assert to_e164("+39", "393330000000") == "+393330000000"


def test_timestamps() -> None:
    assert parse_timestamp("2026-12-01T20:15:00") == datetime(2026, 12, 1, 20, 15, tzinfo=UTC)
    assert parse_timestamp(1_764_620_100_000) == datetime.fromtimestamp(1_764_620_100, UTC)
    assert parse_timestamp(None) is None


def test_activity_accepts_flat_and_nested_records() -> None:
    activity = Activity(
        raw={
            "visitResponses": [
                {"rtcStart": 1_764_620_100_000},
                {"fields": {"rtcStart": "2026-12-01T10:00:00Z"}},
                "garbage",
            ]
        }
    )
    assert len(activity.visits("X")) == 2
    assert activity.cycles("X") == []
