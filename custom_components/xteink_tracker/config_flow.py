"""Config flow for the XTEINK Order Tracker integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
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
    parse_order_hash,
)
from .const import CONF_COOKIE, CONF_ORDER, DOMAIN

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
                order_hash = parse_order_hash(user_input[CONF_ORDER])
                jar = parse_cookie_input(user_input[CONF_COOKIE])
                if "_shopify_essential" not in jar:
                    raise XteinkAuthError("The cookie is missing the shop session.")
                session = async_get_clientsession(self.hass)
                snapshot, jar = await fetch_order(session, jar, order_hash)
            except XteinkOrderError:
                errors["base"] = "invalid_order"
            except XteinkAuthError:
                errors["base"] = "invalid_auth"
            except XteinkError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(order_hash)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=snapshot.name,
                    data={CONF_ORDER: order_hash, CONF_COOKIE: jar},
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
