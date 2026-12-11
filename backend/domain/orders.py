from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.gauges import required_gauge
from domain.hydraulics import blend
from domain.ponds import lock_ponds
from domain.postings import post_entry, strength_at_posting, ticket_entries
from domain.projections import projection


class SluiceRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    ticket: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")
    projection_id: int = Field(gt=0)
    receiver_code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,19}$")
    transfer_day: date
    volume_m3: float = Field(gt=0, le=900000, multiple_of=0.001)


class Cancellation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=8, max_length=240)


def order(conn, ticket, lock=False):
    sql = "SELECT * FROM sluice_orders WHERE ticket=%s"
    result = conn.execute(sql + (" FOR UPDATE" if lock else ""), (ticket,)).fetchone()
    if result is None:
        raise DomainError(404, "Sluice order not found")
    return result


def schedule(conn, form, actor):
    run = projection(conn, form.projection_id)
    origin = run["pond_code"]
    if origin == form.receiver_code:
        raise DomainError(409, "The receiver must be a different pond")
    ponds = lock_ponds(conn, [origin, form.receiver_code])
    if ponds[form.receiver_code]["duty"] != "receiver":
        raise DomainError(409, "Sluice orders may deliver only to registered receiver ponds")
    if not any(day["transfer_day"] == form.transfer_day and day["eligible"] for day in run["days"]):
        raise DomainError(409, "Selected day has no forecast above the dispatch minimum")
    return conn.execute(
        """INSERT INTO sluice_orders
           (ticket,projection_id,source_code,receiver_code,transfer_day,volume_m3,scheduled_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (form.ticket, form.projection_id, origin, form.receiver_code, form.transfer_day, form.volume_m3, actor),
    ).fetchone()


def settle(conn, ticket, actor):
    item = order(conn, ticket, lock=True)
    if item["phase"] == "posted":
        return {**item, "postings": ticket_entries(conn, ticket)}
    if item["phase"] != "scheduled":
        raise DomainError(409, "Only a scheduled sluice order may be posted")
    if item["transfer_day"] > date.today():
        raise DomainError(409, "The scheduled transfer day has not yet arrived")
    source, receiver = item["source_code"], item["receiver_code"]
    ponds = lock_ponds(conn, [source, receiver])
    source_gauge = required_gauge(conn, source, item["transfer_day"])
    receiver_gauge = required_gauge(conn, receiver, item["transfer_day"])
    source_strength = strength_at_posting(conn, source, source_gauge)
    receiver_strength = strength_at_posting(conn, receiver, receiver_gauge)
    quantity = item["volume_m3"]
    balance = blend(ponds[source], ponds[receiver], quantity, source_strength, receiver_strength)
    for gauge, movement, remaining, strength in (
        (source_gauge, -quantity, balance.source_m3, source_strength),
        (receiver_gauge, quantity, balance.receiver_m3, balance.blended_kg_m3),
    ):
        conn.execute(
            "UPDATE brine_ponds SET volume_m3=%s WHERE code=%s",
            (remaining, gauge["pond_code"]),
        )
        post_entry(conn, item, gauge, movement, remaining, strength, actor)
    item = conn.execute(
        "UPDATE sluice_orders SET phase='posted' WHERE ticket=%s RETURNING *", (ticket,),
    ).fetchone()
    return {**item, "postings": ticket_entries(conn, ticket)}


def cancel(conn, ticket, reason):
    item = order(conn, ticket, lock=True)
    if item["phase"] != "scheduled":
        raise DomainError(409, "Only a scheduled sluice order may be cancelled")
    return conn.execute(
        "UPDATE sluice_orders SET phase='cancelled', cancellation_reason=%s WHERE ticket=%s RETURNING *",
        (reason, ticket),
    ).fetchone()
