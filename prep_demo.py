# -*- coding: utf-8 -*-
"""为双客户端演示准备真实数据：
1) 清理上一轮演示账号/拼局
2) 两个账号走 /api/users/join 真实注册
3) 走 /api/auth/* 真实绑定手机号（验证码行由测试夹具写入，避免向陌生人发真短信）
4) A 发起真实拼局，B 真实加入 → 满员
输出 demo_state.json 供 capture 脚本使用
"""
import asyncio, json, os, sys, urllib.request, urllib.error, uuid
from datetime import datetime, timedelta

BASE = "http://127.0.0.1:8000"
DSN = "postgresql://mappulse:mappulse_dev_pwd@localhost:5432/mappulse"

A = dict(nickname="陈屿", avatar="fox", lng=113.6182, lat=34.7518,
         age=24, gender="male", zodiac="天蝎座", resident="longterm",
         identity="student", school="郑州大学", phone="13600009651")
B = dict(nickname="小满", avatar="cat", lng=113.6342, lat=34.7402,
         age=22, gender="female", zodiac="双鱼座", resident="local",
         identity="passersby", school="", phone="13600009652")

PARTY = dict(title="德化街·夜市拼桌", type="food_combo", capacity=2,
             lng=113.6262, lat=34.7462, poi_name="德化步行街·夜市摊",
             aa_total=128, smoking=False, mode="realtime", duration_h=2,
             extra={"套餐名": "双人烤鱼套餐", "口味偏好": "微辣"})


def call(path, method="GET", body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-User-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


async def db_cleanup():
    import asyncpg
    c = await asyncpg.connect(DSN)
    phones = [A["phone"], B["phone"]]
    uids = [r["id"] for r in await c.fetch("select id from users where nickname = any($1::text[]) or phone = any($2::text[])", [A["nickname"], B["nickname"]], phones)]
    pids = []
    if uids:
        pids = [r["id"] for r in await c.fetch("select id from parties where creator_id = any($1::text[])", uids)]
        for pid in pids:
            await c.execute("delete from party_room_messages where party_id=$1", pid)
            await c.execute("delete from party_members where party_id=$1", pid)
            await c.execute("delete from parties where id=$1", pid)
        await c.execute("delete from party_members where user_id = any($1::text[])", uids)
        await c.execute("delete from messages where user_id = any($1::text[])", uids)
        await c.execute("delete from phone_codes where phone = any($1::text[])", phones)
        await c.execute("delete from users where id = any($1::text[])", uids)
    # 同名旧局（上一轮残留）
    old = [r["id"] for r in await c.fetch("select id from parties where title=$1", PARTY["title"])]
    for pid in old:
        await c.execute("delete from party_room_messages where party_id=$1", pid)
        await c.execute("delete from party_members where party_id=$1", pid)
        await c.execute("delete from parties where id=$1", pid)
    await c.close()
    return {"users": len(uids), "parties": len(pids) + len(old)}


async def seed_code(phone, code="123456"):
    import asyncpg
    c = await asyncpg.connect(DSN)
    await c.execute(
        "insert into phone_codes (id, phone, code, expires_at, attempts, used, created_at) values ($1,$2,$3,$4,0,false,$5)",
        uuid.uuid4().hex, phone, code, datetime.now() + timedelta(minutes=5), datetime.now(),
    )
    await c.close()


def make_user(spec):
    st, u = call("/api/users/join", "POST", {
        "nickname": spec["nickname"], "avatar": spec["avatar"],
        "lng": spec["lng"], "lat": spec["lat"], "channel": "德化步行街·夜聊",
        "age": spec["age"], "gender": spec["gender"], "zodiac": spec["zodiac"],
        "resident": spec["resident"], "identity": spec["identity"], "school": spec["school"],
    })
    if st != 200:
        raise SystemExit(f"join failed {spec['nickname']}: {st} {u}")
    return u


async def main():
    print("cleanup", await db_cleanup())
    ua, ub = make_user(A), make_user(B)

    # 真实走一遍手机号绑定流程
    out = {}
    for spec, u in ((A, ua), (B, ub)):
        await seed_code(spec["phone"])
        st, r = call("/api/auth/verify-code", "POST", {"phone": spec["phone"], "code": "123456"}, token=u["token"])
        if st != 200:
            raise SystemExit(f"verify failed {spec['nickname']}: {st} {r}")
        out[spec["nickname"]] = {"id": r["user"]["id"], "token": r["token"],
                                 "phone_verified": r["phone_verified"], "restored": r["restored"]}
        print("verified", spec["nickname"], r["phone_verified"], r["user"]["id"][:8])

    a = out[A["nickname"]]
    b = out[B["nickname"]]

    # 演示夹具：清掉画像冷却时间戳，让视频里「现场改学生身份」这一步不被 30s 冷却拦
    import asyncpg
    c = await asyncpg.connect(DSN)
    await c.execute("update users set profile_updated_at = null where id = any($1::text[])", [a["id"], b["id"]])
    await c.close()

    st, party = call("/api/parties", "POST", dict(PARTY, lng=PARTY["lng"], lat=PARTY["lat"]), token=a["token"])
    if st != 200:
        raise SystemExit(f"create party failed {st} {party}")
    print("party", party["id"], party["title"], party["capacity"], "joined", party["joined"])
    # B 不预加入：视频里由 B 客户端走真实 joinParty 现场加入（1/2 → 2/2 成团）

    st, after = call(f"/api/parties/{party['id']}", token=a["token"]) if False else (0, None)
    st2, lst = call("/api/parties?lng=113.6262&lat=34.7462")
    cur = next((p for p in lst if p["id"] == party["id"]), {})
    print("state", cur.get("joined"), "/", cur.get("capacity"), cur.get("status"))

    state = {
        "party_id": party["id"],
        "users": {
            "A": {"id": a["id"], "token": a["token"], **{k: A[k] for k in ("nickname", "avatar", "lng", "lat", "identity", "school", "age", "gender", "zodiac", "resident")}},
            "B": {"id": b["id"], "token": b["token"], **{k: B[k] for k in ("nickname", "avatar", "lng", "lat", "identity", "school", "age", "gender", "zodiac", "resident")}},
        },
        "party": {"id": party["id"], "title": party["title"], "lng": PARTY["lng"], "lat": PARTY["lat"], "capacity": PARTY["capacity"]},
    }
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print("OK -> demo_state.json")


asyncio.run(main())
