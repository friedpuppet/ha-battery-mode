"""Charge powers and the day reserve as lists, the option migrations, how long a finished training shows."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.battery_mode.const import DEFAULTS, DOMAIN, current_to_power, power_to_current, snap_reserve
from custom_components.battery_mode.registers import REG_GRID_CHARGE_CURRENT, REG_MAX_CHARGE_CURRENT, REG_SLOT_SOC

from .conftest import ACTUAL, APPLY, GRID, TRAINING, FakeDeye, make_entry, set_battery, setup_entry
from .test_modes import press, select

NORMAL = "select.deye_battery_mode_charging_power"
FAST = "select.deye_battery_mode_fast_charging_power"
RESERVE = "select.deye_battery_mode_day_reserve"


async def choose(hass: HomeAssistant, entity_id: str, option: str) -> None:
    await hass.services.async_call("select", "select_option", {"entity_id": entity_id, "option": option}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)


def test_conversion() -> None:
    assert power_to_current(2000) == 39
    assert power_to_current(3000) == 59
    assert power_to_current(2500) == 49
    assert current_to_power(40) == 2000
    assert current_to_power(60) == 3000
    assert current_to_power(5) == 500  # not below the list
    assert snap_reserve(35) == 40 and snap_reserve(5) == 10


def entry_with(options: dict[str, Any], minor_version: int) -> MockConfigEntry:
    base = make_entry()
    return MockConfigEntry(
        domain=DOMAIN,
        title=base.title,
        unique_id=base.unique_id,
        data=dict(base.data),
        options=options,
        version=1,
        minor_version=minor_version,
    )


async def test_lists(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass, entry_with(dict(DEFAULTS), 3))
    state = hass.states.get(NORMAL)
    assert state.state == "2000 W"
    assert state.attributes["options"] == [f"{w} W" for w in range(500, 6001, 500)]
    assert state.attributes["current"] == 39
    assert hass.states.get(FAST).state == "3000 W"
    state = hass.states.get(RESERVE)
    assert state.state == "30 %"
    assert state.attributes["options"] == [f"{p} %" for p in range(10, 101, 10)]


async def test_fast_power_writes_the_current(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    entry = await setup_entry(hass)
    await select(hass, "night")
    assert deye.registers[REG_GRID_CHARGE_CURRENT] == 59
    await choose(hass, FAST, "2500 W")
    assert entry.options["fast_power"] == 2500
    assert deye.registers[REG_GRID_CHARGE_CURRENT] == 49
    assert deye.registers[REG_MAX_CHARGE_CURRENT] == 49
    state = hass.states.get(FAST)
    assert state.state == "2500 W" and state.attributes["current"] == 49
    assert hass.states.get(ACTUAL).state == "night"


async def test_normal_power_in_night_mode_writes_nothing(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    await select(hass, "night")
    deye.writes.clear()
    await choose(hass, NORMAL, "1500 W")
    assert deye.written() == set()  # Максимум's current isn't in the night profile


async def test_reserve_writes_day_slots(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    await select(hass, "night")
    await choose(hass, RESERVE, "50 %")
    assert [deye.registers[REG_SLOT_SOC + i] for i in range(6)] == [100, 50, 50, 50, 50, 100]


async def test_rejected_current_is_reported(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    await setup_entry(hass)
    await press(hass, APPLY)
    deye.reject = {REG_GRID_CHARGE_CURRENT: {98}}
    await choose(hass, NORMAL, "5000 W")
    state = hass.states.get(ACTUAL)
    assert state.state == "manual"
    assert "grid_charge_current" in state.attributes["error"]


async def test_migration_from_currents(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    old = {k: v for k, v in DEFAULTS.items() if k not in ("normal_power", "fast_power")}
    entry = entry_with({**old, "normal_current": 40.0, "fast_current": 60.0, "reserve": 35.0}, 1)
    await setup_entry(hass, entry)
    assert entry.minor_version == 3
    assert entry.options["normal_power"] == 2000 and entry.options["fast_power"] == 3000
    assert entry.options["reserve"] == 40
    assert "normal_current" not in entry.options


async def test_migration_from_fine_powers(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    entry = entry_with({**DEFAULTS, "normal_power": 2050, "fast_power": 3050, "reserve": 30.0}, 2)
    await setup_entry(hass, entry)
    assert entry.minor_version == 3
    assert (entry.options["normal_power"], entry.options["fast_power"], entry.options["reserve"]) == (2000, 3000, 30)
    assert hass.states.get(FAST).state == "3000 W"
    assert hass.states.get(RESERVE).state == "30 %"


async def test_options_flow_snaps_to_the_lists(hass: HomeAssistant, deye: FakeDeye) -> None:
    set_battery(hass, 99)
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    data = {**entry.options, "fast_power": 3200, "reserve": 33}
    await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.options["fast_power"] == 3000 and entry.options["reserve"] == 30


async def test_finished_training_hides_after_12_hours(
    hass: HomeAssistant, deye: FakeDeye, freezer: FrozenDateTimeFactory
) -> None:
    set_battery(hass, 99)
    hass.states.async_set(GRID, "on")
    await setup_entry(hass)
    await select(hass, "training")
    await select(hass, "max")  # cancelled
    assert hass.states.get(TRAINING).state == "aborted"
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
