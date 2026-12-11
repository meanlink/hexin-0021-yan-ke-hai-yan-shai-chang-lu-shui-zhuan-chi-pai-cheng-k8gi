from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain.ponds import pond
from domain.projections import ProjectionRequest, projection

router = APIRouter(tags=["Brine projections"])


@router.post("/ponds/{code}/projections", status_code=202)
def plan_projection(code: str, form: ProjectionRequest, _user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        pond(conn, code)
        return enqueue(conn, "holt_brine_projection", {"code": code, **form.model_dump(mode="json")})


@router.get("/projections/{projection_id}")
def projection_detail(projection_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return projection(conn, projection_id)
