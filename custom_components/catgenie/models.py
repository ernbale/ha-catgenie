"""Typed views over the cloud JSON.

``CatGenie`` wraps one 'thing' from device/device/v2. ``Activity`` wraps the
answer of device/history/account/pet/statistics (cat visits and cycles).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, tzinfo
from typing import Any

from .const import (
    ACTIVE_STATES,
    LOW_WASHES_LEFT,
    MODE_AUTOMATIC,
    MODE_MANUAL,
    MODE_SCHEDULED,
    PROGRESS_NONE,
    STATE_NAMES,
    CleaningState,
)


def parse_timestamp(value: Any) -> datetime | None:
    """Epoch seconds/milliseconds or ISO-8601. Naive values are UTC."""
    if value in (None, "", 0):
        return None
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e11:  # milliseconds
            ts /= 1000
        return datetime.fromtimestamp(ts, UTC)
    if isinstance(value, str):
        if value.isdigit():
            return parse_timestamp(int(value))
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def utc_hms_to_local(value: str, tz: tzinfo) -> str:
    """'HH:mm:ss' UTC (as the cloud stores it) -> 'HH:MM' local."""
    h, m, *rest = (int(p) for p in value.split(":"))
    moment = datetime.combine(datetime.now(UTC).date(), time(h, m, rest[0] if rest else 0), UTC)
    return moment.astimezone(tz).strftime("%H:%M")


def local_hm_to_utc(value: str | time, tz: tzinfo) -> str:
    """'HH:MM[:SS]' local -> 'HH:mm:ss' UTC, like the app's localTimeToUtcTime."""
    if isinstance(value, time):
        moment = value
    else:
        parts = [int(p) for p in str(value).split(":")]
        moment = time(parts[0], parts[1] if len(parts) > 1 else 0, parts[2] if len(parts) > 2 else 0)
    local = datetime.combine(datetime.now(tz).date(), moment).replace(tzinfo=tz)
    return local.astimezone(UTC).strftime("%H:%M:%S")


def format_mac(value: str | None) -> str | None:
    """'FC0FE79F4926' -> 'fc:0f:e7:9f:49:26'."""
    if not value:
        return None
    digits = "".join(c for c in value if c.isalnum()).lower()
    if len(digits) != 12:
        return value.lower()
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2))


@dataclass
class CatGenie:
    """One CatGenie unit."""

    raw: dict[str, Any]

    # identity --------------------------------------------------------------
    @property
    def manufacturer_id(self) -> str:
        return str(self.raw.get("manufacturerId"))

    @property
    def name(self) -> str:
        return (self.raw.get("name") or "").strip() or "CatGenie"

    @property
    def mac(self) -> str | None:
        return format_mac(self.raw.get("macAddress"))

    @property
    def firmware(self) -> str | None:
        return self.raw.get("fwVersion")

    @property
    def hw_revision(self) -> str | None:
        return self.raw.get("hwRevision")

    # status ----------------------------------------------------------------
    @property
    def operation(self) -> dict[str, Any]:
        op = self.raw.get("operationStatus")
        return op if isinstance(op, dict) else {}

    @property
    def state_code(self) -> int | None:
        try:
            return int(self.operation["state"])
        except (KeyError, TypeError, ValueError):
            return None

    @property
    def state(self) -> str | None:
        code = self.state_code
        if code is None:
            return None
        try:
            return STATE_NAMES[CleaningState(code)]
        except ValueError:
            return None

    @property
    def is_cleaning(self) -> bool:
        """True during any cycle, paused cycles included."""
        return self.state_code in ACTIVE_STATES

    @property
    def is_paused(self) -> bool:
        return self.state_code == CleaningState.SUSPENDED

    @property
    def progress(self) -> int | None:
        """Cycle progress 0-100; None when no cycle is running (cloud sends 255)."""
        try:
            val = int(self.operation.get("progress"))
        except (TypeError, ValueError):
            return None
        if val == PROGRESS_NONE or not 0 <= val <= 100:
            return None
        return val

    @property
    def cat_detected(self) -> bool:
        """The cat sensor reading. Only set while the cat is in the box."""
        return bool(self.operation.get("sens"))

    @property
    def operation_error(self) -> Any:
        return self.operation.get("error") or None

    @property
    def connected(self) -> bool:
        return str(self.raw.get("reportedStatus") or "").lower() == "connected"

    @property
    def connection_mode(self) -> str | None:
        return self.raw.get("connectionMode") or None

    @property
    def washes_left(self) -> int | None:
        return self.raw.get("remainingSaniSolution")

    @property
    def cartridge_capacity(self) -> int | None:
        return self.raw.get("totalSaniSolution")

    @property
    def sani_low(self) -> bool | None:
        left = self.washes_left
        return None if left is None else left <= LOW_WASHES_LEFT

    @property
    def last_clean(self) -> datetime | None:
        return parse_timestamp(self.raw.get("lastClean"))

    @property
    def total_cycles(self) -> int | None:
        activation = self._cfg.get("activation")
        if isinstance(activation, dict) and activation.get("count") is not None:
            return activation["count"]
        return None

    @property
    def active_errors(self) -> list[Any]:
        errs = self.raw.get("activeErrors")
        return errs if isinstance(errs, list) else ([errs] if errs else [])

    @property
    def main_error(self) -> Any:
        return self.raw.get("mainErrorType") or None

    @property
    def has_problem(self) -> bool:
        return bool(self.active_errors) or self.main_error is not None

    @property
    def low_heater(self) -> bool:
        return bool(self.raw.get("lowHeater"))

    @property
    def fan_shutter(self) -> bool:
        return bool(self.raw.get("fanShutter"))

    # configuration -----------------------------------------------------------
    @property
    def _cfg(self) -> dict[str, Any]:
        cfg = self.raw.get("configuration")
        return cfg if isinstance(cfg, dict) else {}

    @property
    def configuration(self) -> dict[str, Any]:
        """A deep copy, safe to change and send back whole."""
        return copy.deepcopy(self._cfg)

    def config_get(self, path: str) -> Any:
        """Dotted lookup, e.g. 'binaryElements.EXTRA_WASH'."""
        node: Any = self._cfg
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node

    def config_with(self, path: str, value: Any) -> dict[str, Any]:
        """The whole configuration with one (dotted) key changed."""
        cfg = self.configuration
        node = cfg
        *parents, leaf = path.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[leaf] = value
        return cfg

    @property
    def mode(self) -> str | None:
        cfg = self._cfg
        if not cfg:
            return None
        if cfg.get("manual"):
            return MODE_MANUAL
        return MODE_SCHEDULED if cfg.get("mode") == 1 else MODE_AUTOMATIC

    def config_for_mode(self, mode: str) -> dict[str, Any]:
        cfg = self.configuration
        if mode == MODE_MANUAL:
            cfg["manual"] = 1
        elif mode == MODE_SCHEDULED:
            cfg.update(manual=0, mode=1)
        else:
            cfg.update(manual=0, mode=0)
        return cfg

    @property
    def schedule_utc(self) -> list[str]:
        sched = self._cfg.get("schedule")
        return [s for s in sched if isinstance(s, str)] if isinstance(sched, list) else []


