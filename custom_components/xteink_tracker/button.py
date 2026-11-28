"""Button platform for the XTEINK Order Tracker integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import XteinkConfigEntry
from .const import DOMAIN, MANUFACTURER
from .coordinator import XteinkCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XteinkConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the refresh button."""
    async_add_entities([XteinkRefreshButton(entry.runtime_data)])


class XteinkRefreshButton(CoordinatorEntity[XteinkCoordinator], ButtonEntity):
    """Poll the order immediately."""

    _attr_has_entity_name = True
    _attr_translation_key = "refresh"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: XteinkCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.order_id}_refresh"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.order_id)},
            manufacturer=MANUFACTURER,
            name=coordinator.data.name if coordinator.data else "XTEINK order",
            model="Order",
            configuration_url="https://account.xteink.com",
        )

    async def async_press(self) -> None:
        """Request a new poll."""
        await self.coordinator.async_request_refresh()
