"""Kunshan Water billing integration."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Account, WaterApi, WaterApiError, WaterAuthError, WaterNoAccountsError

DOMAIN = "kswater"
CONF_OPENID = "openid"
PLATFORMS = [Platform.SENSOR]
_LOGGER = logging.getLogger(__name__)


class WaterCoordinator(DataUpdateCoordinator[dict[str, Account]]):
    """Poll billing for the accounts found during setup."""

    def __init__(self, hass, entry, api, accounts):
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(hours=6),
            always_update=False,
        )
        self.api = api
        self.accounts = accounts

    async def _async_update_data(self) -> dict[str, Account]:
        try:
            return {
                account: await self.api.async_account(account)
                for account in self.accounts
            }
        except WaterAuthError as error:
            raise ConfigEntryAuthFailed(str(error)) from error
        except WaterApiError as error:
            raise UpdateFailed(str(error)) from error


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    api = WaterApi(async_get_clientsession(hass), entry.data[CONF_OPENID])
    try:
        accounts = await api.async_accounts()
    except (WaterAuthError, WaterNoAccountsError) as error:
        raise ConfigEntryAuthFailed(str(error)) from error
    except WaterApiError as error:
        raise ConfigEntryNotReady(str(error)) from error

    coordinator = WaterCoordinator(hass, entry, api, accounts)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
