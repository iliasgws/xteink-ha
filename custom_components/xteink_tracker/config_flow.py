"""Config flow for the XTEINK Order Tracker integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    XteinkAuthError,
    XteinkError,
    XteinkOrderError,
    fetch_order,
    parse_cookie_input,
    parse_order_id,
)
from .const import (
    CONF_COOKIE,
    CONF_ORDER,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

COOKIE_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, multiline=True)
)


class XteinkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the setup and reauthentication flows."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the order link and the browser session cookie."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                order_id = parse_order_id(user_input[CONF_ORDER])
                jar = parse_cookie_input(user_input[CONF_COOKIE])
                if "_shopify_essential" not in jar:
                    raise XteinkAuthError("The cookie is missing the shop session.")
                session = async_get_clientsession(self.hass)
                snapshot, jar = await fetch_order(session, jar, order_id)
            except XteinkOrderError:
                errors["base"] = "invalid_order"
            except XteinkAuthError:
                errors["base"] = "invalid_auth"
            except XteinkError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(order_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=snapshot.name,
                    data={CONF_ORDER: order_id, CONF_COOKIE: jar},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ORDER): str,
                    vol.Required(CONF_COOKIE): COOKIE_SELECTOR,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Start reauthentication for an expired session."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a fresh cookie."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        errors: dict[str, str] = {}
        if entry is not None and user_input is not None:
            try:
                jar = parse_cookie_input(user_input[CONF_COOKIE])
                if "_shopify_essential" not in jar:
                    raise XteinkAuthError("The cookie is missing the shop session.")
                session = async_get_clientsession(self.hass)
                _, jar = await fetch_order(session, jar, entry.data[CONF_ORDER])
            except XteinkAuthError:
                errors["base"] = "invalid_auth"
            except XteinkError:
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={**entry.data, CONF_COOKIE: jar},
                )
                await self.async_set_unique_id(entry.data[CONF_ORDER])
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_COOKIE): COOKIE_SELECTOR}),
            errors=errors,
        )


    @staticmethod
    def async_get_options_flow(config_entry) -> "XteinkOptionsFlow":
        """Return the options flow."""
        return XteinkOptionsFlow()


class XteinkOptionsFlow(OptionsFlow):
    """Configure the polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set the refresh interval in minutes."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    )
                }
            ),
        )
