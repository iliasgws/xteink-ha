"""Data coordinator for the XTEINK Order Tracker integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    ConfigEntryAuthFailed,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import (
    OrderSnapshot,
    XteinkAuthError,
    XteinkError,
    fetch_order,
    is_delivered,
)
from .const import (
    CONF_COOKIE,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_ORDER_CHANGED,
)

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
MAX_EVENTS = 500

CHANGE_FIELDS = (
    "status",
    "carrier",
    "tracking_number",
    "tracking_url",
    "estimated_delivery",
    "last_event",
    "last_event_at",
)


class XteinkCoordinator(DataUpdateCoordinator[OrderSnapshot]):
    """Poll one XTEINK order."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(minutes=minutes),
        )
        self.entry = entry
        self.order_id: str = entry.data["order"]
        self._store: Store[dict] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{self.order_id}"
        )
        self._events: list[dict] = []

    async def async_load_history(self) -> None:
        """Load the stored tracking events."""
        data = await self._store.async_load()
        self._events = list((data or {}).get("events", []))

    async def _async_update_data(self) -> OrderSnapshot:
        session = async_get_clientsession(self.hass)
        try:
            snapshot, jar = await fetch_order(
                session, dict(self.entry.data[CONF_COOKIE]), self.order_id
            )
        except XteinkAuthError as error:
            raise ConfigEntryAuthFailed(str(error)) from error
        except XteinkError as error:
            raise UpdateFailed(str(error)) from error

        merged = self._merge_events(snapshot.events)
        if len(merged) != len(self._events):
            self._events = merged
            await self._store.async_save({"events": merged})
        snapshot.events = merged

        if jar != self.entry.data[CONF_COOKIE]:
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={**self.entry.data, CONF_COOKIE: jar},
            )

        previous = self.data
        if previous is not None:
            changes = {
                field: [getattr(previous, field), getattr(snapshot, field)]
                for field in CHANGE_FIELDS
                if getattr(previous, field) != getattr(snapshot, field)
            }
            if len(previous.parcels) != len(snapshot.parcels):
                changes["parcel_count"] = [len(previous.parcels), len(snapshot.parcels)]
            if changes:
                tags: list[str] = []
                if not is_delivered(previous) and is_delivered(snapshot):
                    tags.append("delivered")
                if (
                    previous.last_event_raw != snapshot.last_event_raw
                    and snapshot.last_event_raw == "OUT_FOR_DELIVERY"
                ):
                    tags.append("out_for_delivery")
                if (
                    previous.status_raw != snapshot.status_raw
                    and snapshot.status_raw == "FULFILLED"
                ) or (not previous.parcels and snapshot.parcels):
                    tags.append("shipped")
                self.hass.bus.async_fire(
                    EVENT_ORDER_CHANGED,
                    {
                        "entry_id": self.entry.entry_id,
                        "order_id": self.order_id,
                        "order": snapshot.name,
                        "tags": tags,
                        "changes": changes,
                        "current": snapshot.as_dict(),
                        "previous": previous.as_dict(),
                    },
                )
        return snapshot

    def _merge_events(self, incoming: list[dict]) -> list[dict]:
        """Add new events to the stored history."""
        known = {event.get("id") for event in self._events}
        merged = list(self._events)
        for event in incoming:
            if event.get("id") not in known:
                merged.append(event)
                known.add(event.get("id"))
        merged.sort(key=lambda event: event.get("at") or "", reverse=True)
        return merged[:MAX_EVENTS]
