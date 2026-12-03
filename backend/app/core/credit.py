"""信誉积分体系：周恢复 / 爽约扣分 / 赴约结算 / 统计聚合。

规则（产品定稿）：
- 初始 100，上限 100，下限 0；每周惰性恢复 +10（距上次结算满 7 天按周数补）。
- 成团满 8 分钟后退出拼局、且未签到 → 扣 10（late_quit）。
- 拼局结束仍未签到（成团不赴约）→ 扣 15（no_show）。
- 扣分靠 attendance 状态机保证幂等：一旦标记 no_show 不再重复扣。

统计口径（从 PartyMember 实时聚合，可追溯、不依赖增量计数）：
- 拼局场次：status != pending 的成员记录数（真正参与过）。
- 成功场次：所在拼局 formed_at 非空（曾成功成团）。
- 赴约：attendance == attended。
- 不赴约：attendance == no_show。
"""
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from ..models import User, Party, PartyMember
from .calllog import log_call

CREDIT_MAX = 100
CREDIT_MIN = 0
RESTORE_PER_WEEK = 10
WEEK_DAYS = 7
LATE_QUIT_GRACE_MIN = 8
PENALTY_LATE_QUIT = 10
PENALTY_NO_SHOW = 15
PENALTY_VOTE_TIMEOUT = 10   # 投票超时/被房主踢出：扣分但不计入未赴约
VOTE_WINDOW_MIN = 5         # 赴约投票窗口 5 分钟

ATT_NO_SHOW = "no_show"
ATT_ATTENDED = "attended"
ATT_PENDING = "pending"
ATT_LEFT = "left"
ATT_VOTE_KICKED = "vote_kicked"   # 投票阶段被踢：扣分子但不计未赴约


def _now() -> datetime:
    return datetime.now()


def ensure_weekly_restore(user: User) -> dict:
    """惰性周恢复：距 credit_updated_at 满 7 天按整周补分，封顶 100。
    不 commit，由调用方统一提交。返回本次恢复信息。"""
    ref = user.credit_updated_at or user.created_at or _now()
    if isinstance(ref, str):
        try:
            ref = datetime.fromisoformat(ref)
        except Exception:
            ref = _now()
    days = (_now() - ref).total_seconds() / 86400.0
    weeks = int(days // WEEK_DAYS)
    before = user.credit if user.credit is not None else 100
    restored = 0
    if weeks > 0 and before < CREDIT_MAX:
        restored = min(weeks * RESTORE_PER_WEEK, CREDIT_MAX - before)
        user.credit = before + restored
        user.credit_updated_at = _now()
    return {"restored": restored, "weeks": weeks, "credit": user.credit}


def apply_penalty(user: User, points: int, reason: str) -> dict:
    """扣分（下限 0），记录变动时刻。不 commit。"""
    before = user.credit if user.credit is not None else 100
    after = max(CREDIT_MIN, before - points)
    user.credit = after
    user.credit_updated_at = _now()
    log_call("Credit.penalty", f"{user.nickname} -{before - after} ({reason}) → {after}")
    return {"before": before, "after": after, "deducted": before - after, "reason": reason}


async def get_user(session: AsyncSession, user_id: str) -> User | None:
    return (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()


def is_formed(p: Party) -> bool:
    return getattr(p, "formed_at", None) is not None


def minutes_since_formed(p: Party) -> float:
    f = getattr(p, "formed_at", None)
    if not f:
        return -1.0
    if isinstance(f, str):
        try:
            f = datetime.fromisoformat(f)
        except Exception:
            return -1.0
    return (_now() - f).total_seconds() / 60.0


async def check_in(session: AsyncSession, party_id: str, user_id: str) -> dict:
    """进房间签到：仅 joined 成员签到，标记 attended。
    幂等：已 attended/no_show 不重复标记。不 commit。"""
    m = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party_id,
            PartyMember.user_id == user_id,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()
    if not m:
        return {"checked_in": False, "reason": "not_member"}
    if m.attendance in (ATT_ATTENDED, ATT_NO_SHOW):
        return {"checked_in": True, "already": True, "attendance": m.attendance}
    m.attendance = ATT_ATTENDED
    m.checked_in_at = _now()
    return {"checked_in": True, "attendance": ATT_ATTENDED}


async def settle_no_shows(session: AsyncSession, user_id: str) -> int:
    """爽约结算：把该用户 end_at 已过、仍 pending 的成团成员标为 no_show 并扣分。
    在读取信誉/统计时惰性触发，保证幂等。返回本次扣分数。"""
    user = await get_user(session, user_id)
    if not user:
        return 0
    now = _now()
    rows = (await session.execute(
        select(PartyMember, Party).join(Party, Party.id == PartyMember.party_id)
        .where(
            PartyMember.user_id == user_id,
            PartyMember.status == "joined",
            PartyMember.attendance == ATT_PENDING,
            Party.formed_at.isnot(None),
            Party.end_at.isnot(None),
            Party.end_at < now,
        )
    )).all()
    # 走新赴约状态机的局由审核阶段结算爽约，这里跳过，避免重复扣分
    rows = [(m, p) for m, p in rows if (getattr(p, "attendance_phase", "none") or "none") == "none"]
    penalties = 0
    for m, p in rows:
        m.attendance = ATT_NO_SHOW
        r = apply_penalty(user, PENALTY_NO_SHOW, f"成团未赴约「{p.title}」")
        penalties += r["deducted"]
    if penalties:
        log_call("Credit.settle", f"{user.nickname} 结算 {len(rows)} 场爽约，共扣 {penalties}")
    return penalties


async def credit_summary(session: AsyncSession, user: User, do_settle: bool = True) -> dict:
    """信誉档案：周恢复 + 爽约结算 + 四项统计聚合。会 commit。"""
    restore = ensure_weekly_restore(user)
    if do_settle:
        await settle_no_shows(session, user.id)
    # 统计聚合：排除 pending（未通过审批的不算参与）
    rows = (await session.execute(
        select(PartyMember, Party).outerjoin(Party, Party.id == PartyMember.party_id)
        .where(PartyMember.user_id == user.id, PartyMember.status != "pending")
    )).all()
    total = len(rows)
    success = sum(1 for m, p in rows if p and p.formed_at)
    attended = sum(1 for m, p in rows if (m.attendance or "") == ATT_ATTENDED)
    no_show = sum(1 for m, p in rows if (m.attendance or "") == ATT_NO_SHOW)
    # 缓存回写 User 字段（兼容直接读字段的场景）
    user.total_parties = total
    user.success_parties = success
    user.attended_parties = attended
    user.no_show_parties = no_show
    await session.commit()
    ref = user.credit_updated_at or _now()
    next_restore = ref + timedelta(days=WEEK_DAYS)
    return {
        "user_id": user.id,
        "nickname": user.nickname,
        "credit": user.credit,
        "credit_max": CREDIT_MAX,
        "restored_this_time": restore["restored"],
        "next_restore_at": next_restore.isoformat(),
        "restore_per_week": RESTORE_PER_WEEK,
        "total_parties": total,
        "success_parties": success,
        "attended_parties": attended,
        "no_show_parties": no_show,
        "penalty_late_quit": PENALTY_LATE_QUIT,
        "penalty_no_show": PENALTY_NO_SHOW,
        "grace_minutes": LATE_QUIT_GRACE_MIN,
    }
