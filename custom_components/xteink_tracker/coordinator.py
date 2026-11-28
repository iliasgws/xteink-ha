"""Data coordinator for the XTEINK Order Tracker integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    ConfigEntryAuthFailed,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import OrderSnapshot, XteinkAuthError, XteinkError, fetch_order
from .const import (
    CONF_COOKIE,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_ORDER_CHANGED,
)

_LOGGER = logging.getLogger(__name__)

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
            if changes:
                self.hass.bus.async_fire(
                    EVENT_ORDER_CHANGED,
                    {
                        "entry_id": self.entry.entry_id,
                        "order": snapshot.name,
                        "changes": changes,
                        "current": snapshot.as_dict(),
                        "previous": previous.as_dict(),
                    },
                )
        return snapshot
