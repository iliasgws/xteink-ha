"""Constants for the XTEINK Order Tracker integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "xteink_tracker"
CONF_ORDER: Final = "order"
CONF_COOKIE: Final = "cookie"

SCAN_INTERVAL: Final = timedelta(minutes=30)
EVENT_ORDER_CHANGED: Final = f"{DOMAIN}_order_changed"

MANUFACTURER: Final = "XTEINK"
