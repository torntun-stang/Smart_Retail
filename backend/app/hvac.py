"""HVAC energy-saving estimate for the zone, stepped by how many tables are occupied."""

from __future__ import annotations

BASE_POWER_KW = 9.2

# (max occupied ratio, power reduction %, fan mode, estimated kW, setpoint °C)
_STEPS = [
    (0.0, 40, "Eco Low (35% Speed)", 3.6, 26.0),
    (1 / 3, 25, "Eco Moderate (55% Speed)", 5.4, 25.0),
    (2 / 3, 15, "Normal (75% Speed)", 7.1, 24.0),
    (1.0, 0, "Max Performance (95% Speed)", BASE_POWER_KW, 23.0),
]


def hvac_metrics(occupied: int, total: int) -> dict:
    ratio = occupied / total if total else 0.0
    _, reduction, fan_mode, power_kw, setpoint = next(s for s in _STEPS if ratio <= s[0] + 1e-9)

    if reduction == 0:
        text = f"Zone HVAC Power: Operating at 100% capacity ({occupied}/{total} tables occupied)"
    elif occupied == 0:
        text = f"Zone HVAC Power: Reduced by {reduction}% due to zero occupancy"
    else:
        text = f"Zone HVAC Power: Reduced by {reduction}% ({occupied}/{total} tables occupied)"

    return {
        "power_reduction_pct": reduction,
        "status_text": text,
        "fan_mode": fan_mode,
        "estimated_power_kw": power_kw,
        "base_power_kw": BASE_POWER_KW,
        "co2_saved_kg": round((total - occupied) * 4.15 + 1.2, 1),
        "temperature_setpoint_c": setpoint,
    }
