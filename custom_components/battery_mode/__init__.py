"""Battery Mode: battery usage and charging modes for a Deye hybrid inverter."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import (
    CONF_FAST_POWER,
    CONF_NORMAL_POWER,
    OLD_FAST_CURRENT,
    OLD_NORMAL_CURRENT,
    current_to_power,
)
from .controller import Controller

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BUTTON, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

type BatteryModeConfigEntry = ConfigEntry[Controller]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.1 → 1.2: the charge currents (A) become charge powers (W) at the nominal voltage."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        options = dict(entry.options)
        for old, new in ((OLD_NORMAL_CURRENT, CONF_NORMAL_POWER), (OLD_FAST_CURRENT, CONF_FAST_POWER)):
            if old in options:
                options[new] = current_to_power(options.pop(old))
        _LOGGER.info("Migrated the charge currents to powers: %s", options)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BatteryModeConfigEntry) -> bool:
    controller = Controller(hass, entry)
    await controller.async_start()
    entry.runtime_data = controller
    entry.async_on_unload(controller.async_stop)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: BatteryModeConfigEntry) -> None:
    """New options change the profile: write it (no reload, the controller reads options live)."""
    await entry.runtime_data.async_apply()


async def async_unload_entry(hass: HomeAssistant, entry: BatteryModeConfigEntry) -> bool:
    await entry.runtime_data.async_flush()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
