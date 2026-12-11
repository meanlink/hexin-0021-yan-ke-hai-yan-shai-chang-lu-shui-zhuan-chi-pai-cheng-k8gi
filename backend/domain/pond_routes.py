from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.ponds import PondRegistration, pond, register

router = APIRouter(prefix="/ponds", tags=["Brine ponds"])


@router.get("")
def list_ponds(limit: int = Query(50, ge=1, le=100), _user=Depends(allow())):
    with transaction() as conn:
        return conn.execute("SELECT * FROM brine_ponds ORDER BY code LIMIT %s", (limit,)).fetchall()


@router.get("/{code}")
def pond_detail(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return pond(conn, code)


@router.post("", status_code=201)
def register_pond(form: PondRegistration, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return register(conn, form)
