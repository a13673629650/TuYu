from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class UserJoin(BaseModel):
    nickname: Optional[str] = None
    avatar: Optional[str] = "fox"
    channel: Optional[str] = "星海广场·夜聊"
    lng: Optional[float] = None
    lat: Optional[float] = None
    age: Optional[int] = 0
    gender: Optional[str] = ""
    zodiac: Optional[str] = ""
    resident: Optional[str] = ""
    identity: Optional[str] = "passersby"   # student 学生 / passersby 路人甲（建号时即可选定）
    school: Optional[str] = ""             # 学生身份必填学校，否则回落路人甲


class UserProfileUpdate(BaseModel):
    """用户改画像：改完立即影响其已加入拼局的准入判定"""
    age: Optional[int] = None
    gender: Optional[str] = None
    zodiac: Optional[str] = None
    resident: Optional[str] = None
    lng: Optional[float] = None
    lat: Optional[float] = None
    identity: Optional[str] = None       # student 学生 / passersby 路人甲（二选一）
    school: Optional[str] = None         # 学校名（学生认证填写）


class UserOut(BaseModel):
    id: str
    nickname: str
    avatar: str
    color: str
    lng: float
    lat: float
    channel: str
    is_online: bool = True
    age: int = 0
    gender: str = ""
    zodiac: str = ""
    resident: str = ""
    credit: int = 100
    total_parties: int = 0
    success_parties: int = 0
    attended_parties: int = 0
    no_show_parties: int = 0
    phone: str = ""
    phone_verified: bool = False
    identity: str = ""                   # ""/student/passersby
    school: str = ""
    school_verified: bool = False

    class Config:
        from_attributes = True


class UserSelf(UserOut):
    """本人身份：带会话令牌（仅 join 自己时返回，online 列表不含）"""
    token: str = ""


class MessageOut(BaseModel):
    id: str
    channel: str
    user_id: str
    nickname: str
    avatar: str
    content: str
    msg_type: str = "text"
    extra: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ChatSend(BaseModel):
    content: str
    msg_type: str = "text"
    extra: Dict[str, Any] = Field(default_factory=dict)


class POIOut(BaseModel):
    id: str
    name: str
    category: str
    lng: float
    lat: float
    address: str = ""
    rating: float = 4.5
    cover: str = ""
    meta: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        from_attributes = True


class QueueJoin(BaseModel):
    poi_id: str
    party_size: int = 2


class ParkingOut(BaseModel):
    poi_id: str
    total: int
    available: int
    price_per_hour: float

    class Config:
        from_attributes = True


class WSMessage(BaseModel):
    """WebSocket 消息信封"""
    type: str  # hello/presence/chat/scene/queue/parking/heartbeat/party
    payload: Dict[str, Any] = Field(default_factory=dict)
    ts: Optional[float] = None


# ---------- 拼局（7 类线下活动统一模型） ----------

class PartyConditions(BaseModel):
    """准入门槛：0/空 表示不限"""
    age_min: int = 0
    age_max: int = 0
    gender: str = ""                        # 空/male/female/secret
    zodiacs: List[str] = Field(default_factory=list)
    residents: List[str] = Field(default_factory=list)  # local/tourist/longterm
    need_approval: bool = False             # 需发起人审批（先发起聊天再决定）


class PartyCreate(BaseModel):
    type: str
    title: Optional[str] = None
    description: Optional[str] = ""             # 自定义拼局描述（最多 500 字）
    poi_id: Optional[str] = ""
    poi_name: Optional[str] = ""
    lng: Optional[float] = None
    lat: Optional[float] = None
    capacity: int = 4
    aa_total: float = 0.0
    smoking: bool = False
    creator_id: Optional[str] = ""
    creator_name: Optional[str] = "匿名旅人"
    creator_avatar: Optional[str] = "fox"
    extra: Dict[str, Any] = Field(default_factory=dict)
    conditions: Optional[PartyConditions] = None
    mode: str = "realtime"                       # realtime 实时局（限50km）/ reserved 预约局（不限区域）
    start_at: Optional[datetime] = None          # 开启时间；不传则实时局=当前，预约局=当前+1h
    duration_h: int = 2                          # 持续时长 1-3 小时


class PartyJoin(BaseModel):
    party_id: Optional[str] = None  # 路径参数已提供，body 可不传
    user_id: Optional[str] = ""
    nickname: Optional[str] = "匿名旅人"
    avatar: Optional[str] = "fox"
    seats: int = 1                  # 占位数 1-3（可帮朋友占位）
    age: int = 0
    gender: str = ""
    zodiac: str = ""
    resident: str = ""
    lng: Optional[float] = None
    lat: Optional[float] = None
    message: Optional[str] = ""     # 申请附言（审批制时给发起人看）


class PartyOut(BaseModel):
    id: str
    type: str
    title: str
    description: str = ""
    poi_id: str = ""
    poi_name: str = ""
    lng: float
    lat: float
    creator_id: str = ""
    creator_name: str
    creator_avatar: str
    capacity: int
    joined: int              # 已占席位（含成员占多位）
    aa_total: float = 0.0
    aa_each: float = 0.0     # 单席人均
    smoking: bool = False
    status: str = "open"
    extra: Dict[str, Any] = Field(default_factory=dict)
    conditions: Dict[str, Any] = Field(default_factory=dict)
    members: List[Dict[str, Any]] = Field(default_factory=list)   # 含 seats/画像/坐标/状态
    pending: List[Dict[str, Any]] = Field(default_factory=list)   # 待审批申请
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RoomMessageOut(BaseModel):
    id: str
    party_id: str
    user_id: str = ""
    nickname: str
    avatar: str
    content: str
    msg_type: str = "text"
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RoomChatSend(BaseModel):
    content: str
    msg_type: str = "text"
    user_id: Optional[str] = ""
    nickname: Optional[str] = "匿名"
    avatar: Optional[str] = "fox"


# ---------- 赴约流程 ----------

class VoteIn(BaseModel):
    """成员投票：approve 赞成 / reject 反对"""
    vote: str = "approve"
    user_id: Optional[str] = ""


class VerifyArrivalIn(BaseModel):
    """发起人核验成员到达：confirmed 确认赴约 / rejected 判为未赴约"""
    member_id: str
    result: str  # confirmed / rejected
    reason: Optional[str] = ""
