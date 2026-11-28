"""Binary sensors for the XTEINK Order Tracker integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import XteinkConfigEntry
from .api import OrderSnapshot, is_delivered, is_out_for_delivery
from .const import DOMAIN, MANUFACTURER
from .coordinator import XteinkCoordinator


@dataclass(frozen=True, kw_only=True)
class XteinkBinaryDescription(BinarySensorEntityDescription):
    """Describe one order binary sensor."""

    value_fn: Any


def _delayed(order: OrderSnapshot) -> bool:
    if is_delivered(order):
        return False
    if order.last_event_raw == "DELAYED":
        return True
    when = dt_util.parse_datetime(order.estimated_delivery or "")
    return bool(when and when < dt_util.utcnow())


BINARY_SENSORS: tuple[XteinkBinaryDescription, ...] = (
    XteinkBinaryDescription(
        key="out_for_delivery",
        translation_key="out_for_delivery",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        icon="mdi:truck-fast",
        value_fn=is_out_for_delivery,
    ),
    XteinkBinaryDescription(
        key="delivered",
        translation_key="delivered",
        device_class=BinarySensorDeviceClass.OCCUPANCY,
        icon="mdi:package-variant-closed-check",
        value_fn=is_delivered,
    ),
    XteinkBinaryDescription(
        key="delayed",
        translation_key="delayed",
        device_class=BinarySensorDeviceClass.PROBLEM,
        icon="mdi:clock-alert",
        value_fn=_delayed,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XteinkConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the order binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        XteinkBinarySensor(coordinator, description) for description in BINARY_SENSORS
    )


class XteinkBinarySensor(CoordinatorEntity[XteinkCoordinator], BinarySensorEntity):
    """A binary sensor that reads one condition from the order."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: XteinkCoordinator, description: XteinkBinaryDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.order_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.order_id)},
            manufacturer=MANUFACTURER,
            name=coordinator.data.name if coordinator.data else "XTEINK order",
            model="Order",
            configuration_url="https://account.xteink.com",
        )

    @property
    def is_on(self) -> bool:
        """Return the current condition."""
        if not self.coordinator.data:
            return False
        return bool(self.entity_description.value_fn(self.coordinator.data))

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        """Return the estimate for the delayed sensor."""
        if not self.coordinator.data:
            return None
        if self.entity_description.key in ("delayed", "out_for_delivery"):
            return {"estimated_delivery": self.coordinator.data.estimated_delivery}
        return None
