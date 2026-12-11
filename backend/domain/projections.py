from datetime import date, timedelta
from decimal import Decimal

from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from core.errors import DomainError
from core.jobs import enqueue
from domain.gauges import history
from domain.holt import fingerprint, fit
from domain.ponds import lock_ponds

PROJECTION_JOB_KIND = "holt_brine_projection"
MISSING_MEASUREMENT_CODE = "missing_measurement"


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


def capture_snapshot(conn, code, request):
    """Pin the exact retained-sample window visible at reservation time.

    The receipt is an immutable snapshot: a bottle registered later (for
    example a late day-19 record) must never rewrite the verdict of the
    original reservation.
    """
    rows = history(conn, code, request.through_day, 28)
    digest = fingerprint(rows)
    missing_days = []
    if rows:
        start = rows[0]["gauge_day"]
        end = request.through_day
        present = {row["gauge_day"] for row in rows}
        span = (end - start).days
        if span >= 0:
            missing_days = [
                (start + timedelta(days=offset)).isoformat()
                for offset in range(span + 1)
                if (start + timedelta(days=offset)) not in present
            ]
    else:
        missing_days = [request.through_day.isoformat()]
    ready = (
        len(rows) >= 7
        and rows[-1]["gauge_day"] == request.through_day
        and not missing_days
    )
    return {
        "sample_count": len(rows),
        "gauge_digest": digest,
        "ready": ready,
        "missing_days": missing_days,
        "samples": [
            {
                "gauge_day": row["gauge_day"].isoformat(),
                "salinity_kg_m3": str(row["salinity_kg_m3"]),
                "retained_sample": row["retained_sample"],
            }
            for row in rows
        ],
    }


def missing_measurement_error(snapshot, through_day):
    missing = snapshot.get("missing_days") or []
    if missing:
        shown = "、".join(missing[:10])
        suffix = f" 等 {len(missing)} 天" if len(missing) > 10 else ""
        detail = (
            f"[{MISSING_MEASUREMENT_CODE}] 缺测：截止 {through_day.isoformat()} 的预约快照中 "
            f"缺少 {len(missing)} 天留样瓶签（{shown}{suffix}）；"
            "原回执按预约时的样本快照判定，晚到记录只供新预约出报，请重新预约"
        )
    else:
        detail = (
            f"[{MISSING_MEASUREMENT_CODE}] 缺测：训练窗口不足连续 7 日或截止日没有留样记录；"
            "原回执按预约时的样本快照判定，补录后请重新预约"
        )
    return DomainError(409, detail)


def decode_snapshot(snapshot):
    return [
        {
            "gauge_day": date.fromisoformat(sample["gauge_day"]),
            "salinity_kg_m3": Decimal(sample["salinity_kg_m3"]),
            "retained_sample": sample["retained_sample"],
        }
        for sample in snapshot["samples"]
    ]


def calculate(conn, code, request, rows=None, digest=None, snapshot=None):
    pond = lock_ponds(conn, [code])[code]
    if pond["duty"] != "concentrator":
        raise DomainError(409, "Only concentrator ponds produce a transfer forecast")
    if snapshot is not None and not snapshot.get("ready"):
        raise missing_measurement_error(snapshot, request.through_day)
    if rows is None:
        rows = history(conn, code, request.through_day, 28)
    trend = fit(rows, request.through_day)
    if digest is None:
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
        result = projection(conn, key)
    else:
        key = inserted["id"]
        with conn.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO pond_projection_days (projection_id,transfer_day,predicted_kg_m3)
                   VALUES (%s,%s,%s)""",
                [(key, request.through_day + timedelta(days=step), trend.ahead(step))
                 for step in range(1, request.horizon_days + 1)],
            )
        result = projection(conn, key)
    result["forecast_method"] = (
        "shift_pair_reconciled_holt" if trend.reconciled else "damped_holt"
    )
    result["shift_amplitude_kg_m3"] = trend.shift_amplitude
    return result


def calculate_from_payload(conn, payload, request):
    snapshot = payload.get("snapshot")
    if snapshot is not None:
        rows = decode_snapshot(snapshot) if snapshot.get("ready") else None
        return calculate(
            conn, payload["code"], request,
            rows=rows, digest=snapshot.get("gauge_digest"), snapshot=snapshot,
        )
    return calculate(conn, payload["code"], request)


def reserve(conn, code, request):
    """Accept a reservation and settle its receipt against the pinned snapshot.

    The receipt job is persisted in the same transaction as the forecast, so a
    caller polling ``GET /jobs/{id}`` never observes a stale recomputation after
    late gauge records or worker interruption/recovery.
    """
    snapshot = capture_snapshot(conn, code, request)
    payload = {
        "code": code,
        **request.model_dump(mode="json"),
        "snapshot": snapshot,
    }
    receipt = enqueue(conn, PROJECTION_JOB_KIND, payload)
    job_id = receipt["id"]
    try:
        with conn.transaction():
            result = jsonable_encoder(calculate_from_payload(conn, payload, request))
    except DomainError as exc:
        conn.execute(
            "UPDATE jobs SET status='failed', error=%s, completed_at=now() WHERE id=%s",
            (exc.detail, job_id),
        )
        return {"id": job_id, "kind": PROJECTION_JOB_KIND, "status": "failed"}
    conn.execute(
        "UPDATE jobs SET status='succeeded', result=%s, completed_at=now() WHERE id=%s",
        (Jsonb(result), job_id),
    )
    return {"id": job_id, "kind": PROJECTION_JOB_KIND, "status": "succeeded"}
