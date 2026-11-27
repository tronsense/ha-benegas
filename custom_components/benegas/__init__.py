"""Benegas Gastank-Integration."""

from __future__ import annotations

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import BenegasClient
from .coordinator import BenegasCoordinator

PLATFORMS = [Platform.SENSOR]

type BenegasConfigEntry = ConfigEntry[BenegasCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: BenegasConfigEntry) -> bool:
    # Eigene Session mit eigenem Cookie-Jar (nicht die geteilte HA-Session)
    session = async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar(quote_cookie=False))
    client = BenegasClient(session, entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])

    coordinator = BenegasCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BenegasConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: BenegasConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
