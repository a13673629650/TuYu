"""WebSocket 连接管理：按频道分组的多人实时广播。"""
from fastapi import WebSocket
from collections import defaultdict
from typing import Dict, List
import json
import asyncio
import time


class ConnectionManager:
    def __init__(self):
        # channel -> {websocket: user_info}
        self.rooms: Dict[str, Dict[WebSocket, dict]] = defaultdict(dict)
        # party_id -> {websocket: user_info}：拼局聊天房订阅者（含身份，用于区分成员/路人）
        self.party_rooms: Dict[str, Dict[WebSocket, dict]] = defaultdict(dict)
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket, channel: str, user: dict):
        await ws.accept()
        async with self._lock:
            self.rooms[channel][ws] = user

    async def disconnect(self, ws: WebSocket, channel: str):
        async with self._lock:
            self.rooms[channel].pop(ws, None)
            if not self.rooms[channel]:
                self.rooms.pop(channel, None)
            # 该连接退订所有拼局房间
            for pid in list(self.party_rooms.keys()):
                self.party_rooms[pid].discard(ws)
                if not self.party_rooms[pid]:
                    self.party_rooms.pop(pid, None)

    async def party_join(self, ws: WebSocket, party_id: str, user: dict):
        async with self._lock:
            self.party_rooms[party_id][ws] = user

    async def party_leave(self, ws: WebSocket, party_id: str):
        async with self._lock:
            self.party_rooms.get(party_id, {}).pop(ws, None)
            if not self.party_rooms.get(party_id):
                self.party_rooms.pop(party_id, None)

    def party_occupants(self, party_id: str) -> List[dict]:
        """房间内实时在线的人（含身份标记 role/member_id 由 ws 入口写入）"""
        return list(self.party_rooms.get(party_id, {}).values())

    def update_party_occupant_location(self, ws: WebSocket, user_id: str, lng: float, lat: float) -> List[str]:
        """成员位置变动时，同步刷新其所在所有房间的坐标快照；返回被更新的 party_id 列表"""
        changed = []
        for pid, subs in self.party_rooms.items():
            occupant = subs.get(ws)
            if occupant and occupant.get("id") == user_id:
                occupant["lng"] = lng
                occupant["lat"] = lat
                changed.append(pid)
        return changed

    async def broadcast_party_room(self, party_id: str, message: dict):
        """向订阅某拼局房间的人广播（独立聊天线，不串房）"""
        data = json.dumps(message, ensure_ascii=False)
        targets = list(self.party_rooms.get(party_id, {}).keys())
        await asyncio.gather(*[self._safe_send(ws, data) for ws in targets], return_exceptions=True)

    async def broadcast_all(self, message: dict):
        """向所有在线频道广播（全员可见的系统提示用）"""
        data = json.dumps(message, ensure_ascii=False)
        targets = [ws for room in self.rooms.values() for ws in room.keys()]
        await asyncio.gather(*[self._safe_send(ws, data) for ws in targets], return_exceptions=True)

    def members(self, channel: str) -> List[dict]:
        return [u for u in self.rooms.get(channel, {}).values()]

    async def broadcast(self, channel: str, message: dict, exclude: WebSocket = None):
        """向频道内所有人广播（可排除发送者）"""
        data = json.dumps(message, ensure_ascii=False)
        targets = [ws for ws in self.rooms.get(channel, {}).keys() if ws != exclude]
        results = await asyncio.gather(
            *[self._safe_send(ws, data) for ws in targets],
            return_exceptions=True,
        )
        # 清理失效连接
        dead = [ws for ws, r in zip(targets, results) if r is False]
        for ws in dead:
            self.rooms.get(channel, {}).pop(ws, None)

    async def send_one(self, ws: WebSocket, message: dict):
        try:
            await ws.send_text(json.dumps(message, ensure_ascii=False))
            return True
        except Exception:
            return False

    async def _safe_send(self, ws: WebSocket, data: str) -> bool:
        try:
            await ws.send_text(data)
            return True
        except Exception:
            return False

    def stats(self) -> dict:
        return {
            "total_connections": sum(len(v) for v in self.rooms.values()),
            "channels": {ch: len(v) for ch, v in self.rooms.items()},
        }


manager = ConnectionManager()
