"""Additive Holt forecast with a damped slope and fixed, reproducible smoothing."""
from dataclasses import dataclass
import hashlib
import json
from datetime import timedelta

from core.errors import DomainError

LEVEL_SMOOTHING = 0.48
TREND_SMOOTHING = 0.28
DAMPING = 0.90


@dataclass(frozen=True)
class TrendFit:
    level: float
    trend: float
    mae: float

    def ahead(self, steps):
        adjustment = sum(DAMPING ** step for step in range(1, steps + 1)) * self.trend
        return round(max(0, min(350, self.level + adjustment)), 3)


def fit(rows, through):
    days = [row["gauge_day"] for row in rows]
    if len(days) < 7 or days[-1] != through:
        raise DomainError(409, "At least seven daily gauges ending on the selected date are required")
    if any(right - left != timedelta(days=1) for left, right in zip(days, days[1:])):
        raise DomainError(409, "Missing a daily gauge in the selected training window")
    values = [float(row["salinity_kg_m3"]) for row in rows]
    level = values[0]
    trend = values[1] - values[0]
    errors = []
    for value in values[1:]:
        prediction = level + DAMPING * trend
        new_level = LEVEL_SMOOTHING * value + (1 - LEVEL_SMOOTHING) * prediction
        trend = TREND_SMOOTHING * (new_level - level) + (1 - TREND_SMOOTHING) * DAMPING * trend
        level = new_level
        errors.append(abs(value - prediction))
    return TrendFit(level, trend, round(sum(errors) / len(errors), 4))


def fingerprint(rows):
    samples = [(row["gauge_day"].isoformat(), str(row["salinity_kg_m3"]), row["retained_sample"])
               for row in rows]
    return hashlib.sha256(json.dumps(samples, separators=(",", ":")).encode()).hexdigest()
