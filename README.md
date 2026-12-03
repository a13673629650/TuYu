# 图遇 Tuyu Pro

多人实时地图社交 · 参赛形式 B 完整作品

- **后端**：Python 3.13 + FastAPI + SQLAlchemy + PostgreSQL 16（Docker）
- **前端**：Vue 3 + Vite
- **实时**：WebSocket 多人聊天广播 + 场景状态推送
- **地图**：高德 JS API 2.0（3D 建筑 / 卡通 Marker / 悬浮气泡 / 热力图）
- **场景**：热门景点、美食/商城排队、实时人流热力、停车余位
- **场景联动**：拼局、可自定义拼局主题，50KM之内实时，预约拼局不限制距离。
---

## 一键启动（本地开发）

### 1. 后端（PG16 + FastAPI）

```bash
# 起 PostgreSQL 16 容器
docker compose up -d db

# 装 Python 依赖（用隔离 venv）
python -m venv .venv
.venv/Scripts/activate          # Windows
pip install -r backend/requirements.txt

# 起 FastAPI
cd backend
uvicorn app.main:app --reload --port 8000
```

### 2. 前端

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

打开 `http://localhost:5173/`，多开几个标签页即可体验多人实时聊天。

### 3. Key 配置

`frontend/index.html` 里的 JS API Key 与 `backend/.env` 的 Web 服务 Key 需换成你自己的（见 `.env.example`）。白名单：`localhost` + 你的域名。

---

## 目录结构

```
map-pulse-pro/
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI 入口 + lifespan
│   │   ├── models.py         # 7 张表（用户/消息/POI/排队/车位/热力）
│   │   ├── ws.py             # WebSocket 多人聊天端点
│   │   ├── routers/          # users/scenes/chat/caps
│   │   └── core/
│   │       ├── amap.py       # 高德 Web 服务代理（Key 后端持有）
│   │       ├── wsmanager.py  # 连接管理 + 频道广播
│   │       ├── simulator.py  # 场景动态模拟推送
│   │       └── calllog.py    # 能力调用日志
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── App.vue           # 主界面
│       ├── components/       # MapCanvas / ChatPanel / CapabilityDrawer
│       └── composables/      # useRealtime / useApi
├── docker-compose.yml        # PG16 + Backend
└── docs/
```

---

## API 一览

- `GET /health` — 健康检查
- `POST /api/users/join` — 创建匿名身份
- `POST /api/scenes/seed` — 初始化场景数据
- `GET /api/scenes/pois` — 场景 POI 列表
- `POST /api/scenes/queue/join` — 排队取号
- `GET /api/scenes/search/amap` — 高德 POI 搜索
- `GET /api/scenes/reverse/{lng}/{lat}` — 逆地理编码
- `GET /api/scenes/direction` — 步行路径规划
- `GET /api/caps/list|log|stats` — 能力清单/日志/连接统计
- `WS /ws/chat?channel=&nickname=&avatar=` — 多人实时聊天

完整接口文档：启动后访问 `http://localhost:8000/docs`

---