def _event_time(item: Any, key: str) -> datetime | None:
    if not isinstance(item, dict):
        return None
    fields = item.get("fields")
    value = fields.get(key) if isinstance(fields, dict) else None
    if value is None:
        value = item.get(key)
    return parse_timestamp(value)


def _digits(value: Any) -> str:
    return "".join(c for c in str(value) if c.isalnum()).lower()


def _belongs(item: Any, manufacturer_id: str, mac: str | None) -> bool:
    """Whether a history record is about this unit.

    Records carry fields.deviceId (the unit's MAC address without colons);
    a manufacturerId is honoured too. Records with neither are kept.
    """
    if not isinstance(item, dict):
        return False
    fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
    for source in (item, fields):
        if source.get("manufacturerId"):
            return str(source["manufacturerId"]) == manufacturer_id
    if fields.get("deviceId") and mac:
        return _digits(fields["deviceId"]) == _digits(mac)
    return True


@dataclass
class Visit:
    """One time a cat used the box."""

    time: datetime
    duration: int | None = None
    cat: str | None = None


@dataclass
class Activity:
    """Cat visits and cleaning cycles, as the app's Activity screen shows them.

    A record looks like {"timestamp": ms, "type": "visit", "fields":
    {"rtcStart": "2026-11-29T12:16:42" (UTC), "durationSeconds": 35,
    "deviceId": "<MAC>"}}; cycles are type "endofcycle" with fields.rtcEnd.
    """

    raw: dict[str, Any] = field(default_factory=dict)
    fetched: datetime | None = None

    def _records(self, list_key: str, manufacturer_id: str, mac: str | None) -> list[Any]:
        items = self.raw.get(list_key)
        if not isinstance(items, list):
            return []
        return [i for i in items if _belongs(i, manufacturer_id, mac)]

    def pets(self) -> dict[str, str]:
        """pet id -> name, from petResponses."""
        out: dict[str, str] = {}
        for pet in self.raw.get("petResponses") or []:
            if isinstance(pet, dict) and pet.get("id") is not None:
                out[str(pet["id"])] = str(pet.get("name") or pet["id"])
        return out

    def visits(self, manufacturer_id: str, mac: str | None = None) -> list[Visit]:
        """Visits to this unit, oldest first."""
        names = self.pets()
        out = []
        for item in self._records("visitResponses", manufacturer_id, mac):
            if (moment := _event_time(item, "rtcStart")) is None:
                continue
            fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
            duration = fields.get("durationSeconds")
            pet = item.get("petId") or fields.get("petId")
            out.append(
                Visit(
                    time=moment,
                    duration=int(duration) if isinstance(duration, (int, float)) else None,
                    cat=names.get(str(pet)) if pet is not None else None,
                )
            )
        return sorted(out, key=lambda v: v.time)

    def cycle_records(
        self, manufacturer_id: str, mac: str | None = None
    ) -> list[tuple[datetime, bool]]:
        """(end time, aborted) of each cleaning cycle on this unit, oldest first."""
        out = []
        for item in self._records("flushResponses", manufacturer_id, mac):
            if (moment := _event_time(item, "rtcEnd")) is None:
                continue
            fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
            out.append((moment, bool(fields.get("aborted"))))
        return sorted(out, key=lambda pair: pair[0])

    def cycles(self, manufacturer_id: str, mac: str | None = None) -> list[datetime]:
        """End times of cleaning cycles on this unit, oldest first."""
        out = [
            moment
            for item in self._records("flushResponses", manufacturer_id, mac)
            if (moment := _event_time(item, "rtcEnd")) is not None
        ]
        return sorted(out)
