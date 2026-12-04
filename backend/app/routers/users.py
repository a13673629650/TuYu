from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..database import get_session
from ..schemas import UserOut, UserSelf, UserJoin, UserProfileUpdate
from ..models import User
import uuid

router = APIRouter(prefix="/api/users", tags=["users"])

# 画像修改冷却（秒）：防止为骗准入反复改画像；纯定位更新不受限
PROFILE_COOLDOWN_SEC = 30
PROFILE_FIELDS = ("age", "gender", "zodiac", "resident", "identity", "school")


@router.post("/join", response_model=UserSelf)
async def join(payload: UserJoin, session: AsyncSession = Depends(get_session)):
    """创建匿名身份：服务端签发会话令牌，后续敏感操作凭令牌鉴权"""
    import random
    avatars = ["fox", "cat", "alien", "robot"]
    colors = ["#22D3EE", "#C4B5FD", "#F9A8D4", "#6EE7B7"]
    nicknames = ["星海旅人", "夜行喵", "赛博 explorer", "追光者", "地图漫游者", "霓虹小分队"]

    idx = random.randint(0, 3)
    # 空画像用户允许首次自由填写（不启动冷却）；已带画像则视为已确立，改动走冷却
    has_profile = bool(payload.age or payload.gender or payload.zodiac or payload.resident)
    # 身份标签保留建号时选的（学生需带学校，否则回落路人甲）：
    # 否则首次进入选的标签会被默认值吞掉，用户还得再走一遍 30s 冷却去改资料。
    ident = (payload.identity or "").strip().lower()
    school = (payload.school or "").strip()
    if ident == "student" and school:
        identity, school_verified = "student", True
    else:
        identity, school_verified = "passersby", False
        school = ""
    user = User(
        id=uuid.uuid4().hex,
        token=uuid.uuid4().hex,      # 服务端签发，前端无法伪造
        nickname=payload.nickname or random.choice(nicknames) + str(random.randint(10, 99)),
        avatar=payload.avatar or avatars[idx],
        color=colors[idx],
        lng=payload.lng or 121.4737 + random.uniform(-0.01, 0.01),
        lat=payload.lat or 31.2304 + random.uniform(-0.01, 0.01),
        channel=payload.channel or "星海广场·夜聊",
        age=payload.age or 0,
        gender=payload.gender or "",
        zodiac=payload.zodiac or "",
        resident=payload.resident or "",
        identity=identity,
        school=school,
        school_verified=school_verified,
        profile_updated_at=datetime.now() if has_profile else None,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@router.patch("/{user_id}/profile", response_model=dict)
async def update_profile(user_id: str, payload: UserProfileUpdate, session: AsyncSession = Depends(get_session)):
    """更新画像：画像字段有冷却；纯坐标更新（定位）不受限。画像变更后重算准入。"""
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "user not found")

    # 判断本次是否改动画像字段（相比服务端现值）
    changed_profile = any(
        getattr(payload, f) is not None and getattr(payload, f) != getattr(user, f)
        for f in PROFILE_FIELDS
    )
    if changed_profile and user.profile_updated_at:
        elapsed = (datetime.now() - user.profile_updated_at).total_seconds()
        if elapsed < PROFILE_COOLDOWN_SEC:
            raise HTTPException(
                429,
                f"画像修改过于频繁，请 {int(PROFILE_COOLDOWN_SEC - elapsed)} 秒后再改（防刷准入）",
            )

    for f in ("age", "gender", "zodiac", "resident", "lng", "lat"):
        v = getattr(payload, f)
        if v is not None:
            setattr(user, f, v)

    # 身份标签二选一：student 需带学校（demo：填学校即视为已认证）；passersby 单一路人甲标签
    if payload.identity is not None:
        ident = (payload.identity or "").strip().lower()
        if ident not in ("", "student", "passersby"):
            raise HTTPException(400, "身份只能是 student(学生) 或 passersby(路人甲)")
        if ident == "student":
            school = (payload.school or user.school or "").strip()
            if not school:
                raise HTTPException(400, "学生身份需填写学校名称")
            user.identity, user.school, user.school_verified = "student", school, True
        elif ident == "passersby":
            user.identity, user.school, user.school_verified = "passersby", "", False
        else:
            user.identity, user.school, user.school_verified = "", "", False
    elif payload.school is not None and user.identity == "student":
        school = payload.school.strip()
        if not school:
            raise HTTPException(400, "学生身份需填写学校名称")
        user.school, user.school_verified = school, True

    if changed_profile:
        user.profile_updated_at = datetime.now()
    await session.commit()
    await session.refresh(user)

    # 画像变了 → 重新校验其所有已加入拼局，不符合的自动退出并广播
    kicked = []
    if changed_profile:
        try:
            from ..core.conditions import revalidate_user_parties
            kicked = await revalidate_user_parties(session, user)
        except Exception:
            pass

    # 身份/画像变更 → 广播给所有在线用户，让地图头像标签实时刷新（不只改自己）
    if changed_profile:
        try:
            from ..core.wsmanager import manager
            await manager.broadcast_all({
                "type": "member_update",
                "payload": {
                    "user_id": user.id,
                    "nickname": user.nickname, "avatar": user.avatar,
                    "identity": user.identity or "passersby",
                    "school": user.school or "",
                    "school_verified": bool(getattr(user, "school_verified", False)),
                },
                "ts": datetime.now().timestamp(),
            })
        except Exception:
            pass

    return {
        "ok": True, "user": UserOut.model_validate(user).model_dump(),
        "profile_changed": changed_profile, "kicked": len(kicked),
    }


