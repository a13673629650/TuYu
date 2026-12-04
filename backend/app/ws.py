"""WebSocket 端点：多人实时聊天 + 位置同步 + 场景订阅。"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.ext.asyncio import AsyncSession
from .core.wsmanager import manager
from .core.simulator import simulator
from .core.calllog import log_call
from .database import async_session
from .models import User, Message, PartyRoomMessage, PartyMember
from .core.auth import lookup_actor
from .core import channel_split
from sqlalchemy import select
import json
import time
import uuid
import random
from datetime import datetime

router = APIRouter()


async def _broadcast_occupants(party_id: str):
    """向房间内所有人推送当前在线占用者（成员/路人身份实时可见）"""
    occupants = manager.party_occupants(party_id)
    await manager.broadcast_party_room(party_id, {
        "type": "party_room",
        "payload": {
            "action": "occupants", "party_id": party_id,
            "occupants": occupants,
            "members": [o for o in occupants if o.get("role") == "member"],
            "passersby": [o for o in occupants if o.get("role") == "passerby"],
        },
        "ts": time.time(),
    })


@router.websocket("/ws/chat")
async def chat_ws(
    ws: WebSocket,
    channel: str = Query("星海广场·夜聊"),
    nickname: str = Query("匿名旅人"),
    avatar: str = Query("fox"),
    token: str = Query(""),
):
    # 有令牌则用服务端真实身份（防冒名 + 让位置/房间身份可关联 User.id）
    real_user = None
    if token:
        try:
            async with async_session() as s:
                real_user = await lookup_actor(token, s)
        except Exception:
            real_user = None
    if real_user:
        user = {
            "id": real_user.id,
            "nickname": real_user.nickname,
            "avatar": real_user.avatar,
            "color": real_user.color or "#22D3EE",
            "channel": channel,
            "lng": real_user.lng, "lat": real_user.lat,
            "verified": True,
            # 身份标签随头像展示（学生带学校 / 路人甲）
            "identity": real_user.identity or "passersby",
            "school": real_user.school or "",
        }
    else:
        user = {
            "id": uuid.uuid4().hex,
            "nickname": nickname,
            "avatar": avatar,
            "color": random.choice(["#22D3EE", "#C4B5FD", "#F9A8D4", "#6EE7B7"]),
            "channel": channel,
            "verified": False,
            "identity": "passersby", "school": "",
        }
    await manager.connect(ws, channel, user)
    log_call("WebSocket.connect", f"{nickname} 加入 {channel}")

    # 欢迎 + 当前在线
    await manager.send_one(ws, {
        "type": "hello",
        "payload": {"you": user, "members": manager.members(channel)},
        "ts": time.time(),
    })
    # 广播上线
    await manager.broadcast(channel, {
        "type": "presence",
        "payload": {"action": "join", "user": user, "members": manager.members(channel)},
        "ts": time.time(),
    }, exclude=ws)

    if not simulator.running:
        await simulator.start()

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            mtype = msg.get("type")

            if mtype == "chat":
                content = (msg.get("content") or "").strip()
                if not content:
                    continue
                out = {
                    "id": uuid.uuid4().hex,
                    "channel": channel,
                    "user_id": user["id"],
                    "nickname": user["nickname"],
                    "avatar": user["avatar"],
                    "content": content,
                    "msg_type": msg.get("msg_type", "text"),
                    "extra": msg.get("extra", {}),
                    # 发言位置快照：聊天栏显示「来自 xx 附近」+ 地图气泡定位到发言者
                    "lng": user.get("lng"), "lat": user.get("lat"),
                    "identity": user.get("identity", "passersby"),
                    "created_at": time.strftime("%H:%M:%S"),
                }
                # 落库
                try:
                    async with async_session() as s:
                        s.add(Message(**{k: v for k, v in out.items() if k != "created_at"}))
                        await s.commit()
                except Exception:
                    pass
                log_call("WebSocket.chat", f"{user['nickname']}: {content[:20]}")
                await manager.broadcast(channel, {"type": "chat", "payload": out, "ts": time.time()})
                # 回执给发送者（其他成员由 broadcast 收到，发送者需要确认）
                await manager.send_one(ws, {"type": "chat_ack", "payload": out, "ts": time.time()})

                # 频道自动分裂：以发言位置为中心，5km 内在线 >= 阈值 → 派生新频道；
                # 全员广播 channel_new，前端据此把新频道加进列表（约 500m 网格去重）。
                if user.get("lng") and user.get("lat"):
                    try:
                        new_ch = await channel_split.maybe_split(
                            channel, manager.members(channel), user["lng"], user["lat"],
                        )
                        if new_ch:
                            await manager.broadcast_all({
                                "type": "channel_new",
                                "payload": {"channel": new_ch, "from_channel": channel},
                                "ts": time.time(),
                            })
                            log_call("Channel.AutoSplit", f"{channel} → {new_ch['id']}（{new_ch['members']}人聚集）")
                    except Exception:
                        pass

            elif mtype == "location":
                user["lng"] = msg.get("lng", user.get("lng", 121.4737))
                user["lat"] = msg.get("lat", user.get("lat", 31.2304))
                loc = {"user_id": user["id"], "lng": user["lng"], "lat": user["lat"]}
                await manager.broadcast(channel, {
                    "type": "location", "payload": loc, "ts": time.time(),
                }, exclude=ws)

                # 同步刷新所在房间的占用者坐标 + 重播，拱桥连线跟随成员实时移动
                changed_rooms = manager.update_party_occupant_location(ws, user["id"], user["lng"], user["lat"])
                for pid in changed_rooms:
                    await _broadcast_occupants(pid)

                # 实时写回：更新该用户在所有已加入拼局的坐标快照，并广播刷新（距离实时化）
                try:
                    async with async_session() as s:
                        rows = (await s.execute(
                            select(PartyMember).where(
                                PartyMember.user_id == user["id"],
                                PartyMember.status == "joined",
                            )
                        )).scalars().all()
                        if rows:
                            for m in rows:
                                m.lng, m.lat = user["lng"], user["lat"]
                            await s.commit()
                            await manager.broadcast_all({
                                "type": "party_location",
                                "payload": {"user_id": user["id"], "lng": user["lng"], "lat": user["lat"]},
                                "ts": time.time(),
                            })
                except Exception:
                    pass

            elif mtype == "party_room_join":
                pid = msg.get("party_id")
                if pid:
                    # 成员/路人判定：按 user_id 查该局 joined 成员
                    role, member_id, seats = "passerby", "", 0
                    try:
                        async with async_session() as s:
                            m = (await s.execute(
                                select(PartyMember).where(
                                    PartyMember.party_id == pid,
                                    PartyMember.user_id == user["id"],
                                    PartyMember.status == "joined",
                                )
                            )).scalar_one_or_none()
                            if m:
                                role, member_id, seats = "member", m.id, m.seats or 1
                                # 进房签到：标记赴约（幂等，信用体系统计用）
                                if (m.attendance or "pending") == "pending":
                                    from .core.credit import ATT_ATTENDED
                                    m.attendance = ATT_ATTENDED
                                    m.checked_in_at = datetime.now()
                                    await s.commit()
                    except Exception:
                        pass
                    occupant = {
                        "id": user["id"], "nickname": user["nickname"], "avatar": user["avatar"],
                        "color": user.get("color", "#22D3EE"),
                        "role": role, "member_id": member_id, "seats": seats,
                        "verified": user.get("verified", False),
                        # 房间成员地图拱桥连线用：加入房间时的坐标快照
                        "lng": user.get("lng"), "lat": user.get("lat"),
                    }
                    await manager.party_join(ws, pid, occupant)
                    await manager.send_one(ws, {"type": "party_room_joined", "payload": {"party_id": pid, "you": occupant}, "ts": time.time()})
                    await _broadcast_occupants(pid)

            elif mtype == "party_room_leave":
                pid = msg.get("party_id")
                if pid:
                    await manager.party_leave(ws, pid)
                    await _broadcast_occupants(pid)

            elif mtype == "party_room_chat":
                pid = msg.get("party_id")
                content = (msg.get("content") or "").strip()
                if not pid or not content:
                    continue
                out = {
                    "id": uuid.uuid4().hex, "party_id": pid,
                    "user_id": user["id"], "nickname": user["nickname"],
                    "avatar": user["avatar"], "content": content,
                    "msg_type": "text",
                }
                try:
                    async with async_session() as s:
                        s.add(PartyRoomMessage(**out))
                        await s.commit()
                    out["created_at"] = time.strftime("%H:%M:%S")
                except Exception:
                    pass
                await manager.broadcast_party_room(pid, {
                    "type": "party_room",
                    "payload": {"action": "message", "party_id": pid, "message": out},
                    "ts": time.time(),
                })
                await manager.send_one(ws, {
                    "type": "party_room_ack",
                    "payload": {"party_id": pid, "message": out},
                    "ts": time.time(),
                })

            elif mtype == "heartbeat":
                # 心跳顺带回全量在线名单：客户端断线重连/漏收 presence 时能在 20s 内自愈，
                # 否则会出现「对面明明在线，我这显示 1 人」的陈旧名单。
                # 同时对齐身份/昵称/头像：连接建立时缓存的 user 是快照，
                # 用户中途改资料（如完成学生认证）后别人看到的标签不会变。
                if real_user:
                    try:
                        async with async_session() as s:
                            fresh = await s.get(User, real_user.id)
                        if fresh:
                            changed = False
                            for key, val in (
                                ("nickname", fresh.nickname),
                                ("avatar", fresh.avatar),
                                ("identity", fresh.identity or "passersby"),
                                ("school", fresh.school or ""),
                                ("color", fresh.color or user.get("color")),
                                ("lng", fresh.lng), ("lat", fresh.lat),
                            ):
                                if val is not None and user.get(key) != val:
                                    user[key] = val
                                    changed = True
                            if changed:
                                # 广播出去，让所有在线客户端立刻刷新头像标签
                                await manager.broadcast(channel, {
                                    "type": "presence",
                                    "payload": {"action": "update", "user": user,
                                                "members": manager.members(channel)},
                                    "ts": time.time(),
                                })
                                for pid in [p for p, subs in manager.party_rooms.items() if ws in subs]:
                                    await _broadcast_occupants(pid)
                    except Exception:
                        pass
                await manager.send_one(ws, {
                    "type": "heartbeat",
                    "payload": {"members": manager.members(channel)},
                    "ts": time.time(),
                })

    except WebSocketDisconnect:
        pass
    finally:
        # 记录该连接订阅过哪些房间，断开后逐个清理并通知
        left_rooms = [pid for pid, subs in manager.party_rooms.items() if ws in subs]
        await manager.disconnect(ws, channel)
        for pid in left_rooms:
            await _broadcast_occupants(pid)
        await manager.broadcast(channel, {
            "type": "presence",
            "payload": {"action": "leave", "user": user, "members": manager.members(channel)},
            "ts": time.time(),
        })
