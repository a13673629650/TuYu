"""高德 Web 服务代理：所有 Key 仅在后端使用，前端零暴露。
真实调用记录写入内存计数器，供能力清单举证。
"""
import httpx
from ..config import settings
from .calllog import log_call

REST = "https://restapi.amap.com/v3"


async def poi_search(keywords: str, location: str = "121.4737,31.2304", radius: int = 3000, types: str = "") -> dict:
    """高德 POI 搜索：真实景点/美食/商城数据"""
    params = {
        "key": settings.AMAP_WEB_KEY, "keywords": keywords, "location": location,
        "radius": radius, "types": types, "offset": 20, "page": 1, "extensions": "base",
    }
    log_call("AMap.Web.POI.Search", f"keywords={keywords} location={location}")
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{REST}/place/text", params=params)
        return r.json()


async def geocode_reverse(lng: float, lat: float) -> dict:
    """逆地理编码：坐标 -> 地址"""
    params = {"key": settings.AMAP_WEB_KEY, "location": f"{lng},{lat}", "extensions": "base"}
    log_call("AMap.Web.Geocode.Reverse", f"{lng},{lat}")
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{REST}/geocode/regeo", params=params)
        return r.json()


async def direction_walking(origin: str, destination: str) -> dict:
    """步行路径规划"""
    params = {"key": settings.AMAP_WEB_KEY, "origin": origin, "destination": destination}
    log_call("AMap.Web.Direction.Walking", f"{origin} -> {destination}")
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{REST}/direction/walking", params=params)
        return r.json()


async def ip_location(ip: str = "") -> dict:
    """IP 定位"""
    params = {"key": settings.AMAP_WEB_KEY, "ip": ip}
    log_call("AMap.Web.IPLocation", f"ip={ip or 'auto'}")
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.get(f"{REST}/ip", params=params)
        return r.json()
