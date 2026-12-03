from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from .config import settings
from .database import init_db
from .core.simulator import simulator
from .routers import users, scenes, chat, caps, parties, channels, auth
from .ws import router as ws_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await simulator.start()
    yield
    await simulator.stop()


app = FastAPI(
    title="图遇 Tuyu API",
    description="多人实时地图聊天 + 场景服务 · 高德开放平台能力调用",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router)
app.include_router(scenes.router)
app.include_router(chat.router)
app.include_router(caps.router)
app.include_router(parties.router)
app.include_router(channels.router)
app.include_router(auth.router)
app.include_router(ws_router)


@app.get("/")
async def root():
    return {
        "name": "图遇 Tuyu",
        "version": "2.0.0",
        "docs": "/docs",
        "features": ["多人实时聊天", "地图场景", "高德能力调用", "人流热力", "排队", "停车",
                     "美食拼套餐AA", "KTV拼包间AA", "广场舞实时", "遛宠聚集地", "电竞拼包间AA",
                     "剧本杀拼台", "麻将拼桌", "抽烟筛选"],
    }


@app.get("/health")
async def health():
    return {"status": "ok"}
