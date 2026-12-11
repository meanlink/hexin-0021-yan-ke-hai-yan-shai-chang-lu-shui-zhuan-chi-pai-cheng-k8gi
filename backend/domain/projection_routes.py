from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.ponds import pond
from domain.projections import ProjectionRequest, projection, reserve

router = APIRouter(tags=["Brine projections"])


@router.post("/ponds/{code}/projections", status_code=202)
def plan_projection(code: str, form: ProjectionRequest, _user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        pond(conn, code)
        return reserve(conn, code, form)


@router.get("/projections/{projection_id}")
def projection_detail(projection_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return projection(conn, projection_id)
