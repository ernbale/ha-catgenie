"""Configuration switches: panel lock and cycle extras."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
    SwitchEntityDescription,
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

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class CatGenieSwitchDescription(CatGenieEntityDescription, SwitchEntityDescription):
    """A switch stored under one (dotted) configuration key."""

    path: str
    on_value: Any = True
    off_value: Any = False


SWITCHES: tuple[CatGenieSwitchDescription, ...] = (
    CatGenieSwitchDescription(
        key="child_lock", translation_key="child_lock", path="childLock", on_value=1, off_value=0
    ),
    CatGenieSwitchDescription(key="extra_dry", translation_key="extra_dry", path="extraDry"),
    CatGenieSwitchDescription(
        key="extra_wash", translation_key="extra_wash", path="binaryElements.EXTRA_WASH"
    ),
    CatGenieSwitchDescription(
        key="extra_shake", translation_key="extra_shake", path="binaryElements.EXTRA_SHAKE"
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up CatGenie switches."""
    add_entities_for_new_devices(entry, async_add_entities, SWITCHES, CatGenieSwitch)


class CatGenieSwitch(CatGenieEntity, SwitchEntity):
    """A CatGenie setting that is on or off."""

    entity_description: CatGenieSwitchDescription
    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool | None:
        value = self.genie.config_get(self.entity_description.path)
        return None if value is None else bool(value)

    async def _set(self, on: bool) -> None:
        d = self.entity_description
        cfg = self.genie.config_with(d.path, d.on_value if on else d.off_value)
        await self.coordinator.async_set_configuration(self._mid, cfg)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
