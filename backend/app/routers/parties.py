"""拼局路由：7 类活动 + 准入条件 + 席位(1-3) + 审批 + 改条件自动踢人 + 独立房间 + 距离"""
from fastapi import APIRouter, Depends, HTTPException, Query, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from ..database import get_session
from ..models import Party, PartyMember, PartyRoomMessage, ScenePOI, User
from ..schemas import PartyCreate, PartyJoin, PartyConditions, RoomChatSend, VoteIn, VerifyArrivalIn
from ..core.wsmanager import manager
from ..core.calllog import log_call
from ..core.auth import lookup_actor, require_verified
from ..core.party_util import (
    conditions_of, party_out, room_message_out,
    broadcast_party, broadcast_room_message,
    haversine_km, time_overlap, mode_of,
)
from ..core.conditions import check_conditions, revalidate_party, _kick
import uuid
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/parties", tags=["parties"])

# 拼局模式常量：实时局限 50km 内成员，预约局不限区域
MODE_REALTIME = "realtime"
MODE_RESERVED = "reserved"
REALTIME_RADIUS_KM = 50.0
# 过期未成团：开始时间超过这个宽限仍未成团 → 自动取消
EXPIRE_GRACE_MIN = 10
# 排序方式：距离优先/时间优先/最新发布
SORT_DISTANCE = "distance"
SORT_TIME = "time"
SORT_NEWEST = "newest"

# 种子局时段分配：错开时间避免种子局之间天然冲突（种子局成员是虚拟的，不占真实用户时段）
def _seed_slot(i: int):
    """按序号生成错开的种子时段：起点 now+1h，每局 +30min，交替模式"""
    start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1 + i // 2, minutes=30 * (i % 2))
    duration = [2, 2, 3, 1][i % 4]
    mode = MODE_RESERVED if i % 3 == 0 else MODE_REALTIME
    return mode, start, duration

# 7 类活动的元数据：前端据此渲染图标/颜色/表单
PARTY_TYPES = [
    {"type": "food_combo",   "name": "美食拼套餐",   "icon": "🍜", "color": "#F472B6", "unit": "人", "aa": True,
     "desc": "凑人拼套餐，人均更低", "fields": ["套餐名", "口味偏好"]},
    {"type": "ktv_room",     "name": "KTV 拼包间",   "icon": "🎤", "color": "#A78BFA", "unit": "人", "aa": True,
     "desc": "拼包间按人头 AA", "fields": ["时段", "包间规格"]},
    {"type": "square_dance", "name": "广场舞实时",   "icon": "💃", "color": "#FBBF24", "unit": "人", "aa": False,
     "desc": "实时组队，舞步同步", "fields": ["舞种", "时间段"]},
    {"type": "pet_gather",   "name": "遛宠聚集地",   "icon": "🐕", "color": "#34D399", "unit": "组", "aa": False,
     "desc": "铲屎官集结，宠物社交", "fields": ["宠物类型", "活动"]},
    {"type": "esports_room", "name": "电竞网吧拼包间", "icon": "🎮", "color": "#22D3EE", "unit": "人", "aa": True,
     "desc": "开黑拼包间/连座 AA", "fields": ["游戏", "包间规格"]},
    {"type": "script_kill",  "name": "剧本杀拼台",   "icon": "🕵️", "color": "#F472B6", "unit": "人", "aa": True,
     "desc": "凑齐人数开车，按台 AA", "fields": ["剧本", "难度"]},
    {"type": "mahjong",      "name": "麻将拼桌",     "icon": "🀄", "color": "#5EEAD4", "unit": "人", "aa": True,
     "desc": "三缺一，按桌 AA", "fields": ["玩法", "筹码"]},
]
TYPE_MAP = {t["type"]: t for t in PARTY_TYPES}

# 条件选项：前端据此渲染下拉（与业务校验键一致）
CONDITION_OPTIONS = {
    "gender": [
        {"value": "", "label": "不限性别"},
        {"value": "male", "label": "男"},
        {"value": "female", "label": "女"},
        {"value": "secret", "label": "保密"},
    ],
    "zodiacs": ["白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座",
                "天秤座", "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座"],
    "residents": [
        {"value": "local", "label": "本地居民"},
        {"value": "tourist", "label": "外来游客"},
        {"value": "longterm", "label": "长居非本地"},
    ],
}

