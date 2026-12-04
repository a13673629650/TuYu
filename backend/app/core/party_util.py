"""拼局共享工具：统一输出格式 + 广播（供路由与条件校验模块共用，避免循环引用）"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from ..models import Party, PartyMember, PartyRoomMessage
from .wsmanager import manager
import json
import time
import math
from datetime import datetime


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """两点球面距离（公里），用于实时局 50km 围栏校验"""
    try:
        R = 6371.0
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dlat = math.radians(lat2 - lat1)
        dlng = math.radians(lng2 - lng1)
        a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlng / 2) ** 2
        return R * 2 * math.asin(math.sqrt(a))
    except (TypeError, ValueError):
        return float("inf")


def time_overlap(a_start, a_end, b_start, b_end) -> bool:
    """两个时间区间是否重叠（半开区间，端点相接不算重叠）"""
    if not (a_start and a_end and b_start and b_end):
        return False
    return a_start < b_end and b_start < a_end


def mode_of(p: Party) -> str:
    return (getattr(p, "mode", "") or "realtime")


def conditions_of(p: Party) -> dict:
    return {
        "age_min": p.age_min or 0,
        "age_max": p.age_max or 0,
        "gender": p.gender or "",
        "zodiacs": p.zodiacs or [],
        "residents": p.residents or [],
        "need_approval": bool(p.need_approval),
    }


def aa_each(p: Party) -> float:
    """单席人均：按目标席位均摊（承诺价，加人不跳变）"""
    if not p.aa_total or p.capacity <= 0:
        return 0.0
    return round(p.aa_total / p.capacity, 2)


def _member_out(m: PartyMember) -> dict:
    return {
        "id": m.id,
        "user_id": m.user_id,
        "nickname": m.nickname,
        "avatar": m.avatar,
        "seats": m.seats or 1,
        "age": m.age or 0,
        "gender": m.gender or "",
        "zodiac": m.zodiac or "",
        "resident": m.resident or "",
        "lng": m.lng or 0,
        "lat": m.lat or 0,
        "status": m.status or "joined",
        "attendance": getattr(m, "attendance", None) or "pending",
        "checked_in_at": getattr(m, "checked_in_at", None).isoformat() if getattr(m, "checked_in_at", None) else None,
        # 赴约流程
        "vote": getattr(m, "vote", None) or "pending",
        "arrived": bool(getattr(m, "arrived", False)),
        "arrived_at": getattr(m, "arrived_at", None).isoformat() if getattr(m, "arrived_at", None) else None,
        "verified": getattr(m, "verified", None) or "pending",
    }


async def party_out(session: AsyncSession, p: Party) -> dict:
    rows = (await session.execute(
        select(PartyMember).where(PartyMember.party_id == p.id).order_by(PartyMember.created_at)
    )).scalars().all()
    joined_rows = [m for m in rows if (m.status or "joined") == "joined"]
    pending_rows = [m for m in rows if (m.status or "") == "pending"]
    return {
        "id": p.id, "type": p.type, "title": p.title,
        "description": getattr(p, "description", "") or "",
        "poi_id": p.poi_id, "poi_name": p.poi_name, "lng": p.lng, "lat": p.lat,
        "creator_id": p.creator_id, "creator_name": p.creator_name, "creator_avatar": p.creator_avatar,
        "capacity": p.capacity, "joined": p.joined,
        "aa_total": p.aa_total, "aa_each": aa_each(p),
        "smoking": p.smoking, "status": p.status, "extra": p.extra or {},
        "mode": mode_of(p),
        "start_at": p.start_at.isoformat() if getattr(p, "start_at", None) else None,
        "end_at": p.end_at.isoformat() if getattr(p, "end_at", None) else None,
        "duration_h": getattr(p, "duration_h", None) or 2,
        "formed_at": p.formed_at.isoformat() if getattr(p, "formed_at", None) else None,
        # 赴约流程状态机
        "attendance_phase": getattr(p, "attendance_phase", None) or "none",
        "vote_started_at": getattr(p, "vote_started_at", None).isoformat() if getattr(p, "vote_started_at", None) else None,
        "vote_deadline": getattr(p, "vote_deadline", None).isoformat() if getattr(p, "vote_deadline", None) else None,
        "vote_summary": _vote_summary(joined_rows),
        "conditions": conditions_of(p),
        "members": [_member_out(m) for m in joined_rows],
        "pending": [_member_out(m) for m in pending_rows],
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _vote_summary(joined_rows) -> dict:
    """投票进度：应投人数 / 已投 / 赞成 / 反对 / 未投"""
    total = len(joined_rows)
    approve = sum(1 for m in joined_rows if (getattr(m, "vote", "") or "") == "approve")
    reject = sum(1 for m in joined_rows if (getattr(m, "vote", "") or "") == "reject")
    pending = total - approve - reject
    arrived = sum(1 for m in joined_rows if getattr(m, "arrived", False))
    confirmed = sum(1 for m in joined_rows if (getattr(m, "verified", "") or "") == "confirmed")
    return {
        "total": total, "approve": approve, "reject": reject, "pending": pending,
        "arrived": arrived, "confirmed": confirmed,
    }


def room_message_out(msg: PartyRoomMessage) -> dict:
    return {
        "id": msg.id, "party_id": msg.party_id,
        "user_id": msg.user_id, "nickname": msg.nickname, "avatar": msg.avatar,
        "content": msg.content, "msg_type": msg.msg_type,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


async def broadcast_party(session: AsyncSession, action: str, party: Party, extra: dict = None):
    """拼局变更广播到全部在线频道（系统提示要全员可见）"""
    try:
        out = await party_out(session, party)
        payload = {"action": action, "party": out}
        if extra:
            payload.update(extra)
        await manager.broadcast_all({"type": "party", "payload": payload, "ts": time.time()})
    except Exception:
        pass


async def broadcast_room_message(party_id: str, msg_out: dict, action: str = "message"):
    """房间聊天只广播给订阅该拼局房间的人"""
    try:
        await manager.broadcast_party_room(party_id, {
            "type": "party_room",
            "payload": {"action": action, "party_id": party_id, "message": msg_out},
            "ts": time.time(),
        })
    except Exception:
        pass
