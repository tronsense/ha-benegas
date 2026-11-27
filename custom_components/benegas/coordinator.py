"""DataUpdateCoordinator für Benegas."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BenegasClient, BenegasError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class BenegasCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Liefert das current_tank-Objekt."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: BenegasClient) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.client.async_fetch()
        except BenegasError as err:
            raise UpdateFailed(str(err)) from err

        tank = data.get("current_tank")
        if not isinstance(tank, dict):
            raise UpdateFailed("current_tank fehlt in location-data")
        return tank
