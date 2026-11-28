"""Device triggers for the XTEINK Order Tracker integration."""

from __future__ import annotations

from typing import Any

from homeassistant.core import CALLBACK_TYPE, Event, HassJob, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, EVENT_ORDER_CHANGED

TRIGGER_TYPES = ("shipped", "out_for_delivery", "delivered")


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, Any]]:
    """Return the triggers for one order device."""
    device = dr.async_get(hass).async_get(device_id)
    if not device or not any(identifier[0] == DOMAIN for identifier in device.identifiers):
        return []
    return [
        {
            "platform": "device",
            "domain": DOMAIN,
            "device_id": device_id,
            "type": trigger_type,
            "metadata": {},
        }
        for trigger_type in TRIGGER_TYPES
    ]


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    """Attach one device trigger to the order changed event."""
    device = dr.async_get(hass).async_get(config["device_id"])
    order_id = None
    if device:
        for identifier in device.identifiers:
            if identifier[0] == DOMAIN:
                order_id = identifier[1]
                break

    job = HassJob(action, f"{DOMAIN} device trigger {trigger_info}")
    trigger_type = config["type"]

    @callback
    def forward(event: Event) -> None:
        if order_id and event.data.get("order_id") != order_id:
            return
        if trigger_type not in (event.data.get("tags") or []):
            return
        hass.loop.call_soon(
            hass.async_run_hass_job,
            job,
            {
                "trigger": {
                    "platform": "device",
                    "device_id": config["device_id"],
                    "type": trigger_type,
                    "event": event,
                    "description": f"{trigger_type} for order {order_id or 'unknown'}",
                }
            },
            event.context,
        )

    return hass.bus.async_listen(EVENT_ORDER_CHANGED, forward)
