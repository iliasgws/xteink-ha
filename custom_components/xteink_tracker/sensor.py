"""Sensor platform for the XTEINK Order Tracker integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import XteinkConfigEntry
from .api import OrderSnapshot
from .const import DOMAIN, MANUFACTURER
from .coordinator import XteinkCoordinator


@dataclass(frozen=True, kw_only=True)
class XteinkSensorDescription(SensorEntityDescription):
    """Describe one order sensor."""

    value_fn: Callable[[OrderSnapshot], object]


SENSORS: tuple[XteinkSensorDescription, ...] = (
    XteinkSensorDescription(
        key="status",
        translation_key="status",
        icon="mdi:package-variant-closed",
        value_fn=lambda order: order.status,
    ),
    XteinkSensorDescription(
        key="carrier",
        translation_key="carrier",
        icon="mdi:truck",
        value_fn=lambda order: order.carrier,
    ),
    XteinkSensorDescription(
        key="tracking_number",
        translation_key="tracking_number",
        icon="mdi:barcode",
        value_fn=lambda order: order.tracking_number,
    ),
    XteinkSensorDescription(
        key="estimated_delivery",
        translation_key="estimated_delivery",
        icon="mdi:calendar-clock",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda order: _parse_datetime(order.estimated_delivery),
    ),
    XteinkSensorDescription(
        key="last_event",
        translation_key="last_event",
        icon="mdi:map-marker-path",
        value_fn=lambda order: order.last_event,
    ),
)


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return dt_util.parse_datetime(value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XteinkConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the order sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        XteinkSensor(coordinator, description) for description in SENSORS
    )


class XteinkSensor(CoordinatorEntity[XteinkCoordinator], SensorEntity):
    """A sensor that reads one field from the order snapshot."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: XteinkCoordinator, description: XteinkSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.order_hash}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.order_hash)},
            manufacturer=MANUFACTURER,
            name=coordinator.data.name if coordinator.data else "XTEINK order",
            model="Order",
            configuration_url="https://account.xteink.com",
        )

    @property
    def native_value(self) -> object:
        """Return the current value."""
        if not self.coordinator.data:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        """Return extra details for some sensors."""
        order = self.coordinator.data
        if not order:
            return None
        if self.entity_description.key == "tracking_number" and order.tracking_url:
            return {"tracking_url": order.tracking_url}
        if self.entity_description.key == "last_event" and order.last_event_at:
            return {"at": order.last_event_at}
        if self.entity_description.key == "status":
            return {"shipped_at": order.shipped_at, "order": order.name}
        return None
