from fastapi import APIRouter

from . import crud, health, history, lookups, medications, observations, owner_share

router = APIRouter(prefix="/animals", tags=["Animals"])

router.include_router(lookups.router)
crud.register_list_routes(router)
router.include_router(owner_share.router)
router.include_router(medications.router)
router.include_router(history.router)
router.include_router(health.router)
router.include_router(observations.router)
router.include_router(crud.detail_router)