# 种子局：部分带条件，便于演示“准入/审批/踢人”
SEED_PARTIES = [
    dict(type="food_combo", title="南翔馒头店·小笼拼单", poi_name="南翔馒头店", capacity=4, joined=2,
         aa_total=180, smoking=False, extra={"套餐名": "招牌小笼双人套餐×2", "口味偏好": "鲜肉/蟹粉"},
         conditions={}),
    dict(type="food_combo", title="新吉士·本帮菜拼桌", poi_name="新吉士酒楼", capacity=6, joined=4,
         aa_total=720, smoking=True, extra={"套餐名": "本帮经典六人宴", "口味偏好": "浓油赤酱"},
         conditions={"age_min": 22, "age_max": 45}),
    dict(type="ktv_room", title="南京路 KTV·周末拼箱", poi_name="南京东路步行街", capacity=8, joined=5,
         aa_total=880, smoking=False, extra={"时段": "周六 20:00-23:00", "包间规格": "大箱"},
         conditions={"age_min": 20, "need_approval": True}),
    dict(type="ktv_room", title="来福士·午夜欢唱拼房", poi_name="来福士广场", capacity=6, joined=3,
         aa_total=660, smoking=True, extra={"时段": "周五 22:00-01:00", "包间规格": "中箱"},
         conditions={}),
    dict(type="square_dance", title="人民广场·晚风广场舞队", poi_name="上海博物馆", capacity=20, joined=14,
         aa_total=0, smoking=False, extra={"舞种": "水兵舞", "时间段": "19:00-20:30"}, conditions={}),
    dict(type="square_dance", title="外滩·晨练舞团", poi_name="外滩观景平台", capacity=16, joined=9,
         aa_total=0, smoking=False, extra={"舞种": "民族舞", "时间段": "06:30-08:00"}, conditions={}),
    dict(type="pet_gather", title="人民公园·柯基聚会", poi_name="上海博物馆", capacity=12, joined=7,
         aa_total=0, smoking=False, extra={"宠物类型": "柯基/柴犬", "活动": "草坪撒欢+拍照"}, conditions={}),
    dict(type="pet_gather", title="南京路·遛狗搭子局", poi_name="南京东路步行街", capacity=10, joined=5,
         aa_total=0, smoking=True, extra={"宠物类型": "不限", "活动": "夜遛+打卡"}, conditions={}),
    dict(type="esports_room", title="电竞馆·五黑连座拼房", poi_name="来福士广场", capacity=5, joined=3,
         aa_total=350, smoking=False, extra={"游戏": "英雄联盟", "包间规格": "五黑房"},
         conditions={"age_max": 35}),
    dict(type="esports_room", title="网咖·吃鸡四排拼座", poi_name="新世界城", capacity=4, joined=2,
         aa_total=200, smoking=True, extra={"游戏": "绝地求生", "包间规格": "四连座"}, conditions={}),
    dict(type="script_kill", title="迷斯伍德·情感本拼台", poi_name="新世界城", capacity=6, joined=4,
         aa_total=588, smoking=False, extra={"剧本": "《你好疯子》", "难度": "进阶"},
         conditions={"need_approval": True}),
    dict(type="script_kill", title="推理馆·硬核本开车", poi_name="来福士广场", capacity=7, joined=5,
         aa_total=686, smoking=True, extra={"剧本": "《诡秘之主》", "难度": "硬核"},
         conditions={"age_min": 18, "age_max": 40}),
    dict(type="mahjong", title="老弄堂·上海麻将三缺一", poi_name="新吉士酒楼", capacity=4, joined=3,
         aa_total=120, smoking=True, extra={"玩法": "上海麻将", "筹码": "5 元/番"},
         conditions={"residents": ["local"]}),
    dict(type="mahjong", title="茶室·无烟麻将桌", poi_name="上海博物馆", capacity=4, joined=2,
         aa_total=80, smoking=False, extra={"玩法": "国标麻将", "筹码": "休闲局"}, conditions={}),
]


async def _assert_creator(
    x_token: str, p: Party, session: AsyncSession, action: str
) -> User:
    """敏感操作鉴权：只认服务端令牌反查的真实用户，防明文 ID 冒充。
    种子局 creator_id 为空（无主局）时，任何有效登录用户均可接管演示。"""
    actor = await lookup_actor(x_token, session)
    if not actor:
        raise HTTPException(401, "会话令牌无效，请刷新页面重新进入")
    if p.creator_id and actor.id != p.creator_id:
        raise HTTPException(403, f"只有发起人可以{action}")
    return actor


def _apply_conditions(p: Party, c: dict):
    p.age_min = c.get("age_min", 0) or 0
    p.age_max = c.get("age_max", 0) or 0
    p.gender = c.get("gender", "") or ""
    p.zodiacs = c.get("zodiacs", []) or []
    p.residents = c.get("residents", []) or []
    p.need_approval = bool(c.get("need_approval", False))


async def find_overlap(session: AsyncSession, uid: str, start, end, exclude_party_id: str = None):
    """查该用户已参与(joined/pending)且与 [start,end] 时段重叠的局，返回第一个冲突局"""
    if not uid or not start or not end:
        return None
    pids = (await session.execute(
        select(PartyMember.party_id).where(
            PartyMember.user_id == uid,
            PartyMember.status.in_(["joined", "pending"]),
        )
    )).scalars().all()
    if not pids:
        return None
    q = select(Party).where(Party.id.in_(pids))
    if exclude_party_id:
        q = q.where(Party.id != exclude_party_id)
    for p in (await session.execute(q)).scalars().all():
        if time_overlap(start, end, getattr(p, "start_at", None), getattr(p, "end_at", None)):
            return p
    return None


# ============ 赴约状态机辅助 ============
PHASE_NONE = "none"
PHASE_VOTING = "voting"
PHASE_ATTENDING = "attending"
PHASE_SETTLED = "settled"
AUTO_VOTE_AFTER_MIN = 8   # 首次满员 8 分钟后自动发起赴约投票


def _joined_members(p: Party, all_rows: list) -> list:
    return [m for m in all_rows if (m.status or "joined") == "joined"]


def _vote_decision(joined: list) -> str:
    """根据全员票态给出判定：全部 approve→进入赴约；有 reject→不成团；否则投票中"""
    if not joined:
        return PHASE_NONE
    votes = [(getattr(m, "vote", "") or "pending") for m in joined]
    if all(v == "approve" for v in votes):
        return PHASE_ATTENDING
    if any(v == "reject" for v in votes):
        return "rejected"
    return PHASE_VOTING


async def _expire_if_needed(session: AsyncSession, p: Party) -> bool:
    """过期未成团自动取消：开始时间 + 宽限(10min) 已过、从未满员成团、且仍 open → cancelled。
    不物理删除，保留供历史追溯；幂等。"""
    if (p.status or "") not in ("open",) or getattr(p, "formed_at", None):
        return False
    start = getattr(p, "start_at", None)
    if not start:
        return False
    if isinstance(start, str):
        try:
            start = datetime.fromisoformat(start)
        except Exception:
            return False
    if datetime.now() <= start + timedelta(minutes=EXPIRE_GRACE_MIN):
        return False
    p.status = "cancelled"
    await session.commit()
    log_call("Party.expire", f"{p.title} 开始时间已过且未成团，自动取消")
    try:
        await broadcast_party(session, "expire", p, {"status": "cancelled"})
    except Exception:
        pass
    return True


