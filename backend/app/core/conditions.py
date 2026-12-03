"""拼局准入校验 + 条件变更自动踢人（全员可见系统提示）"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from ..models import Party, PartyMember, PartyRoomMessage
from .party_util import conditions_of, broadcast_party, broadcast_room_message, room_message_out
from .calllog import log_call

GENDER_LABEL = {"male": "男", "female": "女", "secret": "保密"}
RESIDENT_LABEL = {"local": "本地居民", "tourist": "外来游客", "longterm": "长居非本地"}


def describe_conditions(cond: dict) -> str:
    parts = []
    if cond.get("age_min") or cond.get("age_max"):
        lo, hi = cond.get("age_min") or 0, cond.get("age_max") or 0
        parts.append(f"年龄 {lo or '不限'}-{hi or '不限'} 岁")
    if cond.get("gender"):
        parts.append("性别 " + GENDER_LABEL.get(cond["gender"], cond["gender"]))
    if cond.get("zodiacs"):
        parts.append("星座 " + "/".join(cond["zodiacs"]))
    if cond.get("residents"):
        parts.append("身份 " + "/".join(RESIDENT_LABEL.get(r, r) for r in cond["residents"]))
    return "、".join(parts) if parts else "不限"


def check_conditions(cond: dict, profile: dict):
    """返回 (是否通过, 不符合原因列表)。画像缺项视为无法证明符合 → 不通过。"""
    reasons = []
    age = profile.get("age") or 0
    lo, hi = cond.get("age_min") or 0, cond.get("age_max") or 0
    if lo and (not age or age < lo):
        reasons.append(f"年龄需≥{lo}岁")
    if hi and (not age or age > hi):
        reasons.append(f"年龄需≤{hi}岁")
    gender = cond.get("gender") or ""
    if gender and (profile.get("gender") or "") != gender:
        reasons.append(f"性别需为{GENDER_LABEL.get(gender, gender)}")
    zodiacs = cond.get("zodiacs") or []
    if zodiacs and (profile.get("zodiac") or "") not in zodiacs:
        reasons.append("星座不符")
    residents = cond.get("residents") or []
    if residents and (profile.get("resident") or "") not in residents:
        reasons.append("身份不符")
    return (not reasons), reasons


def _profile_from_member(m: PartyMember) -> dict:
    return {
        "age": m.age or 0, "gender": m.gender or "",
        "zodiac": m.zodiac or "", "resident": m.resident or "",
    }


async def _kick(session: AsyncSession, party: Party, kick_list: list, trigger: str):
    """执行踢人：释放席位 + 写全员可见的系统消息 + 广播"""
    if not kick_list:
        return []
    details = []
    for m, reasons in kick_list:
        if m.user_id and m.user_id == party.creator_id:
            continue  # 发起人永不踢
        freed = m.seats or 1
        await session.delete(m)
        party.joined = max(1, (party.joined or 1) - freed)
        details.append({
            "nickname": m.nickname,
            "seats": freed,
            "reasons": reasons,
        })
    if not details:
        return []

    if party.status == "full" and (party.joined or 0) < (party.capacity or 0):
        party.status = "open"

    lines = [
        f"{d['nickname']} 不符合[{'、'.join(d['reasons'])}]，已自动退出拼局"
        + (f"（释放 {d['seats']} 席）" if d["seats"] > 1 else "")
        for d in details
    ]
    content = f"⚠️ {trigger}：" + "；".join(lines)
    sysmsg = PartyRoomMessage(
        party_id=party.id, nickname="系统通告", avatar="robot",
        content=content, msg_type="system",
    )
    session.add(sysmsg)
    await session.flush()
    await session.commit()
    msg_out = room_message_out(sysmsg)
    log_call("Party.kick", f"{party.title} · {trigger} · 踢出 {len(details)} 人")
    await broadcast_party(session, "kick", party, {"kicked": details, "system_message": msg_out})
    await broadcast_room_message(party.id, msg_out, "system")
    return details


async def revalidate_party(session: AsyncSession, party: Party, trigger: str = "发起人修改了拼局条件"):
    """条件变更后：校验全部在局成员，不符者自动退出"""
    rows = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party.id,
            PartyMember.status == "joined",
        )
    )).scalars().all()
    cond = conditions_of(party)
    kick_list = []
    for m in rows:
        ok, reasons = check_conditions(cond, _profile_from_member(m))
        if not ok:
            kick_list.append((m, reasons))
    return await _kick(session, party, kick_list, trigger)


async def revalidate_user_parties(session: AsyncSession, user):
    """用户画像变更后：校验其加入的所有拼局，不符者自动退出"""
    rows = (await session.execute(
        select(PartyMember).where(
            PartyMember.user_id == user.id,
            PartyMember.status == "joined",
        )
    )).scalars().all()
    if not rows:
        return []
    profile = {
        "age": user.age or 0, "gender": user.gender or "",
        "zodiac": user.zodiac or "", "resident": user.resident or "",
    }
    party_ids = list({m.party_id for m in rows})
    parties = (await session.execute(
        select(Party).where(Party.id.in_(party_ids))
    )).scalars().all()
    kicked = []
    for p in parties:
        ok, reasons = check_conditions(conditions_of(p), profile)
        if not ok:
            mine = [m for m in rows if m.party_id == p.id]
            kicked += await _kick(session, p, [(m, reasons) for m in mine], "用户画像变更后不满足条件")
    return kicked
