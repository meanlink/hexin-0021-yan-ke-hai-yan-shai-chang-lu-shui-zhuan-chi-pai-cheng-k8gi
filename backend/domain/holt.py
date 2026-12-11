"""Additive Holt forecast with a damped slope and fixed, reproducible smoothing.

The two sampling shifts leave a period-2 label signature on static ponds:
consecutive bottles alternate between the two shifts' readings (for example
197.8 / 201.8 around a rechecked 199.8).  When that signature is strong enough
to be recognised, consecutive bottles are paired across shifts and the Holt
fit runs on the trailing pair means (a daily-aligned, shift-balanced series).
The raw Holt mechanics and coefficients are unchanged; series without the
alternating-shift signature are forecast exactly as before.
"""
from dataclasses import dataclass
import hashlib
import json
import statistics
from datetime import timedelta

from core.errors import DomainError

LEVEL_SMOOTHING = 0.48
TREND_SMOOTHING = 0.28
DAMPING = 0.90

# A recognised two-shift swing must be at least this large (kg/m^3, half
# amplitude of the parity-group mean difference) and alternate sign.
MIN_SHIFT_AMPLITUDE = 0.25
MIN_ALTERNATION_FLIP_RATIO = 0.80
MAX_PARITY_SPREAD_RATIO = 0.25


@dataclass(frozen=True)
class TrendFit:
    level: float
    trend: float
    mae: float
    reconciled: bool = False
    shift_amplitude: float = 0.0

    def ahead(self, steps):
        adjustment = sum(DAMPING ** step for step in range(1, steps + 1)) * self.trend
        return round(max(0, min(350, self.level + adjustment)), 3)


def _holt_values(values):
    """Run the documented damped Holt recursion on a daily-aligned value list."""
    level = values[0]
    trend = values[1] - values[0]
    errors = []
    for value in values[1:]:
        prediction = level + DAMPING * trend
        new_level = LEVEL_SMOOTHING * value + (1 - LEVEL_SMOOTHING) * prediction
        trend = TREND_SMOOTHING * (new_level - level) + (1 - TREND_SMOOTHING) * DAMPING * trend
        level = new_level
        errors.append(abs(value - prediction))
    mae = round(sum(errors) / len(errors), 4) if errors else 0.0
    return level, trend, mae


def detect_shift_alternation(values):
    """Detect the daily two-shift (period-2) sampling signature.

    Returns ``(detected, half_amplitude)`` where half amplitude is the
    per-shift deviation around the shift-balanced concentration.  The test is
    phase independent: swapping which shift sampled first only swaps the two
    parity groups.
    """
    n = len(values)
    if n < 8:
        return False, 0.0
    deltas = [values[i + 1] - values[i] for i in range(n - 1)]
    even = deltas[0::2]
    odd = deltas[1::2]
    if len(even) < 3 or len(odd) < 2:
        return False, 0.0
    mean_even = statistics.fmean(even)
    mean_odd = statistics.fmean(odd)
    # Pure +/-s alternation makes the parity means differ by 4s.
    amplitude = abs(mean_even - mean_odd) / 4.0
    if amplitude < MIN_SHIFT_AMPLITUDE:
        return False, round(amplitude, 4)
    spread = max(statistics.pstdev(even), statistics.pstdev(odd))
    if spread > MAX_PARITY_SPREAD_RATIO * amplitude + 1e-9:
        return False, round(amplitude, 4)
    flips = sum(1 for i in range(len(deltas) - 1) if deltas[i] * deltas[i + 1] < 0)
    if flips < MIN_ALTERNATION_FLIP_RATIO * (len(deltas) - 1):
        return False, round(amplitude, 4)
    return True, round(amplitude, 4)


def shift_reconciled(values):
    """Trailing adjacent-pair means: one shift-balanced value per day from
    the second bottle onward (same daily alignment and end date)."""
    return [(values[i - 1] + values[i]) / 2.0 for i in range(1, len(values))]


def fit(rows, through):
    days = [row["gauge_day"] for row in rows]
    if len(days) < 7 or days[-1] != through:
        raise DomainError(409, "At least seven daily gauges ending on the selected date are required")
    if any(right - left != timedelta(days=1) for left, right in zip(days, days[1:])):
        raise DomainError(409, "Missing a daily gauge in the selected training window")
    values = [float(row["salinity_kg_m3"]) for row in rows]
    detected, amplitude = detect_shift_alternation(values)
    if detected:
        level, trend, mae = _holt_values(shift_reconciled(values))
        return TrendFit(level, trend, mae, reconciled=True, shift_amplitude=amplitude)
    level, trend, mae = _holt_values(values)
    return TrendFit(level, trend, mae)


def fingerprint(rows):
    samples = [(row["gauge_day"].isoformat(), str(row["salinity_kg_m3"]), row["retained_sample"])
               for row in rows]
    return hashlib.sha256(json.dumps(samples, separators=(",", ":")).encode()).hexdigest()