async def maybe_advance_phase(session: AsyncSession, p: Party) -> str | None:
    """惰性推进状态机：满员8分钟自动发投票；投票窗口超时判不成团。
    在读列表/房间时调用，避免给每个局开定时器。返回发生的变更动作名。"""
    from ..core.credit import VOTE_WINDOW_MIN
    phase = getattr(p, "attendance_phase", None) or PHASE_NONE
    now = datetime.now()
    changed = None

    if phase == PHASE_NONE and getattr(p, "formed_at", None) and p.status == "full":
        elapsed = (now - p.formed_at).total_seconds() / 60.0
        if elapsed >= AUTO_VOTE_AFTER_MIN:
            p.attendance_phase = PHASE_VOTING
            p.vote_started_at = now
            p.vote_deadline = now + timedelta(minutes=VOTE_WINDOW_MIN)
            rows = (await session.execute(
                select(PartyMember).where(PartyMember.party_id == p.id)
            )).scalars().all()
            for m in _joined_members(p, rows):
                m.vote = "pending"
            changed = "vote_auto_start"

    elif phase == PHASE_VOTING and getattr(p, "vote_deadline", None) and now > p.vote_deadline:
        rows = (await session.execute(
            select(PartyMember).where(PartyMember.party_id == p.id)
        )).scalars().all()
        decision = _vote_decision(_joined_members(p, rows))
        if decision == PHASE_ATTENDING:
            p.attendance_phase = PHASE_ATTENDING
            changed = "vote_passed"
        else:
            p.attendance_phase = PHASE_SETTLED
            changed = "vote_timeout"   # 缺票/反对超时 → 不成团，房主可踢人扣分
        extra = p.extra or {}
        extra["vote_failed_reason"] = "缺成员投票超时，拼局未成团"
        p.extra = extra

    if changed:
        await session.commit()
        log_call("Attendance.phase", f"{p.title} → {changed}")
        await broadcast_party(session, changed, p, {"attendance_phase": p.attendance_phase})
    return changed


async def _attendance_actor(x_token: str, payload_uid: str, session: AsyncSession):
    """投票/到达：优先令牌反查真实身份，无令牌回退 body（兼容脚本）"""
    actor = await lookup_actor(x_token, session)
    return actor.id if actor else (payload_uid or "")


@router.get("/types")
async def list_types():
    return {"types": PARTY_TYPES, "condition_options": CONDITION_OPTIONS}


