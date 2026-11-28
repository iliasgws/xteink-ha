"""Diagnostics for the XTEINK Order Tracker integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_COOKIE, CONF_ORDER, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics. The session cookie is never included."""
    coordinator = entry.runtime_data
    order = coordinator.data
    return {
        "order_id": entry.data[CONF_ORDER],
        "scan_interval_minutes": entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        ),
        "cookie_present": bool(entry.data.get(CONF_COOKIE)),
        "last_update_success": coordinator.last_update_success,
        "snapshot": order.as_dict() if order else None,
        "events": [
            {
                "status": event.get("status"),
                "at": event.get("at"),
                "message": event.get("message"),
                "city": event.get("city"),
                "country": event.get("country"),
            }
            for event in (order.events if order else [])
        ],
    }
