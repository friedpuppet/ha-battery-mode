"""Constants for Battery Mode."""

from typing import Final

DOMAIN: Final = "battery_mode"

# Config entry data
CONF_DEVICE: Final = "device_id"  # the ha-solarman device of the Deye inverter
CONF_SOC_ENTITY: Final = "soc_entity"  # battery charge, %
CONF_CURRENT_ENTITY: Final = "current_entity"  # battery current, A, negative while charging (Deye's sign)
CONF_POWER_ENTITY: Final = "power_entity"  # battery power, W, negative while charging
CONF_GRID_ENTITY: Final = "grid_entity"  # binary_sensor, on while the flat runs from the grid

# Options
CONF_RESERVE: Final = "reserve"  # %, kept in the day in the night mode
CONF_NIGHT_START: Final = "night_start"  # "HH:MM"
CONF_NIGHT_END: Final = "night_end"
CONF_NORMAL_POWER: Final = "normal_power"  # W, grid charging in the Максимум mode
CONF_FAST_POWER: Final = "fast_power"  # W, night / charge now / training charge
CONF_PEAK_LIMIT: Final = "peak_limit"  # W, Deye grid peak shaving
CONF_FLOOR: Final = "floor"  # %, training: discharge down to this
CONF_FULL_SOC: Final = "full_soc"  # %, "full" = at least this ...
CONF_FULL_CURRENT: Final = "full_current"  # A, ... with the charge current at most this ...
CONF_FULL_MINUTES: Final = "full_minutes"  # ... for this long

DEFAULTS: Final = {
    CONF_RESERVE: 30,
    CONF_NIGHT_START: "23:00",
    CONF_NIGHT_END: "07:00",
    CONF_NORMAL_POWER: 2000,  # ≈ 39 A
    CONF_FAST_POWER: 3000,  # ≈ 59 A
    CONF_PEAK_LIMIT: 5000,
    CONF_FLOOR: 5,
    CONF_FULL_SOC: 99,  # Deye sits at 99 % on float for days
    CONF_FULL_CURRENT: 5,
    CONF_FULL_MINUTES: 10,
}

# Modes the user picks
MODE_MAX: Final = "max"
MODE_NIGHT: Final = "night"
MODE_TRAINING: Final = "training"
MODES: Final = (MODE_MAX, MODE_NIGHT, MODE_TRAINING)

# Profiles the inverter can be in (the "actual mode" sensor)
PROFILE_MAX: Final = "max"
PROFILE_NIGHT: Final = "night"
PROFILE_CHARGE_NOW: Final = "charge_now"
PROFILE_TRAINING_DRAIN: Final = "training_drain"
PROFILE_TRAINING_CHARGE: Final = "training_charge"
ACTUAL_MANUAL: Final = "manual"
ACTUAL_UNKNOWN: Final = "unknown"
ACTUAL_STATES: Final = (
    PROFILE_MAX,
    PROFILE_NIGHT,
    PROFILE_CHARGE_NOW,
    PROFILE_TRAINING_DRAIN,
    PROFILE_TRAINING_CHARGE,
    ACTUAL_MANUAL,
    ACTUAL_UNKNOWN,
)

# Training phases
PHASE_IDLE: Final = "idle"
PHASE_DRAIN: Final = "drain"
PHASE_CHARGE: Final = "charge"
PHASE_DONE: Final = "done"
PHASE_ABORTED: Final = "aborted"
PHASES: Final = (PHASE_IDLE, PHASE_DRAIN, PHASE_CHARGE, PHASE_DONE, PHASE_ABORTED)

# Training: the drain is over when Deye stops discharging this close to the floor
STALL_POWER: Final = 50  # W
STALL_MINUTES: Final = 5
# The original shutdown SOC comes back once the battery is this far above it
RESTORE_SHUTDOWN_MARGIN: Final = 5  # %

# Deye limits the charge current on the battery side; a power is turned into a current once, at the
# nominal voltage (16S LFP), so a voltage change doesn't cost a register write. Near full (~55 V) the
# real power is ~7 % above the set one.
NOMINAL_VOLTAGE: Final = 51.2  # V
# The dashboard picks them from a list: powers in 500 W steps, the reserve in 10 % steps
POWER_MIN: Final = 500  # W
POWER_MAX: Final = 6000  # W, the inverter's rating
POWER_STEP: Final = 500  # W
RESERVE_MIN: Final = 10  # %
RESERVE_MAX: Final = 100  # %
RESERVE_STEP: Final = 10  # %
# Options before 0.2.0 (minor version 1) held currents
OLD_NORMAL_CURRENT: Final = "normal_current"
OLD_FAST_CURRENT: Final = "fast_current"

# A finished training shows as done / aborted this long, then as idle (the result stays in the attributes)
TRAINING_SHOW_HOURS: Final = 12

SLOT_POWER: Final = 6000  # W, max battery power in every TOU slot
CLOCK_MAX_DRIFT: Final = 60  # s

STORAGE_VERSION: Final = 1


def power_to_current(power: float) -> int:
    """W → A at the nominal battery voltage, whole amperes (Deye's unit)."""
    return round(power / NOMINAL_VOLTAGE)


def snap(value: float, step: int, minimum: int, maximum: int) -> int:
    """Round to the nearest step, within the range (options from before the lists)."""
    return int(min(maximum, max(minimum, round(value / step) * step)))


def snap_power(power: float) -> int:
    return snap(power, POWER_STEP, POWER_MIN, POWER_MAX)


def snap_reserve(reserve: float) -> int:
    return snap(reserve, RESERVE_STEP, RESERVE_MIN, RESERVE_MAX)


def current_to_power(current: float) -> int:
    """A → W on the power list (the 1.1 migration)."""
    return snap_power(current * NOMINAL_VOLTAGE)
