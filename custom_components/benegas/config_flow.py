"""Config- und Options-Flow für Benegas."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_SCAN_INTERVAL
from homeassistant.core import callback

from .api import (
    BenegasAuthError,
    BenegasClient,
    BenegasError,
    BenegasParseError,
    dump_pages,
)
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN, MAX_SCAN_INTERVAL, MIN_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


class BenegasConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_EMAIL].strip().lower())
            self._abort_if_unique_id_configured()

            # Kurzlebige eigene Session nur für den Test-Login (wird sauber geschlossen)
            try:
                async with aiohttp.ClientSession(
                    cookie_jar=aiohttp.CookieJar(quote_cookie=False)
                ) as session:
                    await BenegasClient(
                        session, user_input[CONF_EMAIL], user_input[CONF_PASSWORD]
                    ).async_fetch()
            except BenegasAuthError:
                errors["base"] = "invalid_auth"
            except BenegasParseError as err:
                errors["base"] = "no_tank"
                path = self.hass.config.path("benegas_debug.html")
                await self.hass.async_add_executor_job(dump_pages, path, err.pages)
                _LOGGER.warning(
                    "Benegas: keine Tankdaten gefunden, Antworten gespeichert in %s (%s)",
                    path,
                    ", ".join(f"{s} HTTP {c} {u}" for s, c, u, _ in err.pages),
                )
            except BenegasError as err:
                _LOGGER.warning("Benegas: %s", err)
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title=user_input[CONF_EMAIL], data=user_input)

        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> BenegasOptionsFlow:
        return BenegasOptionsFlow()


class BenegasOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                    vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
