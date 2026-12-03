from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..database import get_session
from ..schemas import MessageOut
from ..models import Message

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.get("/history", response_model=list[MessageOut])
async def history(channel: str = "星海广场·夜聊", limit: int = 50,
                  session: AsyncSession = Depends(get_session)):
    q = (select(Message).where(Message.channel == channel)
         .order_by(Message.created_at.desc()).limit(limit))
    r = await session.execute(q)
    msgs = list(reversed(r.scalars().all()))
    return msgs
