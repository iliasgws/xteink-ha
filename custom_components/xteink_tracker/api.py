"""API client for the XTEINK customer account (Shopify Customer Accounts)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse
from typing import Any

import aiohttp

ACCOUNT_ORIGIN = "https://account.xteink.com"
GRAPHQL_PATH = "/customer/api/unstable/graphql"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
)
TIMEOUT = aiohttp.ClientTimeout(total=30)

ORDER_QUERY = """query TrackerOrder($orderId: ID!) {
  order(id: $orderId) {
    id
    name
    number
    processedAt
    customerFulfillmentStatus
    fulfillmentStatus
    deliveryPrediction { minDeliveryDate maxDeliveryDate }
    fulfillments(first: 10) {
      edges {
        node {
          status
          latestShipmentStatus
          estimatedDeliveryAt
          trackingInformation { company number url }
          deliveryEstimate { estimatedAfter estimatedBefore onTime }
          events(first: 50) { edges { node { id status message happenedAt city country } } }
        }
      }
    }
  }
}"""

STATUS_LABELS = {
    "CONFIRMED": "Confirmed",
    "IN_PROGRESS": "In progress",
    "FULFILLED": "Fulfilled",
    "UNFULFILLED": "Not yet fulfilled",
    "PARTIALLY_FULFILLED": "Partly fulfilled",
    "RESTOCKED": "Restocked",
    "PENDING_FULFILLMENT": "Pending fulfillment",
    "OPEN": "Open",
    "ON_HOLD": "On hold",
    "SCHEDULED": "Scheduled",
    "READY_FOR_PICKUP": "Ready for pickup",
    "READY_FOR_DELIVERY": "Ready for delivery",
}


class XteinkError(Exception):
    """Base error for this integration."""


class XteinkAuthError(XteinkError):
    """The saved session is no longer valid."""


class XteinkApiError(XteinkError):
    """The account returned an error."""


class XteinkOrderError(XteinkError):
    """The order link is not valid."""


def status_label(value: str | None) -> str:
    """Return a readable label for a status value."""
    if not value:
        return "Unknown"
    return STATUS_LABELS.get(value, value.replace("_", " ").capitalize())


def parse_order_id(value: str) -> str:
    """Extract the order ID from a link or a bare ID."""
    text = (value or "").strip()
    if not text:
        raise XteinkOrderError("Paste the order link from account.xteink.com.")
    if "://" not in text:
        if text.isalnum() and len(text) >= 6:
            return text
        raise XteinkOrderError("This is not an account.xteink.com order link.")
    parsed = urlparse(text)
    if not parsed.hostname or not parsed.hostname.endswith("xteink.com"):
        raise XteinkOrderError("This is not an account.xteink.com order link.")
    marker = "/orders/"
    if marker not in parsed.path:
        raise XteinkOrderError("This is not an account.xteink.com order link.")
    token = parsed.path.split(marker, 1)[1].split("/", 1)[0]
    if not token or not token.isalnum():
        raise XteinkOrderError("This is not an account.xteink.com order link.")
    return token


def parse_cookie_input(value: str) -> dict[str, str]:
    """Parse a Cookie value, a header block, a cURL command, or a JSON list."""
    text = (value or "").strip()
    if not text:
        return {}

    if text.startswith("["):
        import json

        items = json.loads(text)
        return {
            str(item["name"]): str(item["value"])
            for item in items
            if isinstance(item, dict) and item.get("name") and item.get("value")
        }

    for match in re.finditer(r"(?:-H|--header)\s+['\"]cookie:\s*([^'\"]+)", text, re.I):
        text = match.group(1)
        break
    else:
        header = re.search(r"(?im)^\s*cookie:\s*(.+)$", text)
        if header:
            text = header.group(1)

    if text.lower().startswith("cookie:"):
        text = text[7:]

    jar: dict[str, str] = {}
    for part in text.split(";"):
        name, separator, cookie = part.strip().partition("=")
        if separator and name and cookie:
            jar[name] = cookie
    return jar


def cookie_header(jar: dict[str, str]) -> str:
    """Build a Cookie header."""
    return "; ".join(f"{name}={value}" for name, value in jar.items())


@dataclass(slots=True)
class Parcel:
    """One shipment with its own tracking number."""

    carrier: str | None = None
    number: str | None = None
    url: str | None = None
    status: str | None = None
    event_status: str | None = None


@dataclass(slots=True)
class OrderSnapshot:
    """The status fields that this integration tracks."""

    name: str
    status: str
    status_raw: str | None
    carrier: str | None
    tracking_number: str | None
    tracking_url: str | None
    estimated_delivery: str | None
    last_event: str | None
    last_event_raw: str | None
    last_event_at: str | None
    shipped_at: str | None
    parcels: list[Parcel] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        """Return a plain dict for events and diagnostics."""
        return {
            "name": self.name,
            "status": self.status,
            "carrier": self.carrier,
            "tracking_number": self.tracking_number,
            "tracking_url": self.tracking_url,
            "estimated_delivery": self.estimated_delivery,
            "last_event": self.last_event,
            "last_event_at": self.last_event_at,
            "shipped_at": self.shipped_at,
            "parcels": len(self.parcels),
            "event_count": len(self.events),
        }


def _merge_cookies(jar: dict[str, str], response: aiohttp.ClientResponse) -> dict[str, str]:
    """Merge rotated cookies from a response."""
    next_jar = dict(jar)
    for name, morsel in response.cookies.items():
        if morsel.value:
            next_jar[name] = morsel.value
    return next_jar


async def mint_token(
    session: aiohttp.ClientSession, jar: dict[str, str]
) -> tuple[str, dict[str, str]]:
    """Exchange the shop session cookies for a short-lived access token."""
    url = f"{ACCOUNT_ORIGIN}/oauth/token"
    try:
        async with session.get(
            url,
            headers={
                "accept": "*/*",
                "accept-language": "en-US",
                "user-agent": USER_AGENT,
                "cookie": cookie_header(jar),
            },
            timeout=TIMEOUT,
        ) as response:
            if response.status in (401, 403):
                raise XteinkAuthError("The saved XTEINK session expired.")
            if response.status != 200:
                raise XteinkApiError(f"Token request returned HTTP {response.status}.")
            payload = await response.json(content_type=None)
            token = payload.get("access_token")
            if not token:
                raise XteinkAuthError("The account did not return an access token.")
            return token, _merge_cookies(jar, response)
    except aiohttp.ClientError as error:
        raise XteinkApiError(f"Cannot reach account.xteink.com: {error}") from error
    except TimeoutError as error:
        raise XteinkApiError("The account request timed out.") from error


def _summarize(order: dict[str, Any]) -> OrderSnapshot:
    nodes = [
        edge.get("node", {})
        for edge in (order.get("fulfillments") or {}).get("edges", [])
    ]
    tracking = [item for node in nodes for item in node.get("trackingInformation") or []]
    events = [
        event["node"]
        for node in nodes
        for event in (node.get("events") or {}).get("edges", [])
        if event.get("node") and event["node"].get("happenedAt")
    ]
    events.sort(key=lambda event: event["happenedAt"], reverse=True)

    prediction = order.get("deliveryPrediction") or {}
    estimates = [node.get("deliveryEstimate") for node in nodes if node.get("deliveryEstimate")]
    estimated = (
        prediction.get("maxDeliveryDate")
        or (estimates[0].get("estimatedAfter") if estimates else None)
        or next((node.get("estimatedDeliveryAt") for node in nodes if node.get("estimatedDeliveryAt")), None)
    )
    first = tracking[0] if tracking else {}
    last = events[0] if events else {}
    raw_status = order.get("customerFulfillmentStatus") or order.get("fulfillmentStatus")

    parcels: list[Parcel] = []
    for node in nodes:
        for item in node.get("trackingInformation") or []:
            parcels.append(
                Parcel(
                    carrier=item.get("company"),
                    number=item.get("number"),
                    url=item.get("url"),
                    status=node.get("status"),
                    event_status=node.get("latestShipmentStatus"),
                )
            )

    return OrderSnapshot(
        name=str(order.get("name") or "XTEINK order"),
        status=status_label(raw_status),
        status_raw=raw_status,
        carrier=first.get("company"),
        tracking_number=first.get("number"),
        tracking_url=first.get("url"),
        estimated_delivery=estimated,
        last_event=status_label(last.get("status")) if last else None,
        last_event_raw=last.get("status"),
        last_event_at=last.get("happenedAt"),
        shipped_at=order.get("processedAt"),
        parcels=parcels,
        events=[
            {
                "id": str(event.get("id") or f"{event.get('status')}@{event.get('happenedAt')}"),
                "status": status_label(event.get("status")),
                "raw_status": event.get("status"),
                "message": event.get("message"),
                "at": event.get("happenedAt"),
                "city": event.get("city"),
                "country": event.get("country"),
            }
            for event in events
        ],
    )


async def fetch_order(
    session: aiohttp.ClientSession, jar: dict[str, str], order_id: str
) -> tuple[OrderSnapshot, dict[str, str]]:
    """Fetch one order and return the snapshot and the rotated cookies."""
    token, jar = await mint_token(session, jar)
    url = f"{ACCOUNT_ORIGIN}{GRAPHQL_PATH}?operation=TrackerOrder"
    body = {
        "query": ORDER_QUERY,
        "variables": {"orderId": f"gid://shopify/Order/{order_id}"},
        "operationName": "TrackerOrder",
    }
    try:
        async with session.post(
            url,
            headers={
                "accept": "application/json",
                "accept-language": "en-US",
                "content-type": "application/json",
                "user-agent": USER_AGENT,
                "authorization": token,
                "cookie": cookie_header(jar),
            },
            json=body,
            timeout=TIMEOUT,
        ) as response:
            if response.status in (401, 403):
                raise XteinkAuthError("The saved XTEINK session expired.")
            payload = await response.json(content_type=None)
            jar = _merge_cookies(jar, response)
    except aiohttp.ClientError as error:
        raise XteinkApiError(f"Cannot reach account.xteink.com: {error}") from error
    except TimeoutError as error:
        raise XteinkApiError("The order request timed out.") from error

    if response.status != 200:
        raise XteinkApiError(f"Order request returned HTTP {response.status}.")
    errors = payload.get("errors") or []
    if errors:
        raise XteinkApiError(errors[0].get("message", "The account returned an error."))
    order = (payload.get("data") or {}).get("order")
    if not order:
        raise XteinkOrderError("The account did not return this order.")
    return _summarize(order), jar


def is_delivered(order: OrderSnapshot) -> bool:
    """Return true when the order is delivered."""
    return order.status_raw == "FULFILLED" or order.last_event_raw == "DELIVERED"


def is_out_for_delivery(order: OrderSnapshot) -> bool:
    """Return true when a parcel is out for delivery."""
    if order.last_event_raw == "OUT_FOR_DELIVERY":
        return True
    return any(parcel.event_status == "OUT_FOR_DELIVERY" for parcel in order.parcels)
