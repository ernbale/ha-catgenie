"""Base entity for the CatGenie integration."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import CatGenieConfigEntry, CatGenieCoordinator
from .models import CatGenie


@dataclass(frozen=True, kw_only=True)
class CatGenieEntityDescription(EntityDescription):
    """Describe a CatGenie entity."""

    # Most entities go unavailable while the unit is offline; the
    # connectivity sensor and the history sensors stay available.
    needs_connection: bool = True
    available_fn: Callable[[CatGenie], bool] = lambda _: True
    exists_fn: Callable[[CatGenie], bool] = lambda _: True


class CatGenieEntity(CoordinatorEntity[CatGenieCoordinator]):
    """One entity of one CatGenie."""

    _attr_has_entity_name = True
    entity_description: CatGenieEntityDescription

    def __init__(
        self,
        coordinator: CatGenieCoordinator,
        description: CatGenieEntityDescription,
        manufacturer_id: str,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._mid = manufacturer_id
        # Same unique_id scheme as kclif9/hasscatgenie and netadmindave/ha-catgenie.
        self._attr_unique_id = f"{manufacturer_id}_{description.key}"
        genie = self.genie
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, manufacturer_id)},
            connections={(CONNECTION_NETWORK_MAC, genie.mac)} if genie.mac else set(),
            manufacturer=MANUFACTURER,
            model="CatGenie A.I.",
            name=genie.name,
            serial_number=manufacturer_id,
            sw_version=genie.firmware,
            hw_version=genie.hw_revision,
        )

    @property
    def genie(self) -> CatGenie:
        return self.coordinator.data.devices[self._mid]

    @property
    def available(self) -> bool:
        if not super().available or self._mid not in self.coordinator.data.devices:
            return False
        genie = self.genie
        if self.entity_description.needs_connection and not genie.connected:
            return False
        return self.entity_description.available_fn(genie)


def add_entities_for_new_devices(
    entry: CatGenieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    descriptions: Iterable[CatGenieEntityDescription],
    factory: Callable[[CatGenieCoordinator, CatGenieEntityDescription, str], Entity],
) -> None:
    """Add entities now and whenever a new CatGenie appears on the account."""
    coordinator = entry.runtime_data
    descriptions = tuple(descriptions)
    known: set[str] = set()

    def _add_new() -> None:
        new = set(coordinator.data.devices) - known
        if not new:
            return
        known.update(new)
        async_add_entities(
            factory(coordinator, description, mid)
            for mid in new
            for description in descriptions
            if description.exists_fn(coordinator.data.devices[mid])
        )

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))
