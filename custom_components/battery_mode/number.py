"""Charge powers and the day reserve on the dashboard: each is an entry option, written at once."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_FAST_POWER,
    CONF_NORMAL_POWER,
    CONF_RESERVE,
    POWER_MAX,
    POWER_MIN,
    POWER_STEP,
    power_to_current,
)
from .entity import BatteryModeEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities(
        [
            ChargePowerNumber(entry, CONF_NORMAL_POWER),
            ChargePowerNumber(entry, CONF_FAST_POWER),
            ReserveNumber(entry),
        ]
    )


class OptionNumber(BatteryModeEntity, NumberEntity):
    """An entry option; the entry's update listener writes the new profile."""

    _attr_mode = NumberMode.BOX

    def __init__(self, entry, key: str) -> None:
        super().__init__(entry, key)
        self._entry = entry
        self._key = key

    @property
    def native_value(self) -> float:
        return float(self.controller.option(self._key))

    async def async_set_native_value(self, value: float) -> None:
        if value == self.native_value:
            return
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, self._key: value})


class ChargePowerNumber(OptionNumber):
    _attr_device_class = NumberDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_native_min_value = POWER_MIN
    _attr_native_max_value = POWER_MAX
    _attr_native_step = POWER_STEP

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"current": power_to_current(self.native_value)}


class ReserveNumber(OptionNumber):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_min_value = 5
    _attr_native_max_value = 100
    _attr_native_step = 1

    def __init__(self, entry) -> None:
        super().__init__(entry, CONF_RESERVE)
