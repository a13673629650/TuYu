from sqlalchemy import Column, String, Float, Integer, Boolean, DateTime, Text, JSON, Enum as SAEnum
from sqlalchemy.sql import func
from .database import Base
import enum
import uuid


def _uid() -> str:
    return uuid.uuid4().hex


class User(Base):
    """用户：每个连接生成一个匿名身份 + 卡通头像"""
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=_uid)
    nickname = Column(String(64), nullable=False)
    avatar = Column(String(32), default="fox")  # fox/cat/alien/robot
    color = Column(String(16), default="#22D3EE")
    lng = Column(Float, default=121.4737)
    lat = Column(Float, default=31.2304)
    channel = Column(String(64), default="星海广场·夜聊")
    is_online = Column(Boolean, default=True)
    # 用户画像：拼局准入条件校验用（0/空 = 未填写 = 不限）
    age = Column(Integer, default=0)
    gender = Column(String(16), default="")        # male/female/secret
    zodiac = Column(String(16), default="")        # 12 星座中文名
    resident = Column(String(16), default="")      # local本地/tourist游客/longterm长居非本地
    token = Column(String(64), default=_uid, index=True)   # 会话令牌：敏感操作鉴权，防冒充
    profile_updated_at = Column(DateTime, nullable=True)   # 画像最近修改时间：冷却防刷
    # 信誉积分体系：初始100/上限100，每周惰性恢复；爽约与迟到退局扣分
    credit = Column(Integer, default=100)
    credit_updated_at = Column(DateTime, nullable=True)    # 上次信誉变动/周恢复结算时间
    total_parties = Column(Integer, default=0)             # 累计参与拼局场次
    success_parties = Column(Integer, default=0)           # 成功成团场次
    attended_parties = Column(Integer, default=0)          # 赴约场次
    no_show_parties = Column(Integer, default=0)           # 爽约场次
    # 手机号登录：首次验证绑定；敏感操作（建局/发起投票/审核赴约）需已验证
    phone = Column(String(20), default="", index=True)
    phone_verified = Column(Boolean, default=False)
    # 身份标签：student 学生（可认证学校）/ passersby 路人甲（单一展示），二选一
    identity = Column(String(16), default="passersby", index=True)  # student/passersby（默认路人甲）
    school = Column(String(128), default="")               # 学校名（学生认证填写）
    school_verified = Column(Boolean, default=False)       # 学校认证状态（demo：填即认证）
    created_at = Column(DateTime, server_default=func.now())


class Message(Base):
    """聊天消息：WebSocket 广播 + 落库"""
    __tablename__ = "messages"
    id = Column(String, primary_key=True, default=_uid)
    channel = Column(String(64), nullable=False, index=True)
    user_id = Column(String, nullable=False)
    nickname = Column(String(64), nullable=False)
    avatar = Column(String(32), default="fox")
    content = Column(Text, nullable=False)
    msg_type = Column(String(16), default="text")  # text / location / system
    extra = Column(JSON, default=dict)
    # 发言位置快照：聊天栏显示「来自 xx 附近」+ 地图气泡定位到发言者头顶
    lng = Column(Float, nullable=True)
    lat = Column(Float, nullable=True)
    identity = Column(String(16), default="passersby")  # student/passersby 身份标签
    created_at = Column(DateTime, server_default=func.now(), index=True)


