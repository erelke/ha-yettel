"""Data update coordinator for Yettel."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import YettelAuthError, YettelClient, YettelConnectionError, YettelError
from .const import (
    CONF_ALLOWANCE_NAME,
    CONF_SCAN_INTERVAL,
    DEFAULT_ALLOWANCE_NAME,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
)

_LOGGER = logging.getLogger(__name__)


def scan_interval_hours(entry: ConfigEntry) -> float:
    """Return the configured polling interval in hours."""
    raw = entry.options.get(
        CONF_SCAN_INTERVAL,
        entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS),
    )
    try:
        hours = float(raw)
    except (TypeError, ValueError):
        hours = DEFAULT_SCAN_INTERVAL_HOURS
    return min(MAX_SCAN_INTERVAL_HOURS, max(MIN_SCAN_INTERVAL_HOURS, hours))


def allowance_name(entry: ConfigEntry) -> str:
    """Return the configured allowance name."""
    value = entry.options.get(
        CONF_ALLOWANCE_NAME,
        entry.data.get(CONF_ALLOWANCE_NAME, DEFAULT_ALLOWANCE_NAME),
    )
    name = str(value or "").strip()
    return name or DEFAULT_ALLOWANCE_NAME


class YettelCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Fetch Yettel usage on the configured interval."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: YettelClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(hours=scan_interval_hours(entry)),
        )
        self.entry = entry
        self.client = client
        self.username = entry.data[CONF_USERNAME]
        self.password = entry.data[CONF_PASSWORD]

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            return await self.client.async_fetch_usage(allowance_name(self.entry))
        except YettelAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except YettelConnectionError as err:
            raise UpdateFailed(str(err)) from err
        except YettelError as err:
            raise UpdateFailed(str(err)) from err
