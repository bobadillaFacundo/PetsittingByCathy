from fastapi import APIRouter

from . import crud, health, history, lookups, medications, observations

router = APIRouter(prefix="/animals", tags=["Animals"])

router.include_router(lookups.router)
router.include_router(crud.list_router)
router.include_router(medications.router)
router.include_router(history.router)
router.include_router(health.router)
router.include_router(observations.router)
router.include_router(crud.detail_router)