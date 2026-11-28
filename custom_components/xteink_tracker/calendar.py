"""Delivery calendar for the XTEINK Order Tracker integration."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import XteinkConfigEntry
from .const import DOMAIN, MANUFACTURER
from .coordinator import XteinkCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: XteinkConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the delivery calendar."""
    async_add_entities([XteinkDeliveryCalendar(entry.runtime_data)])


def _as_date(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value


class XteinkDeliveryCalendar(CoordinatorEntity[XteinkCoordinator], CalendarEntity):
    """Show the estimated delivery date."""

    _attr_has_entity_name = True
    _attr_translation_key = "delivery"
    _attr_icon = "mdi:truck-delivery"

    def __init__(self, coordinator: XteinkCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.order_id}_delivery_calendar"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.order_id)},
            manufacturer=MANUFACTURER,
            name=coordinator.data.name if coordinator.data else "XTEINK order",
            model="Order",
            configuration_url="https://account.xteink.com",
        )

    def _event(self) -> CalendarEvent | None:
        order = self.coordinator.data
        if not order or not order.estimated_delivery:
            return None
        parsed = dt_util.parse_datetime(order.estimated_delivery)
        if not parsed:
            return None
        day = dt_util.as_local(parsed).date()
        details = [order.status]
        if order.tracking_number:
            details.append(f"{order.carrier or 'Carrier'} {order.tracking_number}")
        if order.tracking_url:
            details.append(order.tracking_url)
        return CalendarEvent(
            start=day,
            end=day + timedelta(days=1),
            summary=f"Delivery: {order.name}",
            description=" · ".join(details),
        )

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next delivery event."""
        return self._event()

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return delivery events in a range."""
        event = self._event()
        if not event:
            return []
        if event.end > _as_date(start_date) and event.start < _as_date(end_date):
            return [event]
        return []
