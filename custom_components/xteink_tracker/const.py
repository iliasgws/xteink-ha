"""Constants for the XTEINK Order Tracker integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "xteink_tracker"
CONF_ORDER: Final = "order"
CONF_COOKIE: Final = "cookie"
CONF_SCAN_INTERVAL: Final = "scan_interval"

DEFAULT_SCAN_INTERVAL: Final = 30
MIN_SCAN_INTERVAL: Final = 1
MAX_SCAN_INTERVAL: Final = 1440
EVENT_ORDER_CHANGED: Final = f"{DOMAIN}_order_changed"

MANUFACTURER: Final = "XTEINK"
