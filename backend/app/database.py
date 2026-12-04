from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text
from .config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session


# 老库平滑升级：create_all 不会给已存在的表加列，这里显式补列
_MIGRATIONS = [
    ("users", "age", "INTEGER DEFAULT 0"),
    ("users", "gender", "VARCHAR(16) DEFAULT ''"),
    ("users", "zodiac", "VARCHAR(16) DEFAULT ''"),
    ("users", "resident", "VARCHAR(16) DEFAULT ''"),
    ("parties", "age_min", "INTEGER DEFAULT 0"),
    ("parties", "age_max", "INTEGER DEFAULT 0"),
    ("parties", "gender", "VARCHAR(16) DEFAULT ''"),
    ("parties", "zodiacs", "JSON DEFAULT '[]'::json"),
    ("parties", "residents", "JSON DEFAULT '[]'::json"),
    ("parties", "need_approval", "BOOLEAN DEFAULT FALSE"),
    ("party_members", "seats", "INTEGER DEFAULT 1"),
    ("party_members", "age", "INTEGER DEFAULT 0"),
    ("party_members", "gender", "VARCHAR(16) DEFAULT ''"),
    ("party_members", "zodiac", "VARCHAR(16) DEFAULT ''"),
    ("party_members", "resident", "VARCHAR(16) DEFAULT ''"),
    ("party_members", "lng", "DOUBLE PRECISION DEFAULT 0"),
    ("party_members", "lat", "DOUBLE PRECISION DEFAULT 0"),
    ("party_members", "status", "VARCHAR(16) DEFAULT 'joined'"),
    # 鉴权与画像防刷
    ("users", "token", "VARCHAR(64)"),
    ("users", "profile_updated_at", "TIMESTAMP"),
    # 拼局模式与时间段：实时局(50km)/预约局(不限区域)+时段互斥
    ("parties", "mode", "VARCHAR(16) DEFAULT 'realtime'"),
    ("parties", "start_at", "TIMESTAMP"),
    ("parties", "end_at", "TIMESTAMP"),
    ("parties", "duration_h", "INTEGER DEFAULT 2"),
    ("parties", "formed_at", "TIMESTAMP"),
    # 信誉积分体系
    ("users", "credit", "INTEGER DEFAULT 100"),
    ("users", "credit_updated_at", "TIMESTAMP"),
    ("users", "total_parties", "INTEGER DEFAULT 0"),
    ("users", "success_parties", "INTEGER DEFAULT 0"),
    ("users", "attended_parties", "INTEGER DEFAULT 0"),
    ("users", "no_show_parties", "INTEGER DEFAULT 0"),
    ("party_members", "attendance", "VARCHAR(16) DEFAULT 'pending'"),
    ("party_members", "checked_in_at", "TIMESTAMP"),
    ("party_members", "left_at", "TIMESTAMP"),
    # 手机号登录验证
    ("users", "phone", "VARCHAR(20) DEFAULT ''"),
    ("users", "phone_verified", "BOOLEAN DEFAULT FALSE"),
    # 赴约状态机
    ("parties", "attendance_phase", "VARCHAR(16) DEFAULT 'none'"),
    ("parties", "vote_started_at", "TIMESTAMP"),
    ("parties", "vote_deadline", "TIMESTAMP"),
    ("party_members", "vote", "VARCHAR(16) DEFAULT 'pending'"),
    ("party_members", "arrived", "BOOLEAN DEFAULT FALSE"),
    ("party_members", "arrived_at", "TIMESTAMP"),
    ("party_members", "verified", "VARCHAR(16) DEFAULT 'pending'"),
    # 身份标签：学生认证学校 / 路人甲，二选一
    ("users", "identity", "VARCHAR(16) DEFAULT ''"),
    ("users", "school", "VARCHAR(128) DEFAULT ''"),
    ("users", "school_verified", "BOOLEAN DEFAULT FALSE"),
    ("party_members", "was_creator", "BOOLEAN DEFAULT FALSE"),
    # 频道消息位置快照 + 身份标签（聊天栏位置 / 地图气泡 / 身份徽章）
    ("messages", "lng", "DOUBLE PRECISION"),
    ("messages", "lat", "DOUBLE PRECISION"),
    ("messages", "identity", "VARCHAR(16) DEFAULT 'passersby'"),
    # 拼局自定义描述（发起人补充说明）
    ("parties", "description", "TEXT DEFAULT ''"),
]


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # 补列（PG 的 ADD COLUMN IF NOT EXISTS 幂等）
        for table, col, ddl in _MIGRATIONS:
            try:
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ddl}"))
            except Exception:
                pass  # 列已存在或方言不支持，忽略
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_party_room_messages_party "
            "ON party_room_messages (party_id)"
        ))
