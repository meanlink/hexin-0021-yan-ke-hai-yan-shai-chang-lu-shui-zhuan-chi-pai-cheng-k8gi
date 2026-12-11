from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.ponds import lock_ponds


class GaugeForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    gauge_day: date
    salinity_kg_m3: float = Field(ge=0, le=350, multiple_of=0.001)
    retained_sample: str = Field(min_length=3, max_length=60)


def record(conn, code, form, actor):
    lock_ponds(conn, [code])
    if form.gauge_day > date.today():
        raise DomainError(409, "A retained salinity sample cannot be dated in the future")
    return conn.execute(
        """INSERT INTO brine_gauges (pond_code,gauge_day,salinity_kg_m3,retained_sample,recorded_by)
           VALUES (%s,%s,%s,%s,%s) RETURNING *""",
        (code, form.gauge_day, form.salinity_kg_m3, form.retained_sample, actor),
    ).fetchone()


def history(conn, code, through, limit):
    return list(reversed(conn.execute(
        """SELECT * FROM brine_gauges WHERE pond_code=%s AND gauge_day <= %s
           ORDER BY gauge_day DESC LIMIT %s""",
        (code, through, limit),
    ).fetchall()))


def required_gauge(conn, code, day):
    row = conn.execute(
        "SELECT * FROM brine_gauges WHERE pond_code=%s AND gauge_day=%s",
        (code, day),
    ).fetchone()
    if row is None:
        raise DomainError(409, f"Day-of retained sample is required for {code}")
    return row
