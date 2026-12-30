"""Config flow for the Yettel integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    YettelAuthError,
    YettelClient,
    YettelConnectionError,
    YettelOtpRequired,
)
from .const import (
    CONF_ALLOWANCE_NAME,
    CONF_SCAN_INTERVAL,
    DEFAULT_ALLOWANCE_NAME,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): TextSelector(TextSelectorConfig()),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


def _options_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_ALLOWANCE_NAME,
                default=defaults.get(CONF_ALLOWANCE_NAME, DEFAULT_ALLOWANCE_NAME),
            ): TextSelector(TextSelectorConfig()),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL_HOURS,
                    max=MAX_SCAN_INTERVAL_HOURS,
                    step=0.5,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="h",
                )
            ),
        }
    )


async def _validate_login(hass, username: str, password: str) -> None:
    session = async_create_clientsession(hass)
    client = YettelClient(session, username, password)
    await client.async_login()


class YettelConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Yettel."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            await self.async_set_unique_id(username.casefold())
            self._abort_if_unique_id_configured()
            try:
                await _validate_login(self.hass, username, password)
            except YettelOtpRequired:
                errors["base"] = "otp_required"
            except YettelAuthError:
                errors["base"] = "invalid_auth"
            except YettelConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=username,
                    data={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                    },
                    options={
                        CONF_ALLOWANCE_NAME: DEFAULT_ALLOWANCE_NAME,
                        CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL_HOURS,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_SCHEMA,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new password."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        if user_input is not None:
            username = reauth_entry.data[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            try:
                await _validate_login(self.hass, username, password)
            except YettelOtpRequired:
                errors["base"] = "otp_required"
            except YettelAuthError:
                errors["base"] = "invalid_auth"
            except YettelConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_PASSWORD: password},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> YettelOptionsFlow:
        """Return the options flow."""
        return YettelOptionsFlow()


class YettelOptionsFlow(OptionsFlowWithReload):
    """Handle Yettel options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage allowance name and polling interval."""
        if user_input is not None:
            user_input[CONF_ALLOWANCE_NAME] = str(
                user_input.get(CONF_ALLOWANCE_NAME, DEFAULT_ALLOWANCE_NAME)
            ).strip() or DEFAULT_ALLOWANCE_NAME
            hours = float(user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS))
            user_input[CONF_SCAN_INTERVAL] = min(
                MAX_SCAN_INTERVAL_HOURS, max(MIN_SCAN_INTERVAL_HOURS, hours)
            )
            return self.async_create_entry(data=user_input)

        current = {
            CONF_ALLOWANCE_NAME: self.config_entry.options.get(
                CONF_ALLOWANCE_NAME, DEFAULT_ALLOWANCE_NAME
            ),
            CONF_SCAN_INTERVAL: self.config_entry.options.get(
                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_HOURS
            ),
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _options_schema(current), current
            ),
        )
