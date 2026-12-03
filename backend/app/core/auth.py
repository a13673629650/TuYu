"""会话令牌鉴权：用 token 反查服务端真实用户，替代前端明文 user_id 比对。

前端 join 时由服务端签发 token（User.token），后续敏感操作带 X-User-Token，
服务端只认 token → User 的映射，前端无法伪造他人身份。
"""
from fastapi import Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from ..models import User


async def actor_from_token(
    token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = None,  # type: ignore
) -> User:
    """FastAPI 依赖：从请求头令牌解析出真实用户。令牌缺失/无效一律 401。"""
    if not token:
        raise HTTPException(401, "缺少会话令牌 X-User-Token")
    user = (await session.execute(select(User).where(User.token == token))).scalar_one_or_none()
    if not user:
        raise HTTPException(401, "会话令牌无效")
    return user


async def lookup_actor(token: str, session: AsyncSession):
    """非依赖版本：供 WebSocket / 路由内部按 token 查用户，返回 None 表示无效。"""
    if not token:
        return None
    return (await session.execute(select(User).where(User.token == token))).scalar_one_or_none()


def require_verified(actor: User, action: str = "此操作"):
    """敏感操作门禁：手机号未验证则拒绝（前端据此弹验证弹窗）。
    游客可浏览/聊天，但参加拼局、建局、发起赴约投票、审核到达都必须验证手机号。"""
    if not actor or not getattr(actor, "phone_verified", False):
        raise HTTPException(403, f"PHONE_REQUIRED:请先完成手机号验证再进行{action}")
