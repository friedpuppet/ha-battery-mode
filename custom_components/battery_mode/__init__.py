"""Battery Mode: battery usage and charging modes for a Deye hybrid inverter."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import (
    CONF_FAST_POWER,
    CONF_NORMAL_POWER,
    CONF_RESERVE,
    OLD_FAST_CURRENT,
    OLD_NORMAL_CURRENT,
    current_to_power,
    snap_power,
    snap_reserve,
)
from .controller import Controller

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BUTTON, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

type BatteryModeConfigEntry = ConfigEntry[Controller]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.1 → 1.2: the charge currents (A) become charge powers (W) at the nominal voltage.
    1.2 → 1.3: powers and the day reserve move onto the dashboard lists (500 W, 10 % steps).
    """
    if entry.version > 1:
        return False
    if entry.minor_version < 3:
        options = dict(entry.options)
        for old, new in ((OLD_NORMAL_CURRENT, CONF_NORMAL_POWER), (OLD_FAST_CURRENT, CONF_FAST_POWER)):
            if old in options:
                options[new] = current_to_power(options.pop(old))
        for key in (CONF_NORMAL_POWER, CONF_FAST_POWER):
            if key in options:
                options[key] = snap_power(options[key])
        if CONF_RESERVE in options:
            options[CONF_RESERVE] = snap_reserve(options[CONF_RESERVE])
        _LOGGER.info("Migrated the options to the lists: %s", options)
        hass.config_entries.async_update_entry(entry, options=options, minor_version=3)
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