class ScenePOI(Base):
    """场景 POI：景点/美食/商城/停车场 —— 地图上的兴趣点"""
    __tablename__ = "scene_pois"
    id = Column(String, primary_key=True, default=_uid)
    name = Column(String(128), nullable=False)
    category = Column(SAEnum("scenic", "food", "mall", "parking", name="poi_category"), nullable=False, index=True)
    lng = Column(Float, nullable=False)
    lat = Column(Float, nullable=False)
    address = Column(String(255), default="")
    rating = Column(Float, default=4.5)
    cover = Column(String(255), default="")  # 图片或图标
    amap_id = Column(String(64), default="")  # 高德 POI ID
    meta = Column(JSON, default=dict)  # 场景专属数据
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class QueueTicket(Base):
    """排队：美食/商城实时排队"""
    __tablename__ = "queue_tickets"
    id = Column(String, primary_key=True, default=_uid)
    poi_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False)
    nickname = Column(String(64), nullable=False)
    party_size = Column(Integer, default=2)
    status = Column(String(16), default="waiting")  # waiting/called/done
    ticket_no = Column(Integer, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class ParkingSlot(Base):
    """停车场实时余位"""
    __tablename__ = "parking_slots"
    id = Column(String, primary_key=True, default=_uid)
    poi_id = Column(String, nullable=False, unique=True, index=True)
    total = Column(Integer, default=200)
    available = Column(Integer, default=100)
    price_per_hour = Column(Float, default=8.0)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class HeatSample(Base):
    """人流热力采样点：定时模拟人流分布"""
    __tablename__ = "heat_samples"
    id = Column(String, primary_key=True, default=_uid)
    lng = Column(Float, nullable=False)
    lat = Column(Float, nullable=False)
    weight = Column(Integer, default=50)
    area_name = Column(String(64), default="")
    bucket = Column(Integer, default=0)  # 时间片，用于滚动
    created_at = Column(DateTime, server_default=func.now())


class Party(Base):
    """拼局：7 类线下多人活动统一模型
    type: food_combo / ktv_room / square_dance / pet_gather / esports_room / script_kill / mahjong
    smoking: 是否允许抽烟（false = 无烟局），前端全局按此筛选
    """
    __tablename__ = "parties"
    id = Column(String, primary_key=True, default=_uid)
    type = Column(String(32), nullable=False, index=True)
    title = Column(String(128), nullable=False)
    description = Column(Text, default="")       # 发起人自定义拼局描述（补充说明/集合点/注意事项）
    poi_id = Column(String(64), default="", index=True)
    poi_name = Column(String(128), default="")
    lng = Column(Float, default=121.4737)
    lat = Column(Float, default=31.2304)
    creator_id = Column(String, default="")
    creator_name = Column(String(64), default="")
    creator_avatar = Column(String(32), default="fox")
    capacity = Column(Integer, default=4)   # 目标人数
    joined = Column(Integer, default=1)     # 已加入人数（含发起人）
    aa_total = Column(Float, default=0.0)   # AA 总额，0 表示非AA活动
    smoking = Column(Boolean, default=False, index=True)
    status = Column(String(16), default="open", index=True)  # open/full/closed
    extra = Column(JSON, default=dict)      # 类型专属：包间号/套餐/舞种/宠物类型等
    # 发起人设定的准入限制（条件为 0/空 表示不限）
    age_min = Column(Integer, default=0)
    age_max = Column(Integer, default=0)
    gender = Column(String(16), default="")      # 空/male/female/secret
    zodiacs = Column(JSON, default=list)         # 允许的星座列表，空=不限
    residents = Column(JSON, default=list)       # 允许的身份列表 local/tourist/longterm，空=不限
    need_approval = Column(Boolean, default=False, index=True)  # 加入需发起人审批（先聊天再决定）
    # 拼局模式与时间段：realtime 实时局（限 50km 内成员）/ reserved 预约局（不限区域）
    mode = Column(String(16), default="realtime", index=True)  # realtime/reserved
    start_at = Column(DateTime, nullable=True)                 # 开启时间
    end_at = Column(DateTime, nullable=True)                   # 结束时间 = start + duration_h
    duration_h = Column(Integer, default=2)                    # 持续时长 1-3 小时
    formed_at = Column(DateTime, nullable=True)                # 成团时刻（joined 首次达 capacity），退出宽限期计时起点
    # 赴约状态机：none→voting(全员投票)→attending(赴约中)→settled(已结算)
    attendance_phase = Column(String(16), default="none", index=True)
    vote_started_at = Column(DateTime, nullable=True)          # 投票发起时刻（5分钟窗口起点）
    vote_deadline = Column(DateTime, nullable=True)            # 投票截止时刻
    created_at = Column(DateTime, server_default=func.now())


class PartyMember(Base):
    """拼局成员：一人可占 1-3 席（帮朋友占位），携带画像快照用于条件校验"""
    __tablename__ = "party_members"
    id = Column(String, primary_key=True, default=_uid)
    party_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False)
    nickname = Column(String(64), nullable=False)
    avatar = Column(String(32), default="fox")
    seats = Column(Integer, default=1)      # 占用席位 1-3
    age = Column(Integer, default=0)
    gender = Column(String(16), default="")
    zodiac = Column(String(16), default="")
    resident = Column(String(16), default="")
    lng = Column(Float, default=0.0)        # 加入时坐标快照，成局后算距离
    lat = Column(Float, default=0.0)
    status = Column(String(16), default="joined", index=True)  # joined/pending/kicked/left
    attendance = Column(String(16), default="pending", index=True)  # pending待赴约/attended已赴约/no_show爽约/left退出
    checked_in_at = Column(DateTime, nullable=True)          # 进房间签到时刻
    left_at = Column(DateTime, nullable=True)                # 退出时刻（退出拼局用）
    # 赴约投票与到达核验
    vote = Column(String(16), default="pending", index=True)  # pending未投/approve赞成/reject反对
    arrived = Column(Boolean, default=False)                 # 成员自报已到达目的地
    arrived_at = Column(DateTime, nullable=True)             # 自报到达时刻
    verified = Column(String(16), default="pending", index=True)  # 发起人核验：pending/confirmed/rejected
    was_creator = Column(Boolean, default=False)                  # 历史留痕：曾任房主（转移后原房主仍标记）
    created_at = Column(DateTime, server_default=func.now())


class PartyRoomMessage(Base):
    """拼局独立聊天室：每个拼局一条私有聊天线，落库 + 房间内广播"""
    __tablename__ = "party_room_messages"
    id = Column(String, primary_key=True, default=_uid)
    party_id = Column(String, nullable=False, index=True)
    user_id = Column(String, default="")
    nickname = Column(String(64), default="")
    avatar = Column(String(32), default="fox")
    content = Column(Text, nullable=False)
    msg_type = Column(String(16), default="text")  # text/system（踢人/审批提示全员可见）
    created_at = Column(DateTime, server_default=func.now(), index=True)


class PhoneCode(Base):
    """手机号验证码：5分钟有效 / 60秒重发冷却 / 5次错误锁定 / 验证后即作废"""
    __tablename__ = "phone_codes"
    id = Column(String, primary_key=True, default=_uid)
    phone = Column(String(20), nullable=False, index=True)
    code = Column(String(8), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, default=0)       # 错误尝试次数
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now(), index=True)
