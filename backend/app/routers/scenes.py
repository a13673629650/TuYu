import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..database import get_session
from ..models import ScenePOI, ParkingSlot, QueueTicket
from ..schemas import POIOut, QueueJoin, ParkingOut
from ..core import amap
from ..core.simulator import simulator
from ..core.calllog import log_call

router = APIRouter(prefix="/api/scenes", tags=["scenes"])

# 分类 → 高德搜索关键词 + 类型码
CATEGORY_QUERY = {
    "scenic": ("景点", "110000"),
    "food": ("美食", "050000"),
    "mall": ("商场", "060000"),
    # 高德停车场类型码 150500 实测返回空；纯关键词"停车场"能命中，故留空走关键词
    "parking": ("停车场", ""),
}

# 上海人民广场周边种子 POI（高德坐标 GCJ-02）
SEED_POIS = [
    dict(name="上海博物馆", category="scenic", lng=121.4705, lat=31.2276, rating=4.8,
         address="黄浦区人民大道201号", meta=dict(heat="热门", visit="2.1万人次/周", tag="历史人文")),
    dict(name="南京东路步行街", category="scenic", lng=121.4782, lat=31.2345, rating=4.7,
         address="黄浦区南京东路", meta=dict(heat="爆满", visit="日均12万人次", tag="城市地标")),
    dict(name="外滩观景平台", category="scenic", lng=121.4900, lat=31.2360, rating=4.9,
         address="黄浦区中山东一路", meta=dict(heat="热门", visit="夜景绝佳", tag="必打卡")),
    dict(name="新世界城", category="mall", lng=121.4692, lat=31.2340, rating=4.5,
         address="黄浦区南京西路2-68号", meta=dict(floors=10, tag="购物综合体")),
    dict(name="来福士广场", category="mall", lng=121.4730, lat=31.2320, rating=4.6,
         address="黄浦区西藏中路268号", meta=dict(floors=8, tag="潮流商圈")),
    dict(name="南翔馒头店", category="food", lng=121.4790, lat=31.2330, rating=4.6,
         address="黄浦区豫园路85号", meta=dict(cuisine="本帮小吃", price="¥45/人", tag="老字号")),
    dict(name="新吉士酒楼", category="food", lng=121.4750, lat=31.2290, rating=4.7,
         address="黄浦区淮海中路", meta=dict(cuisine="本帮菜", price="¥120/人", tag="排队名店")),
    dict(name="人民广场地下停车场", category="parking", lng=121.4745, lat=31.2285, rating=4.2,
         address="黄浦区人民大道", meta=dict(total=320, price=10.0)),
    dict(name="来福士广场停车场", category="parking", lng=121.4735, lat=31.2315, rating=4.3,
         address="黄浦区西藏中路", meta=dict(total=500, price=12.0)),
]


@router.post("/seed")
async def seed(session: AsyncSession = Depends(get_session)):
    """初始化场景种子数据（幂等）"""
    existing = await session.execute(select(ScenePOI).limit(1))
    if existing.scalar_one_or_none():
        pois = (await session.execute(select(ScenePOI))).scalars().all()
        await _bind_simulator(session, pois)
        return {"status": "exists", "count": len(pois)}

    for d in SEED_POIS:
        poi = ScenePOI(**d)
        session.add(poi)
        await session.flush()
        if d["category"] == "parking":
            total = d["meta"]["total"]
            slot = ParkingSlot(poi_id=poi.id, total=total, available=int(total * 0.35),
                               price_per_hour=d["meta"]["price"])
            session.add(slot)
        if d["category"] == "food":
            simulator.bind_queue(poi.id, 8)
    await session.commit()

    pois = (await session.execute(select(ScenePOI))).scalars().all()
    await _bind_simulator(session, pois)
    return {"status": "seeded", "count": len(pois)}


async def _bind_simulator(session, pois):
    for p in pois:
        if p.category == "parking":
            r = await session.execute(select(ParkingSlot).where(ParkingSlot.poi_id == p.id))
            slot = r.scalar_one_or_none()
            if slot:
                simulator.bind_parking(p.id, slot.total, slot.available)
        if p.category == "food":
            simulator.bind_queue(p.id, 8)


@router.get("/pois", response_model=list[POIOut])
async def list_pois(category: str = None, session: AsyncSession = Depends(get_session)):
    q = select(ScenePOI)
    if category:
        q = q.where(ScenePOI.category == category)
    r = await session.execute(q)
    return r.scalars().all()


@router.get("/pois/{poi_id}/parking", response_model=ParkingOut)
async def get_parking(poi_id: str, session: AsyncSession = Depends(get_session)):
    r = await session.execute(select(ParkingSlot).where(ParkingSlot.poi_id == poi_id))
    slot = r.scalar_one_or_none()
    if not slot:
        raise HTTPException(404, "no parking slot")
    return slot


@router.post("/queue/join", response_model=dict)
async def queue_join(payload: QueueJoin, session: AsyncSession = Depends(get_session)):
    r = await session.execute(select(ScenePOI).where(ScenePOI.id == payload.poi_id))
    poi = r.scalar_one_or_none()
    if not poi:
        raise HTTPException(404, "poi not found")
    waiting = (await session.execute(
        select(QueueTicket).where(QueueTicket.poi_id == payload.poi_id, QueueTicket.status == "waiting")
    )).scalars().all()
    ticket_no = len(waiting) + 1
    ticket = QueueTicket(
        poi_id=payload.poi_id, user_id="anon", nickname="你",
        party_size=payload.party_size, ticket_no=ticket_no,
    )
    session.add(ticket)
    await session.commit()
    simulator.bind_queue(payload.poi_id, ticket_no)
    return {"ticket_no": ticket_no, "waiting": ticket_no,
            "wait_min": ticket_no * 3, "poi_name": poi.name}


