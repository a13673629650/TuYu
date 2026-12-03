"""场景动态模拟器：周期性生成排队/车位/人流变化，通过 WebSocket 推送。
真实数据源接入后可直接替换本模块，接口不变。
"""
import asyncio
import random
import math
import time
from .wsmanager import manager
from .calllog import log_call

# 上海人民广场/南京路一带坐标
HEAT_CENTERS = [
    (121.4737, 31.2304, "人民广场", 90),
    (121.4780, 31.2330, "南京东路步行街", 100),
    (121.4700, 31.2280, "上海博物馆", 65),
    (121.4810, 31.2270, "外滩观景台", 85),
    (121.4690, 31.2340, "新世界城", 70),
]


class SceneSimulator:
    def __init__(self):
        self.task = None
        self.running = False
        self.tick = 0
        self.parking_state = {}  # poi_id -> {total, available}
        self.queue_state = {}    # poi_id -> waiting_count

    def bind_parking(self, poi_id: str, total: int, available: int):
        self.parking_state[poi_id] = {"total": total, "available": available}

    def bind_queue(self, poi_id: str, waiting: int):
        self.queue_state[poi_id] = waiting

    async def start(self):
        if self.running:
            return
        self.running = True
        self.task = asyncio.create_task(self._loop())

    async def stop(self):
        self.running = False
        if self.task:
            self.task.cancel()

    async def _loop(self):
        while self.running:
            try:
                await self._emit_heat()
                await self._emit_parking()
                await self._emit_queue()
                self.tick += 1
            except Exception:
                pass
            await asyncio.sleep(5)  # 每 5 秒一轮场景刷新

    async def _emit_heat(self):
        """人流热力：以中心点 + 随机抖动生成采样点"""
        points = []
        phase = self.tick * 0.3
        for lng, lat, name, base in HEAT_CENTERS:
            for _ in range(6):
                a = random.random() * math.pi * 2
                r = random.random() * 0.0016
                weight = int(base * (0.7 + 0.3 * math.sin(phase + random.random())) * random.uniform(0.6, 1.1))
                points.append({
                    "lng": round(lng + math.cos(a) * r, 6),
                    "lat": round(lat + math.sin(a) * r, 6),
                    "weight": max(10, weight),
                    "area": name,
                })
        log_call("AMap.HeatMap", f"推送 {len(points)} 个人流采样点")
        await self._broadcast_all({"type": "scene", "payload": {"subtype": "heat", "points": points, "tick": self.tick}})

    async def _emit_parking(self):
        for poi_id, st in self.parking_state.items():
            delta = random.randint(-4, 5)
            st["available"] = max(0, min(st["total"], st["available"] + delta))
            await self._broadcast_all({
                "type": "scene",
                "payload": {"subtype": "parking", "poi_id": poi_id, **st},
            })

    async def _emit_queue(self):
        for poi_id, waiting in self.queue_state.items():
            delta = random.randint(-2, 2)
            waiting = max(0, waiting + delta)
            self.queue_state[poi_id] = waiting
            await self._broadcast_all({
                "type": "scene",
                "payload": {
                    "subtype": "queue", "poi_id": poi_id, "waiting": waiting,
                    "wait_min": waiting * 3 + random.randint(0, 5),
                },
            })

    async def _broadcast_all(self, message: dict):
        import json
        data = json.dumps(message, ensure_ascii=False)
        for ch in list(manager.rooms.keys()):
            for ws in list(manager.rooms.get(ch, {}).keys()):
                try:
                    await ws.send_text(data)
                except Exception:
                    pass


simulator = SceneSimulator()
