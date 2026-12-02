"""Cleaning mode: automatic (cat activation), scheduled, manual."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MODE_AUTOMATIC, MODE_MANUAL, MODE_SCHEDULED
from .coordinator import CatGenieConfigEntry
from .entity import (
    CatGenieEntity,
    CatGenieEntityDescription,
    add_entities_for_new_devices,
)

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class CatGenieSelectDescription(CatGenieEntityDescription, SelectEntityDescription):
    """Describe a CatGenie select."""


SELECTS = (
    CatGenieSelectDescription(
        key="cleaning_mode",
        translation_key="cleaning_mode",
        entity_category=EntityCategory.CONFIG,
        options=[MODE_AUTOMATIC, MODE_SCHEDULED, MODE_MANUAL],
        exists_fn=lambda g: bool(g.configuration),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up CatGenie selects."""
    add_entities_for_new_devices(entry, async_add_entities, SELECTS, CatGenieModeSelect)


class CatGenieModeSelect(CatGenieEntity, SelectEntity):
    """The cleaning mode.

    configuration.mode is 0 for cat activation and 1 for time activation;
    configuration.manual = 1 overrides both.
    """

    @property
    def current_option(self) -> str | None:
        return self.genie.mode

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_configuration(
            self._mid, self.genie.config_for_mode(option)
        )
