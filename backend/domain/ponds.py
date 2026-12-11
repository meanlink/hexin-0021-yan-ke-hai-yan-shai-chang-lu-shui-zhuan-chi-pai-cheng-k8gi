from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.errors import DomainError


class PondRegistration(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,19}$")
    bank: str = Field(min_length=2, max_length=60)
    duty: Literal["concentrator", "receiver"]
    capacity_m3: float = Field(gt=0, le=900000, multiple_of=0.001)
    volume_m3: float = Field(ge=0, le=900000, multiple_of=0.001)
    opening_salinity_kg_m3: float = Field(ge=0, le=350, multiple_of=0.001)
    salinity_limit_kg_m3: float = Field(ge=0, le=350, multiple_of=0.001)

    @model_validator(mode="after")
    def fits_initial_capacity(self):
        if self.volume_m3 > self.capacity_m3:
            raise ValueError("Opening volume exceeds surveyed pond capacity")
        return self


def register(conn, form):
    return conn.execute(
        """INSERT INTO brine_ponds
           (code,bank,duty,capacity_m3,volume_m3,opening_salinity_kg_m3,salinity_limit_kg_m3)
           VALUES (%(code)s,%(bank)s,%(duty)s,%(capacity_m3)s,%(volume_m3)s,
                   %(opening_salinity_kg_m3)s,%(salinity_limit_kg_m3)s)
           RETURNING *""",
        form.model_dump(),
    ).fetchone()


def pond(conn, code):
    row = conn.execute("SELECT * FROM brine_ponds WHERE code=%s", (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Brine pond not found")
    return row


def lock_ponds(conn, codes):
    rows = conn.execute(
        "SELECT * FROM brine_ponds WHERE code=ANY(%s) ORDER BY code FOR UPDATE",
        (sorted(set(codes)),),
    ).fetchall()
    if len(rows) != len(set(codes)):
        raise DomainError(404, "Brine pond not found")
    return {row["code"]: row for row in rows}
