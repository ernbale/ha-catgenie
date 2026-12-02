"""Volume, cat activation delay, cat sensitivity and panel lock delay."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    AUTO_LOCK_MAX,
    AUTO_LOCK_STEP,
    CAT_DELAY_MAX,
    CAT_DELAY_MIN,
    CAT_SENSE_MAX,
    CAT_SENSE_MIN,
    VOLUME_MAX,
    VOLUME_MIN,
)
from .coordinator import CatGenieConfigEntry
from .entity import (
    CatGenieEntity,
    CatGenieEntityDescription,
    add_entities_for_new_devices,
)

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class CatGenieNumberDescription(CatGenieEntityDescription, NumberEntityDescription):
    """A number stored under one configuration key."""

    config_key: str


# Values stay in seconds, as kclif9/hasscatgenie exposed them, so history
# and dashboards keep their unit. Ranges follow the app's settings screens.
NUMBERS: tuple[CatGenieNumberDescription, ...] = (
    CatGenieNumberDescription(
        key="volume_level",
        translation_key="volume_level",
        config_key="volumeLevel",
        entity_category=EntityCategory.CONFIG,
        native_min_value=VOLUME_MIN,
        native_max_value=VOLUME_MAX,
        native_step=1,
        mode=NumberMode.SLIDER,
    ),
    CatGenieNumberDescription(
        key="cat_delay",
        translation_key="cat_delay",
        config_key="catDelay",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=CAT_DELAY_MIN,
        native_max_value=CAT_DELAY_MAX,
        native_step=60,
        mode=NumberMode.BOX,
    ),
    CatGenieNumberDescription(
        key="cat_sensitivity",
        translation_key="cat_sensitivity",
        config_key="catSense",
        entity_category=EntityCategory.CONFIG,
        native_min_value=CAT_SENSE_MIN,
        native_max_value=CAT_SENSE_MAX,
        native_step=1,
        mode=NumberMode.BOX,
    ),
    CatGenieNumberDescription(
        key="auto_lock_delay",
        translation_key="auto_lock_delay",
        config_key="autoLock",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=0,
        native_max_value=AUTO_LOCK_MAX,
        native_step=AUTO_LOCK_STEP,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up CatGenie numbers."""
    add_entities_for_new_devices(entry, async_add_entities, NUMBERS, CatGenieNumber)


class CatGenieNumber(CatGenieEntity, NumberEntity):
    """A CatGenie setting."""

    entity_description: CatGenieNumberDescription

    @property
    def native_value(self) -> float | None:
        return self.genie.config_get(self.entity_description.config_key)

    async def async_set_native_value(self, value: float) -> None:
        cfg = self.genie.config_with(self.entity_description.config_key, int(round(value)))
        await self.coordinator.async_set_configuration(self._mid, cfg)