@router.get("/{user_id}/credit", response_model=dict)
async def user_credit(user_id: str, session: AsyncSession = Depends(get_session)):
    """信誉档案：周恢复 + 爽约结算 + 四项统计（拼局/成功/赴约/爽约）"""
    from ..core.credit import credit_summary
    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(404, "user not found")
    return await credit_summary(session, user)


@router.get("/{user_id}/history", response_model=dict)
async def user_history(user_id: str, session: AsyncSession = Depends(get_session)):
    """拼局历史：我参与过的局（含已成团/已结算/已取消/已退出），按开始时间倒序。
    返回每条的成员身份、赴约状态、成团信息，供个人中心展示。"""
    from ..models import Party, PartyMember
    rows = (await session.execute(
        select(PartyMember, Party).outerjoin(Party, Party.id == PartyMember.party_id)
        .where(PartyMember.user_id == user_id, PartyMember.status != "pending")
        .order_by(Party.start_at.desc().nullslast(), PartyMember.created_at.desc())
    )).all()
    items = []
    for m, p in rows:
        if not p:
            continue
        mine_attendance = m.attendance or "pending"
        items.append({
            "party_id": p.id,
            "title": p.title,
            "type": p.type,
            "poi_name": p.poi_name,
            "status": p.status,
            "mode": p.mode or "realtime",
            "start_at": p.start_at.isoformat() if p.start_at else None,
            "end_at": p.end_at.isoformat() if p.end_at else None,
            "formed_at": p.formed_at.isoformat() if p.formed_at else None,
            "attendance_phase": p.attendance_phase or "none",
            "is_creator": (p.creator_id == user_id) or bool(getattr(m, "was_creator", False)),
            "my_attendance": mine_attendance,
            "my_status": m.status,
            "my_verified": m.verified or "pending",
            "seats": m.seats or 1,
            "joined": p.joined,
            "capacity": p.capacity,
        })
    return {
        "user_id": user_id,
        "total": len(items),
        "formed": sum(1 for x in items if x["formed_at"]),
        "attended": sum(1 for x in items if x["my_attendance"] == "attended"),
        "no_show": sum(1 for x in items if x["my_attendance"] == "no_show"),
        "items": items,
    }


@router.get("/online", response_model=list[UserOut])
async def online(channel: str = "星海广场·夜聊", session: AsyncSession = Depends(get_session)):
    """最近在线用户列表（演示用），不含会话令牌"""
    since = datetime.now() - timedelta(minutes=10)
    q = await session.execute(
        select(User).where(User.channel == channel, User.is_online == True).order_by(User.created_at.desc()).limit(30)
    )
    return q.scalars().all()
