"""Do-not-disturb window: cat activation won't start a cycle inside it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time

from homeassistant.components.time import TimeEntity, TimeEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import CatGenieConfigEntry
from .entity import (
    CatGenieEntity,
    CatGenieEntityDescription,
    add_entities_for_new_devices,
)
from .models import local_hm_to_utc

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class CatGenieTimeDescription(CatGenieEntityDescription, TimeEntityDescription):
    """A time stored in the configuration as 'HH:mm:ss' UTC."""

    config_key: str


TIMES: tuple[CatGenieTimeDescription, ...] = (
    CatGenieTimeDescription(
        key="dnd_start",
        translation_key="dnd_start",
        config_key="dndFrom",
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda g: g.config_get("dndFrom") is not None,
    ),
    CatGenieTimeDescription(
        key="dnd_end",
        translation_key="dnd_end",
        config_key="dndTo",
        entity_category=EntityCategory.CONFIG,
        exists_fn=lambda g: g.config_get("dndTo") is not None,
    ),
)


def utc_hms_to_local_time(value: str) -> time | None:
    """'HH:mm:ss' UTC -> local time of day."""
    try:
        h, m, *rest = (int(p) for p in value.split(":"))
        moment = datetime.combine(
            dt_util.utcnow().date(), time(h, m, rest[0] if rest else 0), UTC
        )
    except (AttributeError, TypeError, ValueError):
        return None
    return dt_util.as_local(moment).time().replace(second=0, tzinfo=None)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the do-not-disturb times."""
    add_entities_for_new_devices(entry, async_add_entities, TIMES, CatGenieTime)


class CatGenieTime(CatGenieEntity, TimeEntity):
    """Start or end of the do-not-disturb window, in local time."""

    entity_description: CatGenieTimeDescription

    @property
    def native_value(self) -> time | None:
        return utc_hms_to_local_time(self.genie.config_get(self.entity_description.config_key))

    async def async_set_value(self, value: time) -> None:
        utc = local_hm_to_utc(value.replace(second=0), dt_util.get_default_time_zone())
        cfg = self.genie.config_with(self.entity_description.config_key, utc)
        await self.coordinator.async_set_configuration(self._mid, cfg)
