"""Charge powers and the day reserve as numbers, the 0.2.0 migration, how long a finished training shows."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.battery_mode.const import DEFAULTS, DOMAIN, current_to_power, power_to_current
from custom_components.battery_mode.registers import REG_GRID_CHARGE_CURRENT, REG_MAX_CHARGE_CURRENT, REG_SLOT_SOC

from .conftest import ACTUAL, APPLY, GRID, TRAINING, FakeDeye, make_entry, set_battery, setup_entry
from .test_modes import press, select

NORMAL = "number.deye_battery_mode_charging_power"
FAST = "number.deye_battery_mode_fast_charging_power"
RESERVE = "number.deye_battery_mode_day_reserve"


async def set_number(hass: HomeAssistant, entity_id: str, value: float) -> None:
    await hass.services.async_call("number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)


def test_conversion() -> None:
    assert power_to_current(2050) == 40
    assert power_to_current(3050) == 60
    assert power_to_current(2000) == 39
    assert current_to_power(40) == 2050
    assert current_to_power(60) == 3050


async def test_numbers_show_options(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    state = hass.states.get(NORMAL)
    assert float(state.state) == 2050
    assert state.attributes["current"] == 40
    assert state.attributes["unit_of_measurement"] == "W"
    assert float(hass.states.get(FAST).state) == 3050
    assert float(hass.states.get(RESERVE).state) == 30


async def test_fast_power_writes_the_current(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    entry = await setup_entry(hass)
    await select(hass, "night")
    assert deye.registers[REG_GRID_CHARGE_CURRENT] == 60
    await set_number(hass, FAST, 2000)
    assert entry.options["fast_power"] == 2000
    assert deye.registers[REG_GRID_CHARGE_CURRENT] == 39
    assert deye.registers[REG_MAX_CHARGE_CURRENT] == 39
    state = hass.states.get(FAST)
    assert float(state.state) == 2000 and state.attributes["current"] == 39
    assert hass.states.get(ACTUAL).state == "night"


async def test_normal_power_in_night_mode_writes_nothing(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    await select(hass, "night")
    deye.writes.clear()
    await set_number(hass, NORMAL, 1500)
    assert deye.written() == set()  # Максимум's current isn't in the night profile


async def test_reserve_writes_day_slots(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    await select(hass, "night")
    await set_number(hass, RESERVE, 45)
    assert [deye.registers[REG_SLOT_SOC + i] for i in range(6)] == [100, 45, 45, 45, 45, 100]


async def test_rejected_current_is_reported(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    await press(hass, APPLY)
    deye.reject = {REG_GRID_CHARGE_CURRENT: {98}}
    await set_number(hass, NORMAL, 5000)
    state = hass.states.get(ACTUAL)
    assert state.state == "manual"
    assert "grid_charge_current" in state.attributes["error"]


async def test_migration_from_currents_writes_nothing(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    old = {k: v for k, v in DEFAULTS.items() if k not in ("normal_power", "fast_power")}
    entry = make_entry()
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=entry.title,
        unique_id=entry.unique_id,
        data=dict(entry.data),
        options={**old, "normal_current": 40.0, "fast_current": 60.0},
        version=1,
        minor_version=1,
    )
    await setup_entry(hass, entry)
    await select(hass, "night")
    assert entry.minor_version == 2
    assert entry.options["normal_power"] == 2050 and entry.options["fast_power"] == 3050
    assert "normal_current" not in entry.options
    assert deye.registers[REG_GRID_CHARGE_CURRENT] == 60


async def test_finished_training_hides_after_12_hours(
    hass: HomeAssistant, deye: FakeDeye, freezer: FrozenDateTimeFactory
) -> None:
    set_battery(hass, 99)
    hass.states.async_set(GRID, "on")
    await setup_entry(hass)
    await select(hass, "training")
    await select(hass, "max")  # cancelled
    state = hass.states.get(TRAINING)
    assert state.state == "aborted"
    freezer.tick(timedelta(hours=11, minutes=59))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(TRAINING).state == "aborted"
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get(TRAINING)
    assert state.state == "idle"
    assert state.attributes["reason"] == "cancelled"  # the last result stays


async def test_old_finished_training_is_idle_after_restart(
    hass: HomeAssistant, deye: FakeDeye, hass_storage: dict[str, Any]
) -> None:
    set_battery(hass, 99)
    entry = make_entry()
    finished = (dt_util.utcnow() - timedelta(hours=13)).isoformat()
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {"mode": "max", "training": {"phase": "done", "finished": finished, "charged_kwh": 15.8}},
    }
    await setup_entry(hass, entry)
    state = hass.states.get(TRAINING)
    assert state.state == "idle"
    assert state.attributes["charged_kwh"] == 15.8
