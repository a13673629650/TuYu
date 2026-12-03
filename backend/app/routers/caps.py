from fastapi import APIRouter
from ..core.calllog import get_log, CAPABILITIES

router = APIRouter(prefix="/api/caps", tags=["capabilities"])


@router.get("/list")
async def capabilities():
    return {"capabilities": CAPABILITIES}


@router.get("/log")
async def call_log():
    return {"log": get_log()}


@router.get("/stats")
async def ws_stats():
    from ..core.wsmanager import manager
    return manager.stats()
