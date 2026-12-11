from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.orders import Cancellation, SluiceRequest, cancel, order, schedule, settle
from domain.postings import ticket_entries

router = APIRouter(prefix="/sluice-orders", tags=["Transfer ledger"])


@router.get("")
def list_orders(limit: int = Query(40, ge=1, le=100), _user=Depends(allow())):
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM sluice_orders ORDER BY transfer_day DESC, ticket LIMIT %s", (limit,),
        ).fetchall()


@router.get("/{ticket}")
def order_detail(ticket: str, _user=Depends(allow())):
    with transaction() as conn:
        item = order(conn, ticket)
        return {**item, "postings": ticket_entries(conn, ticket)}


@router.post("", status_code=201)
def schedule_order(form: SluiceRequest, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return schedule(conn, form, user["username"])


@router.post("/{ticket}/post")
def post_order(ticket: str, user=Depends(allow("admin"))):
    with transaction() as conn:
        return settle(conn, ticket, user["username"])


@router.post("/{ticket}/cancel")
def cancel_order(ticket: str, form: Cancellation, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return cancel(conn, ticket, form.reason)
