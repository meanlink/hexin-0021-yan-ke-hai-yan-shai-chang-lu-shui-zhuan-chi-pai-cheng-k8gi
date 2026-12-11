from fastapi.encoders import jsonable_encoder

from core.errors import DomainError
from domain.projections import ProjectionRequest, calculate


def run(conn, kind, payload):
    if kind != "holt_brine_projection":
        raise DomainError(400, "Worker action is unavailable")
    request = ProjectionRequest.model_validate(payload)
    return jsonable_encoder(calculate(conn, payload["code"], request))
