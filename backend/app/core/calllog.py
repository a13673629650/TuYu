"""高德能力调用日志：内存环形缓冲，供前端能力清单面板举证。"""
import time
from collections import deque
from threading import Lock

_log = deque(maxlen=200)
_lock = Lock()


def log_call(capability: str, detail: str):
    with _lock:
        _log.append({
            "capability": capability,
            "detail": detail,
            "ts": round(time.time() * 1000),
        })


def get_log() -> list:
    with _lock:
        return list(_log)


CAPABILITIES = [
    {"id": "01", "name": "AMap.Map 2.0", "layer": "前端", "desc": "深色科技底图渲染 / 3D楼块 / 缩放交互"},
    {"id": "02", "name": "AMap.Marker + InfoWindow", "layer": "前端", "desc": "卡通角色头像 Marker + 悬浮气泡聊天"},
    {"id": "03", "name": "AMap.HeatMap", "layer": "前端", "desc": "实时人流热力分布可视化"},
    {"id": "04", "name": "AMap.Geolocation", "layer": "前端", "desc": "浏览器精确定位 + 附近距离计算"},
    {"id": "05", "name": "AMap.Web.POI.Search", "layer": "后端", "desc": "高德 POI 搜索：景点/美食/商城/停车场"},
    {"id": "06", "name": "AMap.Web.Geocode.Reverse", "layer": "后端", "desc": "逆地理编码：坐标转可读地址"},
    {"id": "07", "name": "AMap.Web.Direction.Walking", "layer": "后端", "desc": "步行路径规划：到景点的路线"},
    {"id": "08", "name": "AMap.Web.IPLocation", "layer": "后端", "desc": "IP 定位兜底"},
    {"id": "09", "name": "WebSocket 实时广播", "layer": "后端", "desc": "多人聊天 + 场景状态实时推送"},
    {"id": "10", "name": "Party 拼局实时广播", "layer": "后端", "desc": "7类拼局创建/加入/退出实时推送 + AA 分账"},
    {"id": "11", "name": "Party 准入/房间/距离", "layer": "前后端", "desc": "条件准入+席位+审批+踢人广播+独立房间+成局距离(高德坐标)"},
    {"id": "12", "name": "AMap.Web.Nearby.POI", "layer": "后端", "desc": "按定位坐标拉真实周边景点/美食/商场/停车，场景随城市变"},
    {"id": "13", "name": "AMap.Web.Channel.Gen", "layer": "后端", "desc": "逆地理+周边地标动态生成附近频道，频道随城市变"},
    {"id": "14", "name": "Party.Mode.Zone", "layer": "后端", "desc": "实时局50km围栏(Haversine)+预约局不限区域+1-3h时段区间"},
    {"id": "15", "name": "Party.Slot.Mutex", "layer": "后端", "desc": "时段重叠互斥：我参与的joined/pending局时段不可重叠，重叠只能参加一个"},
    {"id": "16", "name": "Credit.Weekly.Restore", "layer": "后端", "desc": "信誉积分：初始100每周惰性恢复+10，成团8分钟后退出扣10、不赴约扣15"},
    {"id": "17", "name": "Credit.Attendance", "layer": "后端", "desc": "进房签到赴约/爽约结算/软退出留痕，统计拼局场次·成功·赴约·不赴约"},
    {"id": "18", "name": "SMS.Aliyun.Dypns", "layer": "后端", "desc": "阿里云号码认证服务·短信认证 SendSmsVerifyCode（dypnsapi）真实下发验证码，配套赠送签名+纯数字模板(100001)；无凭证降级演示模式，5分钟有效/60秒重发/5次锁定"},
    {"id": "19", "name": "Auth.PhoneVerify", "layer": "前后端", "desc": "手机号首次验证绑定身份；建局/发起赴约投票/核验赴约需验证，游客可浏览加入"},
    {"id": "20", "name": "Attendance.VoteState", "layer": "前后端", "desc": "赴约状态机：满员8分钟自动/房主主动发起投票→全员赞成成团→投票超时扣分不计爽约→到达自报+发起人核验"},
    {"id": "21", "name": "Party.Lifecycle", "layer": "前后端", "desc": "房主退出自动转移房主/单人解散、过期未成团自动取消、拼局历史可追溯、时间/距离/最新排序"},
    {"id": "22", "name": "User.IdentityTag", "layer": "前后端", "desc": "身份标签二选一：学生认证学校/路人甲单标签，信誉档案绑定手机号后开放"},
    {"id": "23", "name": "Auth.AccountByPhone", "layer": "前后端", "desc": "手机号=账号主键：同号再验证恢复身份(信誉/画像/标签随号入库)，换号即新身份；退出登录清本地回游客态"},
    {"id": "24", "name": "Channel.AutoSplit", "layer": "前后端", "desc": "频道自动分裂：以发言位置为中心5km内在线>=10人自动派生地标频道(500m网格去重)；进来自动进入离自己最近的频道"},
    {"id": "25", "name": "Chat.GeoBubble", "layer": "前后端", "desc": "频道发言带位置快照：地图气泡定位到发言者自己头顶、聊天栏显示距我距离、私聊显示实时距离、头像带身份徽章"},
]
