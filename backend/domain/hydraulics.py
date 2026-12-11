"""Accounting units for volume and approximate dissolved salt mass."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from core.errors import DomainError

PRECISION = Decimal("0.001")


@dataclass(frozen=True)
class Balances:
    source_m3: Decimal
    receiver_m3: Decimal
    blended_kg_m3: Decimal


def blend(source, receiver, movement, source_salinity, receiver_salinity):
    if movement > source["volume_m3"]:
        raise DomainError(409, "Movement exceeds brine available in the concentrator")
    incoming_volume = receiver["volume_m3"] + movement
    if incoming_volume > receiver["capacity_m3"]:
        raise DomainError(409, "Movement would overflow the receiver's surveyed capacity")
    if source_salinity < source["salinity_limit_kg_m3"]:
        raise DomainError(409, "Day-of concentrator salinity has not reached the dispatch minimum")
    salt_mass = receiver_salinity * receiver["volume_m3"] + source_salinity * movement
    strength = salt_mass / incoming_volume
    if strength > receiver["salinity_limit_kg_m3"]:
        raise DomainError(409, "The receiver's maximum blend salinity would be exceeded")
    return Balances(
        source["volume_m3"] - movement,
        incoming_volume,
        strength.quantize(PRECISION, rounding=ROUND_HALF_UP),
    )
