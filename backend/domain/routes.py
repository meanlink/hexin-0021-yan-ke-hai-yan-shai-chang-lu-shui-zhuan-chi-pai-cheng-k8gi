from fastapi import APIRouter

from domain import gauge_routes, pond_routes, projection_routes, sluice_routes

router = APIRouter()
for module in (pond_routes, gauge_routes, projection_routes, sluice_routes):
    router.include_router(module.router)
