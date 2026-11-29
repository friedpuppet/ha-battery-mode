"""The mode the user picks; the charge powers and the day reserve as lists for the dashboard."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    CONF_FAST_POWER,
    CONF_NORMAL_POWER,
    CONF_RESERVE,
    MODES,
    POWER_MAX,
    POWER_MIN,
    POWER_STEP,
    RESERVE_MAX,
    RESERVE_MIN,
    RESERVE_STEP,
    power_to_current,
)
from .entity import BatteryModeEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities(
        [
            ModeSelect(entry),
            PowerSelect(entry, CONF_NORMAL_POWER),
            PowerSelect(entry, CONF_FAST_POWER),
            OptionSelect(entry, CONF_RESERVE, range(RESERVE_MIN, RESERVE_MAX + 1, RESERVE_STEP), "%"),
        ]
    )


class ModeSelect(BatteryModeEntity, SelectEntity):
    _attr_options = list(MODES)

    def __init__(self, entry) -> None:
        super().__init__(entry, "mode")

    @property
    def current_option(self) -> str:
        return self.controller.mode

    async def async_select_option(self, option: str) -> None:
        await self.controller.async_set_mode(option)


class OptionSelect(BatteryModeEntity, SelectEntity):
    """An entry option picked from a list («2000 W», «30 %»); the entry's update listener writes the profile."""

    def __init__(self, entry, key: str, values: range, unit: str) -> None:
        super().__init__(entry, key)
        self._entry = entry
        self._key = key
        self._unit = unit
        self._attr_options = [self._label(v) for v in values]

    def _label(self, value: float) -> str:
        return f"{int(value)} {self._unit}"

    @property
    def value(self) -> int:
        return int(self.controller.option(self._key))

    @property
    def current_option(self) -> str | None:
        label = self._label(self.value)
        return label if label in self._attr_options else None

    async def async_select_option(self, option: str) -> None:
        value = int(option.split()[0])
        if value == self.value:
            return
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, self._key: value})


class PowerSelect(OptionSelect):
    def __init__(self, entry, key: str) -> None:
        super().__init__(entry, key, range(POWER_MIN, POWER_MAX + 1, POWER_STEP), "W")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"current": power_to_current(self.value)}
