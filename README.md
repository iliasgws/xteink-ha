# XTEINK Order Tracker for Home Assistant

A custom integration that checks one XTEINK order every 30 minutes.

Sensors:

- `sensor.xteink_order_status`
- `sensor.xteink_order_carrier`
- `sensor.xteink_order_tracking_number`
- `sensor.xteink_order_estimated_delivery` (timestamp)
- `sensor.xteink_order_last_event`
- `sensor.xteink_order_last_event_time` (timestamp)
- `sensor.xteink_order_tracking_events` (count, with every recorded event)
- `sensor.xteink_order_delivery_countdown` (hours)
- `sensor.xteink_order_parcel_1`, `parcel_2`, … (one per parcel)

Binary sensors:

- `binary_sensor.xteink_order_out_for_delivery`
- `binary_sensor.xteink_order_delivered`
- `binary_sensor.xteink_order_delayed`

Other:

- `calendar.xteink_order_delivery` shows the estimated delivery day.
- Device triggers **Shipped**, **Out for delivery**, and **Delivered** appear in the automation editor.
- **Download diagnostics** shows the stored status without the session cookie.

A **Refresh** button (`button.xteink_order_refresh`) polls immediately.

Set the polling interval in **Settings → Devices & services → XTEINK Order Tracker → Configure**. The range is 1 to 1440 minutes, with a default of 30. An interval change reloads the entry automatically.

The integration fires `xteink_tracker_order_changed` after a real change.

## Install

### HACS

1. Open HACS → **Integrations** → three-dot menu → **Custom repositories**.
2. Add `https://github.com/iliasgws/xteink-ha` with category **Integration**.
3. Install **XTEINK Order Tracker**.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration → XTEINK Order Tracker**.

### Manual

Copy `custom_components/xteink_tracker` to `/config/custom_components/` on the Home Assistant host, then restart.

## Connect the account

1. Sign in at `https://account.xteink.com` in a desktop browser.
2. Open the order page.
3. Press `F12`, open **Network**, reload the page.
4. Right-click the first `account.xteink.com` request.
5. Choose **Copy** → **Copy Request Headers**.
6. Paste the whole block into the integration with the order link. The integration reads the `cookie:` line.

The integration exchanges the cookie for a short access token on each poll. It does not store the token.

## Automation

```yaml
automation:
  - alias: XTEINK order changed
    trigger:
      - platform: event
        event_type: xteink_tracker_order_changed
    action:
      - service: notify.mobile_app_phone
        data:
          title: "XTEINK {{ trigger.event.data.order }}"
          message: >-
            {{ trigger.event.data.current.status }}
            {% if trigger.event.data.current.tracking_number %}
            · {{ trigger.event.data.current.carrier or '' }}
            {{ trigger.event.data.current.tracking_number }}
            {% endif %}
```

The event carries `order`, `changes`, `current`, and `previous`.

## History and time zones

XTEINK returns times in UTC. The timestamp sensors show them in the Home Assistant time zone. Event attributes carry both values: `at` (UTC) and `at_local`.

The integration keeps every tracking event it sees, across restarts, in `/config/.storage/xteink_tracker.<order>`. The store keeps up to 500 events. `sensor.xteink_order_tracking_events` exposes the full list as an attribute.

## Behavior

- Poll interval: 30 minutes.
- Only order status fields are stored: name, status, carrier, tracking number, tracking URL, estimate, last event.
- The session cookie lives in the Home Assistant config entry. Home Assistant stores config entries in `/config/.storage/core.config_entries` without encryption. Restrict access to that directory.
- If XTEINK signs the account out, the integration starts a reauthentication flow and asks for a fresh cookie.

## Requirements

Home Assistant 2025.1 or later. Brand icons need 2026.3 or later.
