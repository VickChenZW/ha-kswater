"""Set up and reauthenticate Kunshan Water."""

from hashlib import sha256

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import CONF_OPENID, DOMAIN
from .api import WaterApi, WaterApiError, WaterAuthError, WaterNoAccountsError


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Validate an OpenID and prevent duplicate installations."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self._async_configure("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._async_configure("reauth_confirm", user_input)

    async def _async_configure(self, step_id, user_input):
        errors = {}
        if user_input is not None:
            openid = user_input[CONF_OPENID].strip()
            if (
                not openid
                or not openid.isascii()
                or not openid.isprintable()
                or any(char.isspace() for char in openid)
            ):
                errors[CONF_OPENID] = "invalid_auth"
            else:
                api = WaterApi(async_get_clientsession(self.hass), openid)
                try:
                    await api.async_accounts()
                except WaterAuthError:
                    errors["base"] = "invalid_auth"
                except WaterNoAccountsError:
                    errors["base"] = "no_accounts"
                except WaterApiError:
                    errors["base"] = "cannot_connect"
                else:
                    unique_id = sha256(openid.encode()).hexdigest()
                    await self.async_set_unique_id(unique_id)
                    if step_id == "reauth_confirm":
                        self._abort_if_unique_id_mismatch(reason="wrong_account")
                        return self.async_update_reload_and_abort(
                            self._get_reauth_entry(), data_updates={CONF_OPENID: openid}
                        )
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="昆山水费", data={CONF_OPENID: openid}
                    )

        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_OPENID): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )
