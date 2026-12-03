"""附近频道自动分裂：以发言位置为中心，半径内在线人数达阈值即派生新频道。

规则（对齐需求）：
- 以「每个发言的位置」为中心，CHANNEL_SPLIT_RADIUS_KM(默认5km) 内在线人数 >= CHANNEL_SPLIT_MIN(默认10)
  → 自动创建一个以该位置地标命名的新频道，发言者所在人群可分流过去。
- 去重：同一个人流聚集点（约 500m 网格）只自动建一次；已有频道覆盖该点时不再重复建。
- 断网/逆地理失败时用「XX·聚集点N」占位命名，不阻塞主流程。

纯内存注册表（进程级），重启清空；演示够用。返回结构供 WS 广播 channel_new 事件。
"""
import math
from typing import Dict, List, Optional
from ..config import settings
from . import amap

# 动态派生频道注册表：id -> channel dict（含 center / radius / source / from_channel）
_dynamic: Dict[str, dict] = {}
# 已触发分裂的聚集点网格：key -> channel id（约 500m 网格，防重复建）
_split_points: Dict[str, str] = {}


def _haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    R = 6371.0
    rad = math.pi / 180
    dlat = (lat2 - lat1) * rad
    dlng = (lng2 - lng1) * rad
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dlng / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _grid_key(lng: float, lat: float) -> str:
    """约 500m 网格：0.005 度经纬度。"""
    return f"{round(lng / 0.005)},{round(lat / 0.005)}"


def nearby_count(members: List[dict], lng: float, lat: float, radius_km: Optional[float] = None) -> int:
    """统计给定坐标半径内的在线成员数（含坐标者）。"""
    r = radius_km if radius_km is not None else settings.CHANNEL_SPLIT_RADIUS_KM
    n = 0
    for m in members or []:
        try:
            mlng, mlat = float(m.get("lng")), float(m.get("lat"))
        except (TypeError, ValueError):
            continue
        if _haversine_km(mlng, mlat, lng, lat) <= r:
            n += 1
    return n


async def _place_name(lng: float, lat: float) -> str:
    """逆地理取周边地标作为频道名；失败降级为坐标描述。"""
    try:
        rg = await amap.geocode_reverse(lng, lat)
        comp = ((rg.get("regeocode") or {}).get("addressComponent") or {})
        city = comp.get("city") or comp.get("province") or ""
        if isinstance(city, list):
            city = ""
        street = (comp.get("streetNumber") or {}).get("street") or ""
        if street:
            return f"{city}{street}" if city else street
        if city:
            return city
    except Exception:
        pass
    return f"{lng:.3f},{lat:.3f}"


async def maybe_split(from_channel: str, members: List[dict], speaker_lng: float, speaker_lat: float) -> Optional[dict]:
    """发言后检查是否需要在发言位置派生新频道。满足条件返回新频道 dict，否则 None。"""
    try:
        lng, lat = float(speaker_lng), float(speaker_lat)
    except (TypeError, ValueError):
        return None

    count = nearby_count(members, lng, lat)
    if count < settings.CHANNEL_SPLIT_MIN:
        return None

    grid = _grid_key(lng, lat)
    if grid in _split_points:
        return None  # 该聚集点已建过

    name_base = await _place_name(lng, lat)
    ch_id = f"{name_base}·实时聚集"
    seq = 2
    while ch_id in _dynamic or ch_id == from_channel:
        ch_id = f"{name_base}·聚集{seq}"
        seq += 1

    channel = {
        "id": ch_id,
        "name": ch_id,
        "center": [lng, lat],
        "radius": f"{settings.CHANNEL_SPLIT_RADIUS_KM:g}km",
        "source": "auto_split",
        "from_channel": from_channel,
        "members": count,
    }
    _dynamic[ch_id] = channel
    _split_points[grid] = ch_id
    return channel


def dynamic_channels() -> List[dict]:
    return list(_dynamic.values())


def reset() -> None:
    """测试/重播种用：清空动态频道注册表。"""
    _dynamic.clear()
    _split_points.clear()
