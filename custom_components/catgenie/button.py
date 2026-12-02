"""Cycle control buttons (cloud: device/management/{id}/operation)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, CleaningState
from .coordinator import CatGenieConfigEntry
from .entity import (
    CatGenieEntity,
    CatGenieEntityDescription,
    add_entities_for_new_devices,
)

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class CatGenieButtonDescription(CatGenieEntityDescription, ButtonEntityDescription):
    """Describe a CatGenie button. state None means "refresh now"."""

    state: CleaningState | None


BUTTONS: tuple[CatGenieButtonDescription, ...] = (
    CatGenieButtonDescription(
        key="start_clean",
        translation_key="start_clean",
        state=CleaningState.PLAY,
        available_fn=lambda g: not g.is_cleaning,
    ),
    CatGenieButtonDescription(
        key="start_special_clean",
        translation_key="start_special_clean",
        state=CleaningState.PLAY_SPECIAL,
        available_fn=lambda g: not g.is_cleaning,
    ),
    CatGenieButtonDescription(
        key="pause_clean",
        translation_key="pause_clean",
        state=CleaningState.SUSPENDED,
        available_fn=lambda g: g.is_cleaning and not g.is_paused,
    ),
    CatGenieButtonDescription(
        key="resume_clean",
        translation_key="resume_clean",
        state=CleaningState.RESUMED,
        available_fn=lambda g: g.is_paused,
    ),
    # The app stops a cycle with ABORT (4). Sending IDLE (0) does not stop it.
    CatGenieButtonDescription(
        key="stop_clean",
        translation_key="stop_clean",
        state=CleaningState.ABORT,
        available_fn=lambda g: g.is_cleaning,
    ),
    CatGenieButtonDescription(
        key="refresh",
        translation_key="refresh",
        entity_category=EntityCategory.DIAGNOSTIC,
        needs_connection=False,
        state=None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up CatGenie buttons."""
    add_entities_for_new_devices(entry, async_add_entities, BUTTONS, CatGenieButton)


class CatGenieButton(CatGenieEntity, ButtonEntity):
    """A CatGenie button."""

    entity_description: CatGenieButtonDescription

    async def async_press(self) -> None:
        state = self.entity_description.state
        if state is None:
            await self.coordinator.async_request_refresh()
            return
        # Each button is only available when it makes sense (no "start" while
        # a cycle runs); check again in case the state changed meanwhile.
        if not self.entity_description.available_fn(self.genie):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="not_now"
            )
        await self.coordinator.async_operation(self._mid, state)