@router.post("/seed")
async def seed(
    lng: float = None, lat: float = None,
    reset: bool = False,
    session: AsyncSession = Depends(get_session),
):
    """初始化种子拼局；支持锚定当前定位，避免实时局 50km 校验下异地用户全军覆没。
    reset=true 时清空老种子局重播种（用于定位变更后把局搬到新位置）。"""
    anchor_lng = lng if lng is not None else 121.4737
    anchor_lat = lat if lat is not None else 31.2304

    existing = await session.execute(select(Party))
    allp = existing.scalars().all()
    seed_titles = {d["title"] for d in SEED_PARTIES}

    if reset and allp:
        # 只清种子局（creator_name=地图旅人），保留真实用户创建的局
        for p in allp:
            if p.creator_name == "地图旅人":
                members = (await session.execute(
                    select(PartyMember).where(PartyMember.party_id == p.id)
                )).scalars().all()
                for m in members:
                    await session.delete(m)
                await session.delete(p)
        await session.commit()
        allp = (await session.execute(select(Party))).scalars().all()

    by_title = {p.title: p for p in allp if p.title in seed_titles}
    if by_title and len(by_title) >= len(SEED_PARTIES):
        # 老库：补齐条件+模式+时段+锚定坐标（幂等）
        patched = 0
        for i, d in enumerate(SEED_PARTIES):
            p = by_title.get(d["title"])
            if not p:
                continue
            _apply_conditions(p, d.get("conditions") or {})
            mode, start, dur = _seed_slot(i)
            p.mode = mode; p.start_at = start; p.end_at = start + timedelta(hours=dur); p.duration_h = dur
            # 种子局坐标整体锚定到当前定位附近（用 POI 相对锚点的偏移思路：直接围绕锚点小范围散开）
            if lng is not None and lat is not None:
                p.lng = anchor_lng + 0.0016 * ((i % 4) - 1.5)
                p.lat = anchor_lat + 0.0012 * ((i // 4) - 1.5)
                for m in (await session.execute(
                    select(PartyMember).where(PartyMember.party_id == p.id)
                )).scalars().all():
                    j = abs(hash(m.id)) % 5 + 1
                    m.lng = p.lng + 0.0004 * j
                    m.lat = p.lat + 0.0003 * j
            patched += 1
        if patched:
            await session.commit()
        log_call("Party.seed", f"老库升级：补齐 {patched} 局模式/时段/坐标")
        return {"status": "exists", "count": len(allp), "patched": patched, "anchor": [anchor_lng, anchor_lat]}

    pois = (await session.execute(select(ScenePOI))).scalars().all()
    poi_by_name = {p.name: p for p in pois}
    for i, d in enumerate(SEED_PARTIES):
        poi = poi_by_name.get(d["poi_name"])
        mode, start, dur = _seed_slot(i)
        # 有真实 POI 时用 POI 坐标；否则围绕锚点散开。定位锚点优先保证实时局在我附近。
        if lng is not None and lat is not None:
            base_lng = anchor_lng + 0.0016 * ((i % 4) - 1.5)
            base_lat = anchor_lat + 0.0012 * ((i // 4) - 1.5)
        else:
            base_lng = poi.lng if poi else 121.4737
            base_lat = poi.lat if poi else 31.2304
        p = Party(
            type=d["type"], title=d["title"], poi_id=poi.id if poi else "",
            poi_name=d["poi_name"],
            lng=base_lng, lat=base_lat,
            creator_name="地图旅人", creator_avatar="robot",
            capacity=d["capacity"], joined=d["joined"], aa_total=d["aa_total"],
            smoking=d["smoking"], extra=d["extra"],
            status="full" if d["joined"] >= d["capacity"] else "open",
            mode=mode, start_at=start, end_at=start + timedelta(hours=dur), duration_h=dur,
        )
        _apply_conditions(p, d.get("conditions") or {})
        session.add(p)
        await session.flush()
        for j in range(min(d["joined"], 5)):
            session.add(PartyMember(
                party_id=p.id,
                user_id=f"seed-{p.id}-{j}",
                nickname=["小狐", "喵屋", "ET", "阿星", "路人甲"][j % 5],
                avatar=["fox", "cat", "alien", "robot", "fox"][j % 5],
                age=[25, 28, 31, 26, 34][j % 5],
                gender=["female", "male", "secret", "male", "female"][j % 5],
                zodiac=["白羊座", "金牛座", "双子座", "巨蟹座", "狮子座"][j % 5],
                resident=["local", "tourist", "longterm", "local", "tourist"][j % 5],
                lng=base_lng + 0.0004 * (j + 1),
                lat=base_lat + 0.0003 * (j + 1),
            ))
    await session.commit()
    log_call("Party.seed", f"初始化 {len(SEED_PARTIES)} 局（模式/时段/锚点 {anchor_lng},{anchor_lat}）")
    return {"status": "seeded", "count": len(SEED_PARTIES), "anchor": [anchor_lng, anchor_lat]}


@router.get("")
async def list_parties(
    type: str = None,
    smoking: bool = None,
    status: str = None,
    can_join: bool = None,       # 传 true 并按下列画像筛选“我能加入的局”
    age: int = 0,
    gender: str = "",
    zodiac: str = "",
    resident: str = "",
    sort: str = SORT_TIME,       # distance 距离优先 / time 开始时间优先 / newest 最新
    lng: float = None,           # 我的坐标：distance 排序用
    lat: float = None,
    session: AsyncSession = Depends(get_session),
):
    q = select(Party)
    if type:
        q = q.where(Party.type == type)
    if smoking is not None:
        q = q.where(Party.smoking == smoking)
    if status:
        q = q.where(Party.status == status)
    rows = (await session.execute(q)).scalars().all()

    out = []
    profile = {"age": age, "gender": gender, "zodiac": zodiac, "resident": resident}
    for p in rows:
        # 惰性过期取消：过了开始时间+宽限仍未成团 → 自动取消（不删记录，供历史追溯）
        await _expire_if_needed(session, p)
        await maybe_advance_phase(session, p)   # 惰性推进赴约状态机
        if can_join:
            ok, _ = check_conditions(conditions_of(p), profile)
            if not ok:
                continue
        out.append(await party_out(session, p))

    # 排序：默认时间优先（即将开始在前，已过期的沉底）；距离优先需坐标
    if sort == SORT_DISTANCE and lng is not None and lat is not None:
        out.sort(key=lambda x: (
            x.get("status") == "cancelled",
            haversine_km(lng, lat, x.get("lng") or 0, x.get("lat") or 0),
        ))
    elif sort == SORT_NEWEST:
        out.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    else:  # time：开始时间近的在前；无开始时间/已过期沉底
        now_s = datetime.now().isoformat()
        out.sort(key=lambda x: (
            x.get("status") == "cancelled",
            (x.get("start_at") or "9999") < now_s,   # 已开始的沉底
            x.get("start_at") or "9999",
        ))
    return out


@router.post("", response_model=dict)
async def create_party(
    payload: PartyCreate,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    if payload.type not in TYPE_MAP:
        raise HTTPException(400, f"unknown party type: {payload.type}")
    meta = TYPE_MAP[payload.type]

    # ---- 模式与时段校验 ----
    mode = (payload.mode or MODE_REALTIME).strip().lower()
    if mode not in (MODE_REALTIME, MODE_RESERVED):
        raise HTTPException(400, "拼局模式只能是 realtime(实时) 或 reserved(预约)")
    dur = payload.duration_h
    if not isinstance(dur, int) or dur < 1 or dur > 3:
        raise HTTPException(400, "开启时长必须在 1-3 小时之间")
    now = datetime.now()
    start = payload.start_at or (now if mode == MODE_REALTIME else now + timedelta(hours=1))
    if start.tzinfo is not None:
        # 前端 toISOString() 发 UTC 时间，须转回本地 naive 再比较，否则被误判早 8 小时
        start = start.astimezone().replace(tzinfo=None)
    if start < now - timedelta(minutes=5):
        raise HTTPException(400, "开启时间不能早于当前时间")
    end = start + timedelta(hours=dur)

    poi = None
    if payload.poi_id:
        poi = (await session.execute(select(ScenePOI).where(ScenePOI.id == payload.poi_id))).scalar_one_or_none()

    # 发起人身份以令牌反查为准（防冒名）；无令牌时回退请求体（兼容种子/脚本）
    actor = await lookup_actor(x_token, session)
    if actor:
        # 建局属敏感操作：需先完成手机号验证（游客可浏览/加入，不能建局）
        require_verified(actor, "发起拼局")
        creator_id, creator_name, creator_avatar = actor.id, actor.nickname, actor.avatar
    else:
        creator_id, creator_name, creator_avatar = payload.creator_id or "", payload.creator_name or "匿名旅人", payload.creator_avatar or "fox"

    # 发起人也受时段互斥约束：已有重叠局则拒绝再发起
    clash = await find_overlap(session, creator_id, start, end)
    if clash:
        raise HTTPException(409, f"你已参加「{clash.title}」，时段重叠不能再发起新拼局")

    p = Party(
        type=payload.type,
        title=payload.title or f"{meta['name']}·{creator_name}发起",
        description=(payload.description or "")[:500],
        poi_id=payload.poi_id or "",
        poi_name=payload.poi_name or (poi.name if poi else ""),
        lng=payload.lng if payload.lng is not None else (poi.lng if poi else 121.4737),
        lat=payload.lat if payload.lat is not None else (poi.lat if poi else 31.2304),
        creator_id=creator_id,
        creator_name=creator_name,
        creator_avatar=creator_avatar,
        capacity=max(2, payload.capacity),
        joined=1,
        aa_total=payload.aa_total if meta["aa"] else 0.0,
        smoking=payload.smoking,
        status="open",
        extra=payload.extra or {},
        mode=mode, start_at=start, end_at=end, duration_h=dur,
    )
    _apply_conditions(p, (payload.conditions or PartyConditions()).model_dump())
    session.add(p)
    await session.flush()
    session.add(PartyMember(
        party_id=p.id, user_id=p.creator_id or "creator",
        nickname=p.creator_name, avatar=p.creator_avatar,
        seats=1, age=0, gender="", zodiac="", resident="",
        lng=p.lng, lat=p.lat, status="joined", was_creator=True,
    ))
    await session.commit()
    log_call("Party.create", f"{meta['name']} · {p.title} · 条件 {conditions_of(p)}")
    await broadcast_party(session, "create", p)
    return await party_out(session, p)


@router.post("/{party_id}/join", response_model=dict)
async def join_party(
    party_id: str,
    payload: PartyJoin,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    if p.status == "full":
        raise HTTPException(409, "party is full")

    # 身份以令牌反查为准（防冒名参加拼局）；无令牌时回退请求体 user_id（兼容种子/演示脚本）
    actor = await lookup_actor(x_token, session)
    if actor:
        uid = actor.id
        db_user = actor
    else:
        uid = payload.user_id or uuid.uuid4().hex
        db_user = (await session.execute(select(User).where(User.id == uid))).scalar_one_or_none()

    # 参加拼局属敏感操作：库内真实用户必须先完成手机号验证；
    # 库外虚拟成员（种子局的历史成员）不拦，保证演示种子局可正常展示。
    if db_user:
        require_verified(db_user, "参加拼局")

    # 画像取服务端权威数据（按 user_id 查库），不信前端传参防造假；
    # 查不到用户（种子成员/演示脚本）才回退到请求体携带的画像。
    if db_user:
        profile = {
            "age": db_user.age or 0, "gender": db_user.gender or "",
            "zodiac": db_user.zodiac or "", "resident": db_user.resident or "",
        }
        real_nickname, real_avatar = db_user.nickname, db_user.avatar
    else:
        profile = {
            "age": payload.age or 0, "gender": payload.gender or "",
            "zodiac": payload.zodiac or "", "resident": payload.resident or "",
        }
        real_nickname, real_avatar = payload.nickname, payload.avatar

    ok, reasons = check_conditions(conditions_of(p), profile)
    if not ok:
        raise HTTPException(403, "不符合拼局条件：" + "、".join(reasons))

    existing = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party_id,
            PartyMember.user_id == uid,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()

    # ---- 模式/时段校验（已在局内加席的用户跳过）----
    if not existing:
        # 实时局：我必须在局 50km 内；预约局不限区域
        if mode_of(p) == MODE_REALTIME:
            my_lng = payload.lng if payload.lng is not None else (db_user.lng if db_user else None)
            my_lat = payload.lat if payload.lat is not None else (db_user.lat if db_user else None)
            if my_lng is None or my_lat is None:
                raise HTTPException(400, "实时拼局需要你的定位才能校验 50km 范围，请先允许定位")
            d = haversine_km(my_lng, my_lat, p.lng or 0, p.lat or 0)
            if d > REALTIME_RADIUS_KM:
                raise HTTPException(403, f"实时拼局仅限 {REALTIME_RADIUS_KM:.0f}km 内成员，你距此局 {d:.1f}km")
        # 时段互斥：我参与的其他局不能与此时段重叠
        clash = await find_overlap(session, uid, getattr(p, "start_at", None), getattr(p, "end_at", None), exclude_party_id=party_id)
        if clash:
            raise HTTPException(409, f"时段冲突：你已参加「{clash.title}」，重叠时段只能参加一个")

    # 审批制：先落 pending，发起人决定，不计席位
    if p.need_approval and not existing:
        dup_pending = (await session.execute(
            select(PartyMember).where(
                PartyMember.party_id == party_id,
                PartyMember.user_id == uid,
                PartyMember.status == "pending",
            )
        )).scalar_one_or_none()
        if dup_pending:
            return {**(await party_out(session, p)), "duplicate": True, "pending": True}
        m = PartyMember(
            party_id=party_id, user_id=uid, nickname=real_nickname, avatar=real_avatar,
            seats=1, lng=payload.lng or p.lng, lat=payload.lat or p.lat, status="pending",
            age=profile["age"], gender=profile["gender"], zodiac=profile["zodiac"], resident=profile["resident"],
        )
        session.add(m)
        await session.commit()
        log_call("Party.apply", f"{p.title} · {real_nickname} 申请加入（待审批）")
        applicant = {
            "member_id": m.id, "user_id": uid, "nickname": real_nickname,
            "avatar": real_avatar, "profile": profile, "message": payload.message or "",
        }
        await broadcast_party(session, "apply", p, {"applicant": applicant})
        return {**(await party_out(session, p)), "pending": True, "applicant": applicant}

    seats = max(1, min(3, payload.seats or 1))
    remaining = max(0, (p.capacity or 0) - (p.joined or 0))
    if remaining <= 0:
        raise HTTPException(409, "party is full")

    if existing:
        if existing.seats >= 3:
            return {**(await party_out(session, p)), "duplicate": True, "reason": "单人最多占 3 席"}
        add = min(3 - existing.seats, remaining)
        existing.seats += add
        p.joined = (p.joined or 0) + add
        action = "seats"
    else:
        add = min(seats, remaining)
        session.add(PartyMember(
            party_id=party_id, user_id=uid, nickname=real_nickname, avatar=real_avatar,
            seats=add, lng=payload.lng or p.lng, lat=payload.lat or p.lat, status="joined",
            age=profile["age"], gender=profile["gender"], zodiac=profile["zodiac"], resident=profile["resident"],
        ))
        p.joined = (p.joined or 0) + add
        action = "join"

    if p.joined >= p.capacity:
        p.status = "full"
        # 首次成团记录时刻：退出宽限期（8min）从这里起算
        if not getattr(p, "formed_at", None):
            p.formed_at = datetime.now()
    await session.commit()
    log_call("Party.join", f"{p.title} · {real_nickname} 加入 +{add}席（{p.joined}/{p.capacity}）")
    await broadcast_party(session, action, p, {"seats_added": add})
    out = await party_out(session, p)
    out["seats_added"] = add
    return out


@router.post("/{party_id}/leave", response_model=dict)
async def leave_party(party_id: str, payload: PartyJoin, session: AsyncSession = Depends(get_session)):
    """退出拼局：软退出（保留记录用于信誉统计）。
    成团满 8 分钟后退出且未签到 → 扣信誉分（late_quit）；宽限期内/未成团退出不扣。
    """
    from ..core.credit import (
        get_user, apply_penalty, is_formed, minutes_since_formed,
        ATT_ATTENDED, ATT_LEFT, PENALTY_LATE_QUIT,
    )
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    m = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party_id,
            PartyMember.user_id == payload.user_id,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()
    if not m:
        return {"ok": False, "reason": "not a member"}

    # 退出扣分判定：成团 + 超过宽限期 + 未签到
    penalty = None
    formed = is_formed(p)
    mins = minutes_since_formed(p) if formed else -1
    late = formed and mins > 8 and (m.attendance or "pending") != ATT_ATTENDED
    user = await get_user(session, payload.user_id)
    if late and user:
        r = apply_penalty(user, PENALTY_LATE_QUIT, f"成团8分钟后退出「{p.title}」")
        penalty = {"deducted": r["deducted"], "credit": r["after"], "reason": r["reason"]}
        m.attendance = "no_show"   # 迟到退出按爽约计入统计
    elif (m.attendance or "pending") == ATT_ATTENDED:
        pass  # 已签到：保留赴约事实，仅 status 改 left 表示已离局
    else:
        m.attendance = ATT_LEFT

    freed = m.seats or 1
    was_creator = bool(p.creator_id and p.creator_id == payload.user_id)
    m.status = "left"
    m.left_at = datetime.now()
    p.joined = max(0, (p.joined or 0) - freed)
    if p.status == "full" and p.joined < p.capacity:
        p.status = "open"

    # 房主退出：把房主身份转移给仍在局的成员（最早加入者优先）；仅剩房主一人则解散
    transfer = None
    dissolved = False
    remaining = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party_id,
            PartyMember.status == "joined",
        ).order_by(PartyMember.created_at)
    )).scalars().all()
    if was_creator:
        m.was_creator = True   # 历史留痕：我曾是房主
        if remaining:
            heir = remaining[0]
            p.creator_id, p.creator_name, p.creator_avatar = heir.user_id, heir.nickname, heir.avatar
            heir.was_creator = True   # 继承人同样留痕
            transfer = {"from": payload.nickname, "to": heir.nickname, "to_user_id": heir.user_id}
        else:
            p.status = "cancelled"
            dissolved = True

    await session.commit()
    log_call("Party.leave", f"{p.title} · {payload.nickname} 退出（释放 {freed} 席）"
             + (f" · 扣{PENALTY_LATE_QUIT}分" if late else "")
             + (f" · 房主转移→{transfer['to']}" if transfer else " · 解散" if dissolved else ""))
    extra = {"seats_freed": freed, "penalty": penalty}
    if transfer:
        extra["transfer"] = transfer
        await broadcast_party(session, "host_transfer", p, extra)
        try:
            msg = PartyRoomMessage(
                party_id=party_id, nickname="系统通告", avatar="robot",
                content=f"👑 房主 {transfer['from']} 已退出，房主身份转移给 {transfer['to']}",
                msg_type="system",
            )
            session.add(msg)
            await session.commit()
            await broadcast_room_message(party_id, room_message_out(msg), "system")
        except Exception:
            pass
    elif dissolved:
        await broadcast_party(session, "dissolve", p, extra)
    else:
        await broadcast_party(session, "leave", p, extra)

    out = await party_out(session, p)
    out["penalty"] = penalty
    out["transfer"] = transfer
    out["dissolved"] = dissolved
    out["left_ok"] = True
    return out


@router.patch("/{party_id}/conditions", response_model=dict)
async def update_conditions(
    party_id: str, payload: PartyConditions,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """发起人改条件：立即重校验成员，不符者自动退出并广播全员可见提示"""
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "修改拼局条件")
    before = conditions_of(p)
    _apply_conditions(p, payload.model_dump())
    await session.commit()
    # 自动踢人（系统消息 + 广播在 _kick 内完成）
    kicked = await revalidate_party(session, p, "发起人修改了拼局条件")
    if not kicked:
        await broadcast_party(session, "conditions", p, {"before": before})
    out = await party_out(session, p)
    out["kicked"] = kicked
    return out


@router.post("/{party_id}/members/{member_id}/approve", response_model=dict)
async def approve_member(party_id: str, member_id: str, x_token: str = Header("", alias="X-User-Token"), session: AsyncSession = Depends(get_session)):
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "审批")
    m = (await session.execute(
        select(PartyMember).where(PartyMember.id == member_id, PartyMember.party_id == party_id, PartyMember.status == "pending")
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(404, "pending member not found")
    remaining = max(0, (p.capacity or 0) - (p.joined or 0))
    if remaining <= 0:
        raise HTTPException(409, "party is full")
    m.status = "joined"
    m.seats = min(m.seats or 1, remaining)
    p.joined = (p.joined or 0) + m.seats
    if p.joined >= p.capacity:
        p.status = "full"
    sysmsg = PartyRoomMessage(
        party_id=party_id, nickname="系统通告", avatar="robot",
        content=f"✅ {m.nickname} 的加入申请已通过（占 {m.seats} 席）", msg_type="system",
    )
    session.add(sysmsg)
    await session.commit()
    msg_out = room_message_out(sysmsg)
    log_call("Party.approve", f"{p.title} · 通过 {m.nickname}")
    await broadcast_party(session, "approve", p, {"system_message": msg_out})
    await broadcast_room_message(party_id, msg_out, "system")
    return await party_out(session, p)


@router.post("/{party_id}/members/{member_id}/reject", response_model=dict)
async def reject_member(party_id: str, member_id: str, x_token: str = Header("", alias="X-User-Token"), session: AsyncSession = Depends(get_session)):
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "审批")
    m = (await session.execute(
        select(PartyMember).where(PartyMember.id == member_id, PartyMember.party_id == party_id, PartyMember.status == "pending")
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(404, "pending member not found")
    name = m.nickname
    await session.delete(m)
    sysmsg = PartyRoomMessage(
        party_id=party_id, nickname="系统通告", avatar="robot",
        content=f"❌ {name} 的加入申请未被通过", msg_type="system",
    )
    session.add(sysmsg)
    await session.commit()
    msg_out = room_message_out(sysmsg)
    await broadcast_party(session, "reject", p, {"system_message": msg_out})
    await broadcast_room_message(party_id, msg_out, "system")
    return await party_out(session, p)


@router.post("/{party_id}/members/{member_id}/kick", response_model=dict)
async def kick_member(party_id: str, member_id: str, x_token: str = Header("", alias="X-User-Token"), session: AsyncSession = Depends(get_session)):
    """发起人手动踢人（同样发全员可见系统提示）"""
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "踢人")
    m = (await session.execute(
        select(PartyMember).where(PartyMember.id == member_id, PartyMember.party_id == party_id)
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(404, "member not found")
    await _kick(session, p, [(m, ["发起人移除"])], "发起人移除成员")
    return await party_out(session, p)


@router.get("/{party_id}/room")
async def get_room_messages(party_id: str, limit: int = 100, session: AsyncSession = Depends(get_session)):
    """读取拼局独立聊天室历史（最新 limit 条，按时间正序）"""
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if p:
        await maybe_advance_phase(session, p)
    rows = (await session.execute(
        select(PartyRoomMessage).where(PartyRoomMessage.party_id == party_id)
        .order_by(PartyRoomMessage.created_at.desc()).limit(limit)
    )).scalars().all()
    return [room_message_out(m) for m in reversed(rows)]


@router.post("/{party_id}/room", response_model=dict)
async def post_room_message(party_id: str, payload: RoomChatSend, session: AsyncSession = Depends(get_session)):
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    content = (payload.content or "").strip()
    if not content:
        raise HTTPException(400, "empty message")
    msg = PartyRoomMessage(
        party_id=party_id, user_id=payload.user_id or "",
        nickname=payload.nickname or "匿名", avatar=payload.avatar or "fox",
        content=content, msg_type=payload.msg_type or "text",
    )
    session.add(msg)
    await session.commit()
    out = room_message_out(msg)
    log_call("Party.room", f"{p.title} · 房间消息")
    await broadcast_room_message(party_id, out)
    return out


# ==================== 赴约状态机动作 ====================

@router.post("/{party_id}/attendance/start-vote", response_model=dict)
async def start_attendance_vote(
    party_id: str,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """房主主动发起赴约投票（满员后即可，无需等8分钟）；需先验证手机号。"""
    from ..core.credit import VOTE_WINDOW_MIN
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "发起赴约投票")
    actor = await lookup_actor(x_token, session)
    if actor:
        require_verified(actor, "发起赴约投票")
    if p.status != "full":
        raise HTTPException(409, "拼局满员后才能发起赴约投票")
    phase = getattr(p, "attendance_phase", None) or PHASE_NONE
    if phase != PHASE_NONE:
        raise HTTPException(409, f"赴约流程已在进行（{phase}），不能重复发起")

    now = datetime.now()
    p.attendance_phase = PHASE_VOTING
    p.vote_started_at = now
    p.vote_deadline = now + timedelta(minutes=VOTE_WINDOW_MIN)
    rows = (await session.execute(select(PartyMember).where(PartyMember.party_id == party_id))).scalars().all()
    for m in _joined_members(p, rows):
        m.vote = "pending"
        m.arrived = False
        m.arrived_at = None
        m.verified = "pending"
    await session.commit()
    log_call("Attendance.startVote", f"{p.title} · 房主发起赴约投票（{VOTE_WINDOW_MIN}分钟窗口）")
    sysmsg = PartyRoomMessage(
        party_id=party_id, nickname="系统通告", avatar="robot",
        content=f"🗳️ 房主发起赴约投票，请在 {VOTE_WINDOW_MIN} 分钟内投票（全员赞成方可成团）", msg_type="system",
    )
    session.add(sysmsg)
    await session.commit()
    await broadcast_room_message(party_id, room_message_out(sysmsg), "system")
    await broadcast_party(session, "vote_start", p, {"vote_deadline": p.vote_deadline.isoformat()})
    out = await party_out(session, p)
    return out


@router.post("/{party_id}/attendance/vote", response_model=dict)
async def cast_attendance_vote(
    party_id: str,
    payload: VoteIn,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """成员投赞成/反对。全员赞成→进入赴约过程；任一反对→不成团。"""
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await maybe_advance_phase(session, p)
    if p.attendance_phase != PHASE_VOTING:
        raise HTTPException(409, "当前不在赴约投票阶段")
    now = datetime.now()
    if getattr(p, "vote_deadline", None) and now > p.vote_deadline:
        raise HTTPException(409, "投票窗口已截止")

    v = (payload.vote or "approve").strip().lower()
    if v not in ("approve", "reject"):
        raise HTTPException(400, "vote 只能是 approve 或 reject")
    uid = await _attendance_actor(x_token, payload.user_id or "", session)
    m = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party_id, PartyMember.user_id == uid,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(403, "你不是该拼局成员，不能投票")
    m.vote = v
    await session.commit()
    log_call("Attendance.vote", f"{p.title} · {m.nickname} 投 {'赞成' if v == 'approve' else '反对'}")
    await broadcast_party(session, "vote_cast", p, {"voter": m.nickname, "vote": v})

    # 判定是否可推进
    rows = (await session.execute(select(PartyMember).where(PartyMember.party_id == party_id))).scalars().all()
    decision = _vote_decision(_joined_members(p, rows))
    if decision == PHASE_ATTENDING:
        p.attendance_phase = PHASE_ATTENDING
        await session.commit()
        log_call("Attendance.passed", f"{p.title} · 全员赞成，进入赴约过程")
        sysmsg = PartyRoomMessage(
            party_id=party_id, nickname="系统通告", avatar="robot",
            content="✅ 全员投票通过，进入赴约过程！请各自到达目的地后点击「我已到达」，由发起人核验。", msg_type="system",
        )
        session.add(sysmsg)
        await session.commit()
        await broadcast_room_message(party_id, room_message_out(sysmsg), "system")
        await broadcast_party(session, "vote_passed", p)
    elif decision == "rejected":
        p.attendance_phase = PHASE_SETTLED
        extra = p.extra or {}
        extra["vote_failed_reason"] = "有成员投反对票，拼局未成团"
        p.extra = extra
        await session.commit()
        await broadcast_party(session, "vote_rejected", p, {"reason": "有成员反对，拼局未成团"})
    return await party_out(session, p)


@router.post("/{party_id}/attendance/kick-voter", response_model=dict)
async def kick_vote_failed_member(
    party_id: str,
    payload: dict,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """房主踢出未投票/投反对的成员：扣 10 信誉分，但不计入未赴约。"""
    from ..core.credit import (
        get_user, apply_penalty, PENALTY_VOTE_TIMEOUT, ATT_VOTE_KICKED,
    )
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "踢出未投票成员")
    actor = await lookup_actor(x_token, session)
    if actor:
        require_verified(actor, "踢出未投票成员")

    member_id = payload.get("member_id", "")
    m = (await session.execute(
        select(PartyMember).where(
            PartyMember.id == member_id, PartyMember.party_id == party_id,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(404, "member not found")
    # 只能踢投票未通过者（反对/未投），赞成者不能无故踢
    if (getattr(m, "vote", "") or "pending") == "approve":
        raise HTTPException(409, "该成员已投赞成票，不能以投票超时为由踢出")

    penalty = None
    user = await get_user(session, m.user_id)
    if user:
        r = apply_penalty(user, PENALTY_VOTE_TIMEOUT, f"赴约投票未通过被踢出「{p.title}」")
        penalty = {"deducted": r["deducted"], "credit": r["after"], "reason": r["reason"]}
    m.attendance = ATT_VOTE_KICKED
    m.status = "left"
    m.left_at = datetime.now()
    freed = m.seats or 1
    p.joined = max(0, (p.joined or 0) - freed)
    if p.status == "full" and p.joined < p.capacity:
        p.status = "open"
    await session.commit()

    sysmsg = PartyRoomMessage(
        party_id=party_id, nickname="系统通告", avatar="robot",
        content=f"⚠️ {m.nickname} 未在赴约投票中通过，已由房主移出（扣 {PENALTY_VOTE_TIMEOUT} 信誉分，不计未赴约）",
        msg_type="system",
    )
    session.add(sysmsg)
    await session.commit()
    log_call("Attendance.kickVoter", f"{p.title} · {m.nickname} 投票未通过被踢（不计未赴约）")
    await broadcast_room_message(party_id, room_message_out(sysmsg), "system")
    await broadcast_party(session, "vote_kick", p, {"member": m.nickname, "penalty": penalty})

    # 踢出后若剩余全员赞成 → 进入赴约；否则若已过截止也维持不成团
    rows = (await session.execute(select(PartyMember).where(PartyMember.party_id == party_id))).scalars().all()
    joined = _joined_members(p, rows)
    if joined and _vote_decision(joined) == PHASE_ATTENDING:
        p.attendance_phase = PHASE_ATTENDING
        await session.commit()
        await broadcast_party(session, "vote_passed", p)
    return {**(await party_out(session, p)), "penalty": penalty}


@router.post("/{party_id}/attendance/arrive", response_model=dict)
async def mark_arrived(
    party_id: str,
    payload: dict,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """成员自报已到达目的地（进入赴约过程后）。发起人随后审核真伪。"""
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    if getattr(p, "attendance_phase", None) != PHASE_ATTENDING:
        raise HTTPException(409, "当前不在赴约过程中")
    uid = await _attendance_actor(x_token, payload.get("user_id", "") or "", session)
    m = (await session.execute(
        select(PartyMember).where(
            PartyMember.party_id == party_id, PartyMember.user_id == uid,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(403, "你不是该拼局成员")
    m.arrived = True
    m.arrived_at = datetime.now()
    m.verified = "pending"   # 等发起人核验
    await session.commit()
    log_call("Attendance.arrive", f"{p.title} · {m.nickname} 自报到达，待核验")
    await broadcast_party(session, "arrive", p, {"member": m.nickname})
    return await party_out(session, p)


@router.post("/{party_id}/attendance/verify", response_model=dict)
async def verify_arrival(
    party_id: str,
    payload: VerifyArrivalIn,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """发起人核验到达：confirmed 真实赴约；rejected 判未赴约→扣15分并计入未赴约记录。需验证手机号。"""
    from ..core.credit import get_user, apply_penalty, PENALTY_NO_SHOW, ATT_NO_SHOW, ATT_ATTENDED
    p = (await session.execute(select(Party).where(Party.id == party_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(404, "party not found")
    await _assert_creator(x_token, p, session, "核验赴约")
    actor = await lookup_actor(x_token, session)
    if actor:
        require_verified(actor, "核验赴约")
    if getattr(p, "attendance_phase", None) != PHASE_ATTENDING:
        raise HTTPException(409, "当前不在赴约过程中")

    result = (payload.result or "").strip().lower()
    if result not in ("confirmed", "rejected"):
        raise HTTPException(400, "result 只能是 confirmed 或 rejected")
    m = (await session.execute(
        select(PartyMember).where(
            PartyMember.id == payload.member_id, PartyMember.party_id == party_id,
            PartyMember.status == "joined",
        )
    )).scalar_one_or_none()
    if not m:
        raise HTTPException(404, "member not found")
    if getattr(m, "verified", "pending") != "pending":
        raise HTTPException(409, "该成员已核验，不能重复操作")

    penalty = None
    if result == "confirmed":
        m.verified = "confirmed"
        m.attendance = ATT_ATTENDED
        m.checked_in_at = datetime.now()
        content = f"✅ {m.nickname} 赴约核验通过"
    else:
        m.verified = "rejected"
        m.attendance = ATT_NO_SHOW   # 计入未赴约记录
        user = await get_user(session, m.user_id)
        if user:
            r = apply_penalty(user, PENALTY_NO_SHOW, f"赴约核验未通过「{p.title}」")
            penalty = {"deducted": r["deducted"], "credit": r["after"], "reason": r["reason"]}
        content = f"❌ {m.nickname} 未真实赴约，核验未通过（扣 {PENALTY_NO_SHOW} 信誉分，计入未赴约）"
    await session.commit()

    sysmsg = PartyRoomMessage(
        party_id=party_id, nickname="系统通告", avatar="robot", content=content, msg_type="system",
    )
    session.add(sysmsg)
    await session.commit()
    log_call("Attendance.verify", f"{p.title} · {m.nickname} {result}")
    await broadcast_room_message(party_id, room_message_out(sysmsg), "system")
    await broadcast_party(session, "verify", p, {"member": m.nickname, "result": result, "penalty": penalty})

    # 全员核验完成 → 结算
    rows = (await session.execute(select(PartyMember).where(PartyMember.party_id == party_id))).scalars().all()
    joined = _joined_members(p, rows)
    if joined and all((getattr(x, "verified", "pending") or "pending") != "pending" for x in joined):
        p.attendance_phase = PHASE_SETTLED
        await session.commit()
        log_call("Attendance.settled", f"{p.title} · 全员核验完成，赴约结算")
        await broadcast_party(session, "settled", p)

    out = await party_out(session, p)
    out["penalty"] = penalty
    return out
