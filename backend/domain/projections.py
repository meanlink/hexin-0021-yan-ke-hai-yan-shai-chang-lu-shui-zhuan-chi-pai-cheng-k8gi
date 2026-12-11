from datetime import date, timedelta

from pydantic import BaseModel, Field

from core.errors import DomainError
from domain.gauges import history
from domain.holt import fingerprint, fit
from domain.ponds import lock_ponds


class ProjectionRequest(BaseModel):
    through_day: date
    horizon_days: int = Field(default=7, ge=1, le=14)


def projection(conn, projection_id):
    item = conn.execute("SELECT * FROM pond_projections WHERE id=%s", (projection_id,)).fetchone()
    if item is None:
        raise DomainError(404, "Pond projection not found")
    days = conn.execute(
        """SELECT transfer_day, predicted_kg_m3 FROM pond_projection_days
           WHERE projection_id=%s ORDER BY transfer_day""",
        (projection_id,),
    ).fetchall()
    item["days"] = [
        {**day, "eligible": day["predicted_kg_m3"] >= item["target_kg_m3"]} for day in days
    ]
    item["first_eligible_day"] = next((d["transfer_day"] for d in item["days"] if d["eligible"]), None)
    return item


def calculate(conn, code, request):
    pond = lock_ponds(conn, [code])[code]
    if pond["duty"] != "concentrator":
        raise DomainError(409, "Only concentrator ponds produce a transfer forecast")
    rows = history(conn, code, request.through_day, 28)
    trend = fit(rows, request.through_day)
    digest = fingerprint(rows)
    inserted = conn.execute(
        """INSERT INTO pond_projections
           (pond_code,through_day,first_gauge_day,sample_count,gauge_digest,horizon_days,training_mae,target_kg_m3)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (pond_code,through_day,horizon_days,gauge_digest) DO NOTHING RETURNING id""",
        (code, request.through_day, rows[0]["gauge_day"], len(rows), digest, request.horizon_days,
         trend.mae, pond["salinity_limit_kg_m3"]),
    ).fetchone()
    if inserted is None:
        key = conn.execute(
            """SELECT id FROM pond_projections
               WHERE pond_code=%s AND through_day=%s AND horizon_days=%s AND gauge_digest=%s""",
            (code, request.through_day, request.horizon_days, digest),
        ).fetchone()["id"]
        return projection(conn, key)
    key = inserted["id"]
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO pond_projection_days (projection_id,transfer_day,predicted_kg_m3)
               VALUES (%s,%s,%s)""",
            [(key, request.through_day + timedelta(days=step), trend.ahead(step))
             for step in range(1, request.horizon_days + 1)],
        )
    return projection(conn, key)
