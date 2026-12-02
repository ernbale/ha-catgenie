"""Sensors for the CatGenie integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import STATE_NAMES
from .coordinator import CatGenieConfigEntry
from .entity import (
    CatGenieEntity,
    CatGenieEntityDescription,
    add_entities_for_new_devices,
)
from .models import Activity, CatGenie, Visit, utc_hms_to_local

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class CatGenieSensorDescription(CatGenieEntityDescription, SensorEntityDescription):
    """A sensor fed by the device record."""

    value_fn: Callable[[CatGenie], Any]
    attributes_fn: Callable[[CatGenie], dict[str, Any] | None] = lambda _: None


@dataclass(frozen=True, kw_only=True)
class CatGenieActivitySensorDescription(CatGenieEntityDescription, SensorEntityDescription):
    """A sensor fed by the visit/cycle history."""

    needs_connection: bool = False
    value_fn: Callable[[Activity, CatGenie], Any]
    attributes_fn: Callable[[Activity, CatGenie], dict[str, Any] | None] = lambda *_: None


def _local_times(values: list[str]) -> list[str]:
    tz = dt_util.get_default_time_zone()
    out = []
    for value in values:
        try:
            out.append(utc_hms_to_local(value, tz))
        except (ValueError, TypeError):
            out.append(value)
    return out


def _dnd(g: CatGenie) -> str | None:
    start, end = g.config_get("dndFrom"), g.config_get("dndTo")
    if not start or not end:
        return None
    first, last = _local_times([start, end])
    return f"{first}-{last}"


def _today(moments: list[datetime]) -> int:
    start = dt_util.start_of_local_day()
    return sum(1 for m in moments if m >= start)


def _last(moments: list[datetime]) -> datetime | None:
    return moments[-1] if moments else None


def _visits(activity: Activity, genie: CatGenie) -> list[Visit]:
    return activity.visits(genie.manufacturer_id, genie.mac)


def _cycles(activity: Activity, genie: CatGenie) -> list[datetime]:
    return activity.cycles(genie.manufacturer_id, genie.mac)


def _cycle_attrs(activity: Activity, genie: CatGenie) -> dict[str, Any]:
    records = activity.cycle_records(genie.manufacturer_id, genie.mac)
    return {
        "recent_cycles": [
            {"time": dt_util.as_local(moment).isoformat(), "aborted": aborted}
            for moment, aborted in reversed(records[-10:])
        ]
    }


def _visit_attrs(activity: Activity, genie: CatGenie) -> dict[str, Any]:
    visits = _visits(activity, genie)
    attrs: dict[str, Any] = {}
    if visits and visits[-1].duration is not None:
        attrs["duration_seconds"] = visits[-1].duration
    attrs["recent_visits"] = [
        {
            "time": dt_util.as_local(v.time).isoformat(),
            **({"duration_seconds": v.duration} if v.duration is not None else {}),
            **({"cat": v.cat} if v.cat else {}),
        }
        for v in reversed(visits[-10:])
    ]
    return attrs


SENSORS: tuple[CatGenieSensorDescription, ...] = (
    CatGenieSensorDescription(
        key="state",
        translation_key="state",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(set(STATE_NAMES.values())),
        value_fn=lambda g: g.state,
        attributes_fn=lambda g: {"state_code": g.state_code},
    ),
    CatGenieSensorDescription(
        key="sani_solution",
        translation_key="sani_solution",
        native_unit_of_measurement="cycles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda g: g.washes_left,
    ),
    CatGenieSensorDescription(
        key="clean_progress",
        translation_key="clean_progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        available_fn=lambda g: g.is_cleaning,
        value_fn=lambda g: g.progress,
    ),
    CatGenieSensorDescription(
        key="last_clean",
        translation_key="last_clean",
        device_class=SensorDeviceClass.TIMESTAMP,
        needs_connection=False,
        value_fn=lambda g: g.last_clean,
    ),
    CatGenieSensorDescription(
        key="schedule",
        translation_key="schedule",
        value_fn=lambda g: ", ".join(_local_times(g.schedule_utc)) or "none",
        attributes_fn=lambda g: {"times": _local_times(g.schedule_utc)},
    ),
    CatGenieSensorDescription(
        key="do_not_disturb",
        translation_key="do_not_disturb",
        value_fn=_dnd,
    ),
    CatGenieSensorDescription(
        key="total_cycles",
        translation_key="total_cycles",
        native_unit_of_measurement="cycles",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda g: g.total_cycles,
    ),
    CatGenieSensorDescription(
        key="cartridge_capacity",
        translation_key="cartridge_capacity",
        native_unit_of_measurement="cycles",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        exists_fn=lambda g: g.cartridge_capacity is not None,
        value_fn=lambda g: g.cartridge_capacity,
    ),
)

ACTIVITY_SENSORS: tuple[CatGenieActivitySensorDescription, ...] = (
    CatGenieActivitySensorDescription(
        key="last_visit",
        translation_key="last_visit",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda a, g: _last([v.time for v in _visits(a, g)]),
        attributes_fn=_visit_attrs,
    ),
    CatGenieActivitySensorDescription(
        key="visits_today",
        translation_key="visits_today",
        native_unit_of_measurement="visits",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda a, g: _today([v.time for v in _visits(a, g)]),
    ),
    CatGenieActivitySensorDescription(
        key="cycles_today",
        translation_key="cycles_today",
        native_unit_of_measurement="cycles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda a, g: _today(_cycles(a, g)),
        attributes_fn=_cycle_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up CatGenie sensors."""
    add_entities_for_new_devices(entry, async_add_entities, SENSORS, CatGenieSensor)
    add_entities_for_new_devices(
        entry, async_add_entities, ACTIVITY_SENSORS, CatGenieActivitySensor
    )


class CatGenieSensor(CatGenieEntity, SensorEntity):
    """A sensor fed by the device record."""

    entity_description: CatGenieSensorDescription

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.genie)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attributes_fn(self.genie)


class CatGenieActivitySensor(CatGenieEntity, SensorEntity):
    """A sensor fed by the visit/cycle history (refreshed every few minutes)."""

    entity_description: CatGenieActivitySensorDescription

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.activity is not None

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data.activity, self.genie)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attributes_fn(
            self.coordinator.data.activity, self.genie
        )
