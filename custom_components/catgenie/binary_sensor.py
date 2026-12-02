"""Binary sensors for the CatGenie integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CatGenieConfigEntry
from .entity import (
    CatGenieEntity,
    CatGenieEntityDescription,
    add_entities_for_new_devices,
)
from .models import CatGenie

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class CatGenieBinarySensorDescription(
    CatGenieEntityDescription, BinarySensorEntityDescription
):
    """Describe a CatGenie binary sensor."""

    value_fn: Callable[[CatGenie], bool | None]
    attributes_fn: Callable[[CatGenie], dict[str, Any] | None] = lambda _: None


BINARY_SENSORS: tuple[CatGenieBinarySensorDescription, ...] = (
    CatGenieBinarySensorDescription(
        key="connected",
        translation_key="connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        needs_connection=False,
        value_fn=lambda g: g.connected,
    ),
    CatGenieBinarySensorDescription(
        key="status",
        translation_key="status",
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=lambda g: g.is_cleaning,
    ),
    CatGenieBinarySensorDescription(
        key="problem",
        translation_key="problem",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda g: g.has_problem,
        attributes_fn=lambda g: {
            "active_errors": g.active_errors,
            "main_error": g.main_error,
        },
    ),
    CatGenieBinarySensorDescription(
        key="sani_low",
        translation_key="sani_low",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda g: g.sani_low,
    ),
    CatGenieBinarySensorDescription(
        key="occupancy",
        translation_key="occupancy",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        value_fn=lambda g: g.cat_detected,
    ),
    CatGenieBinarySensorDescription(
        key="heater_fault",
        translation_key="heater_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda g: g.low_heater,
    ),
    CatGenieBinarySensorDescription(
        key="fan_shutter",
        translation_key="fan_shutter",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda g: g.fan_shutter,
    ),
    CatGenieBinarySensorDescription(
        key="operation_error",
        translation_key="operation_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda g: g.operation_error is not None,
        attributes_fn=lambda g: (
            {"error": g.operation_error} if g.operation_error is not None else None
        ),
    ),
    CatGenieBinarySensorDescription(
        key="network_type",
        translation_key="network_type",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda g: (g.connection_mode or "").lower() == "wifi",
        attributes_fn=lambda g: (
            {"network_type": g.connection_mode} if g.connection_mode else None
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up CatGenie binary sensors."""
    add_entities_for_new_devices(
        entry, async_add_entities, BINARY_SENSORS, CatGenieBinarySensor
    )


class CatGenieBinarySensor(CatGenieEntity, BinarySensorEntity):
    """A CatGenie binary sensor."""

    entity_description: CatGenieBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.genie)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attributes_fn(self.genie)
