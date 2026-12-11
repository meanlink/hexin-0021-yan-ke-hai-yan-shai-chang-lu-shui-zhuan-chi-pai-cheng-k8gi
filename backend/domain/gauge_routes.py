from datetime import date

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.gauges import GaugeForm, history, record
from domain.ponds import pond

router = APIRouter(prefix="/ponds/{code}/gauges", tags=["Retained samples"])


@router.get("")
def sample_history(code: str, through: date | None = None, limit: int = Query(28, ge=1, le=100),
                   _user=Depends(allow())):
    with transaction() as conn:
        pond(conn, code)
        return history(conn, code, through or date.today(), limit)


@router.post("", status_code=201)
def register_sample(code: str, form: GaugeForm, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return record(conn, code, form, user["username"])
