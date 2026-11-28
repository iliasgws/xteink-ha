"""Sensor platform for the XTEINK Order Tracker integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import XteinkConfigEntry
from .api import OrderSnapshot, Parcel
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
    XteinkSensorDescription(
        key="last_event_time",
        translation_key="last_event_time",
        icon="mdi:clock-outline",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda order: _parse_datetime(order.last_event_at),
    ),
    XteinkSensorDescription(
        key="event_count",
        translation_key="event_count",
        icon="mdi:history",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda order: len(order.events),
    ),
    XteinkSensorDescription(
        key="delivery_countdown",
        translation_key="delivery_countdown",
        icon="mdi:timer-sand",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement="h",
        suggested_display_precision=1,
        value_fn=_countdown,
    ),
)


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return dt_util.parse_datetime(value)


def _local(value: str | None) -> str | None:
    """Convert a UTC timestamp to the Home Assistant time zone."""
    parsed = _parse_datetime(value)
    return dt_util.as_local(parsed).isoformat() if parsed else None


def _countdown(order: OrderSnapshot) -> float | None:
    """Return hours until the delivery estimate."""
    when = _parse_datetime(order.estimated_delivery)
    if not when:
        return None
    return round(max((when - dt_util.utcnow()).total_seconds(), 0) / 3600, 1)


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

    known: dict[str, int] = {}

    @callback
    def add_parcels() -> None:
        if not coordinator.data:
            return
        entities = []
        for parcel in coordinator.data.parcels:
            key = parcel.number or f"{parcel.carrier}-{len(known) + 1}"
            if key in known:
                continue
            known[key] = len(known) + 1
            entities.append(XteinkParcelSensor(coordinator, key, known[key], parcel))
        if entities:
            async_add_entities(entities)

    add_parcels()
    entry.async_on_unload(coordinator.async_add_listener(add_parcels))


class XteinkSensor(CoordinatorEntity[XteinkCoordinator], SensorEntity):
    """A sensor that reads one field from the order snapshot."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: XteinkCoordinator, description: XteinkSensorDescription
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
            return {"at": order.last_event_at, "at_local": _local(order.last_event_at)}
        if self.entity_description.key == "event_count":
            return {
                "events": [
                    {
                        "status": event.get("status"),
                        "message": event.get("message"),
                        "at": event.get("at"),
                        "at_local": _local(event.get("at")),
                    }
                    for event in order.events
                ]
            }
        if self.entity_description.key == "status":
            return {
                "shipped_at": order.shipped_at,
                "shipped_at_local": _local(order.shipped_at),
                "order": order.name,
            }
        return None


class XteinkParcelSensor(CoordinatorEntity[XteinkCoordinator], SensorEntity):
    """One shipment with its own tracking number."""

    _attr_has_entity_name = True
    _attr_translation_key = "parcel"
    _attr_icon = "mdi:package-variant"

    def __init__(
        self,
        coordinator: XteinkCoordinator,
        key: str,
        index: int,
        parcel: Parcel,
    ) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{coordinator.order_id}_parcel_{key}"
        self._attr_translation_placeholders = {"index": str(index)}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.order_id)},
            manufacturer=MANUFACTURER,
            name=coordinator.data.name if coordinator.data else "XTEINK order",
            model="Order",
            configuration_url="https://account.xteink.com",
        )

    @property
    def _parcel(self) -> Parcel | None:
        if not self.coordinator.data:
            return None
        for index, parcel in enumerate(self.coordinator.data.parcels, start=1):
            key = parcel.number or f"{parcel.carrier}-{index}"
            if key == self._key:
                return parcel
        return None

    @property
    def native_value(self) -> str | None:
        """Return the tracking number, or the carrier when it is missing."""
        parcel = self._parcel
        if not parcel:
            return None
        return parcel.number or parcel.carrier

    @property
    def extra_state_attributes(self) -> dict[str, object] | None:
        """Return the carrier, link, and shipment state."""
        parcel = self._parcel
        if not parcel:
            return None
        return {
            "carrier": parcel.carrier,
            "tracking_number": parcel.number,
            "tracking_url": parcel.url,
            "shipment_status": parcel.status,
            "carrier_status": parcel.event_status,
        }