@router.get("/nearby", response_model=list[POIOut])
async def nearby_pois(lng: float, lat: float, session: AsyncSession = Depends(get_session)):
    """按当前坐标拉真实周边 POI（景点/美食/商场/停车），幂等落库并绑定模拟器。
    这是"场景随定位变"的核心：用户到哪个城市，地图就展示哪里的真实场景。
    高德调用失败时降级为按坐标平移的种子数据，保证 UI 不空。"""
    pois = []
    location = f"{lng},{lat}"
    ok_any = False
    for category, (keywords, typecode) in CATEGORY_QUERY.items():
        try:
            data = await amap.poi_search(keywords, location, 3000, typecode)
            if str(data.get("status")) != "1":
                continue
            ok_any = True
            for it in (data.get("pois") or [])[:4]:
                pos = (it.get("location") or "").split(",")
                if len(pos) != 2:
                    continue
                try:
                    plat, plng = float(pos[1]), float(pos[0])
                except Exception:
                    continue
                amap_id = it.get("id", "")
                # 用高德 ID 做幂等键：同一地点反复定位不会重复入库
                r = await session.execute(select(ScenePOI).where(ScenePOI.amap_id == amap_id)) if amap_id else None
                poi = r.scalar_one_or_none() if r else None
                if not poi:
                    poi = ScenePOI(name=(it.get("name") or "未命名")[:128], category=category,
                                   lng=plng, lat=plat, amap_id=amap_id)
                    session.add(poi)
                    await session.flush()
                else:
                    poi.name = (it.get("name") or poi.name)[:128]
                    poi.lng, poi.lat = plng, plat
                poi.address = (it.get("address") or "")[:255]
                # 把高德场景信息塞进 meta，前端弹层可直接展示
                meta = {"tag": it.get("type", ""), "tel": it.get("tel", ""), "real": True}
                if category == "parking":
                    meta.update(total=200, price=8.0)
                if category == "food":
                    meta.update(cuisine=it.get("type", ""), price="¥—")
                poi.meta = meta
                pois.append(poi)
        except Exception:
            continue
    if ok_any and pois:
        await session.commit()
        # 绑定排队/停车模拟器，让真实 POI 也能排队/看车位
        for p in pois:
            if p.category == "parking":
                existing = await session.execute(select(ParkingSlot).where(ParkingSlot.poi_id == p.id))
                if not existing.scalar_one_or_none():
                    session.add(ParkingSlot(poi_id=p.id, total=200, available=70, price_per_hour=8.0))
            if p.category == "food":
                simulator.bind_queue(p.id, 6)
        await session.commit()
        await _bind_simulator(session, pois)
        log_call("AMap.Web.Nearby.POI", f"lng={lng} lat={lat} count={len(pois)}")
        return pois

    # 降级：把上海种子平移到用户当前坐标附近（相对偏移保留），保证地图不空
    base_lng, base_lat = 121.4737, 31.2304
    fallback = []
    for d in SEED_POIS:
        meta = dict(d["meta"])
        meta["fallback"] = True
        fallback.append(POIOut(
            id="fb_" + d["name"], name=d["name"], category=d["category"],
            lng=lng + (d["lng"] - base_lng), lat=lat + (d["lat"] - base_lat),
            address=d["address"], rating=d["rating"], meta=meta,
        ))
    log_call("AMap.Web.Nearby.Fallback", f"lng={lng} lat={lat} 使用种子平移")
    return fallback


@router.get("/search/amap")
async def search_amap(keywords: str, location: str = "121.4737,31.2304", radius: int = 3000):
    """透传高德 POI 搜索（真实能力调用，前端展示用）"""
    return await amap.poi_search(keywords, location, radius)


@router.get("/reverse/{lng}/{lat}")
async def reverse_geo(lng: float, lat: float):
    return await amap.geocode_reverse(lng, lat)


@router.get("/direction")
async def direction(origin: str, destination: str):
    return await amap.direction_walking(origin, destination)


@router.get("/ip-location")
async def ip_location(request: Request):
    """服务端 IP 定位兜底：浏览器定位被拒时用请求方公网 IP 反查城市坐标。
    本地/局域网访问时 ip 为 127.0.0.1，高德按出口公网 IP 归属地返回。"""
    client_ip = request.client.host if request.client else ""
    # 局域网/回环地址交给高德按其公网出口 IP 判定，不要传内网 IP
    if not client_ip or client_ip.startswith(("127.", "192.168.", "10.", "172.")):
        client_ip = ""
    data = await amap.ip_location(client_ip)
    # 高德 IP 定位返回 adcode + 中心点，解析成统一结构
    try:
        pos = (data.get("location") or "").split(",")
        if len(pos) == 2 and data.get("status") == "1":
            return {"ok": True, "lng": float(pos[0]), "lat": float(pos[1]),
                    "province": data.get("province", ""), "city": data.get("city", ""),
                    "ip": client_ip}
    except Exception:
        pass
    return {"ok": False, "info": data.get("info", "ip location failed"), "ip": client_ip}
