"""附近频道：按用户坐标逆地理拿城市 + 周边真实地标，动态生成频道。
断网/无 Key 时降级为城市占位频道，保证前端永远有频道可切。
"""
import math
from fastapi import APIRouter
from ..core import amap
from ..core import channel_split
from ..core.calllog import log_call

router = APIRouter(prefix="/api/channels", tags=["channels"])

# 频道后缀轮换：让同一个城市也有多个氛围频道
_SUFFIX = ["·夜聊", "·逛吃", "·夜景局", "·徒步", "·约局"]


def _dist_m(lng1, lat1, lng2, lat2):
    """Haversine 距离（米）"""
    R = 6371000
    rad = math.pi / 180
    dlat = (lat2 - lat1) * rad
    dlng = (lng2 - lng1) * rad
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dlng / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _fmt_dist(m):
    if m < 1000:
        return f"{int(m / 10) * 10}m"
    return f"{m / 1000:.1f}km"


@router.get("/nearby")
async def nearby_channels(lng: float, lat: float):
    """按坐标生成附近频道：城市名 + 周边真实地标。"""
    city = ""
    # 1. 逆地理拿城市
    try:
        rg = await amap.geocode_reverse(lng, lat)
        comp = ((rg.get("regeocode") or {}).get("addressComponent") or {})
        city = comp.get("city") or comp.get("province") or ""
        if isinstance(city, list):
            city = ""
    except Exception:
        pass

    # 2. 周边地标搜索（真实高德调用）
    channels = []
    try:
        data = await amap.poi_search("广场 步行街 公园 商圈", f"{lng},{lat}", 4000, "")
        if str(data.get("status")) == "1":
            for i, it in enumerate((data.get("pois") or [])[:5]):
                name = (it.get("name") or "").strip()
                pos = (it.get("location") or "").split(",")
                if not name or len(pos) != 2:
                    continue
                try:
                    clng, clat = float(pos[0]), float(pos[1])
                except Exception:
                    continue
                ch_name = name + _SUFFIX[i % len(_SUFFIX)]
                channels.append({
                    "id": ch_name,
                    "name": ch_name,
                    "center": [clng, clat],
                    "radius": _fmt_dist(_dist_m(lng, lat, clng, clat)),
                    "amap_id": it.get("id", ""),
                })
    except Exception:
        pass

    log_call("AMap.Web.Channel.Gen", f"city={city or '未知'} landmarks={len(channels)}")

    # 3. 降级：没搜到地标就用城市名造通用频道，保证 UI 不空
    #    这类占位频道要打上 degraded 标记 —— 前端不能拿它覆盖真实地标频道，
    #    否则两个用户会各自落进「郑州·夜聊」这类占位频道，彼此收不到消息。
    degraded = not channels
    if degraded:
        base = city or "附近"
        channels = [
            {"id": f"{base}·夜聊", "name": f"{base}·夜聊", "center": [lng, lat], "radius": "附近"},
            {"id": f"{base}·逛吃", "name": f"{base}·逛吃", "center": [lng, lat], "radius": "2km"},
            {"id": f"{base}·约局", "name": f"{base}·约局", "center": [lng, lat], "radius": "5km"},
        ]

    # 4. 合并已自动派生的动态频道（进程内注册表），放在列表前面优先展示
    dynamic = channel_split.dynamic_channels()
    if dynamic:
        ids = {c["id"] for c in channels}
        channels = [c for c in dynamic if c["id"] not in ids] + channels

    return {"city": city, "channels": channels, "source": "amap" if city else "fallback",
            "degraded": degraded}


@router.get("/dynamic")
async def dynamic_channels():
    """当前已自动派生的频道（调试/前端增量用）。"""
    return {"channels": channel_split.dynamic_channels()}


@router.post("/reset-split")
async def reset_split():
    """清空自动分裂注册表（演示重来用）。"""
    channel_split.reset()
    log_call("Channel.Reset", "清空自动派生频道")
    return {"ok": True}
