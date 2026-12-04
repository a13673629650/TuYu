// 前端运行时配置：API 基址按环境自动切换
const isDev = import.meta.env.DEV

export const API_BASE = import.meta.env.VITE_API_BASE || (isDev ? '' : '')

// 高德 Web 端 Key：与 index.html 中脚本一致，供定位降级重新加载使用
export const AMAP_WEB_KEY = import.meta.env.VITE_AMAP_KEY || '489cc8f9ccaead60bed808feec5ed76b'

export const CHANNELS = [
  { id: '星海广场·夜聊', name: '星海广场·夜聊', center: [121.4737, 31.2304], radius: '320m' },
  { id: '南京路·逛吃', name: '南京路·逛吃', center: [121.4782, 31.2340], radius: '680m' },
  { id: '外滩·夜景局', name: '外滩·夜景局', center: [121.4900, 31.2360], radius: '1.2km' },
  { id: '人民公园·徒步', name: '人民公园·徒步', center: [121.4690, 31.2340], radius: '2.4km' },
]

export const AVATARS = {
  fox: new URL('./assets/fox.png', import.meta.url).href,
  cat: new URL('./assets/cat.png', import.meta.url).href,
  alien: new URL('./assets/alien.png', import.meta.url).href,
  robot: new URL('./assets/robot.png', import.meta.url).href,
}

export const AVATAR_NAMES = {
  fox: '小狐', cat: '喵屋', alien: 'ET', robot: '阿星',
}

export const AVATAR_COLORS = {
  fox: '#F472B6', cat: '#F9A8D4', alien: '#6EE7B7', robot: '#C4B5FD',
}

// 7 类拼局元数据（与后端 PARTY_TYPES 对齐）
export const PARTY_TYPES = [
  { type: 'food_combo',   name: '美食拼套餐',   icon: '🍜', color: '#F472B6', unit: '人', aa: true,  desc: '凑人拼套餐，人均更低', fields: ['套餐名', '口味偏好'] },
  { type: 'ktv_room',     name: 'KTV 拼包间',   icon: '🎤', color: '#A78BFA', unit: '人', aa: true,  desc: '拼包间按人头 AA', fields: ['时段', '包间规格'] },
  { type: 'square_dance', name: '广场舞实时',   icon: '💃', color: '#FBBF24', unit: '人', aa: false, desc: '实时组队，舞步同步', fields: ['舞种', '时间段'] },
  { type: 'pet_gather',   name: '遛宠聚集地',   icon: '🐕', color: '#34D399', unit: '组', aa: false, desc: '铲屎官集结，宠物社交', fields: ['宠物类型', '活动'] },
  { type: 'esports_room', name: '电竞网吧拼包间', icon: '🎮', color: '#22D3EE', unit: '人', aa: true,  desc: '开黑拼包间/连座 AA', fields: ['游戏', '包间规格'] },
  { type: 'script_kill',  name: '剧本杀拼台',   icon: '🕵️', color: '#F472B6', unit: '人', aa: true,  desc: '凑齐人数开车，按台 AA', fields: ['剧本', '难度'] },
  { type: 'mahjong',      name: '麻将拼桌',     icon: '🀄', color: '#5EEAD4', unit: '人', aa: true,  desc: '三缺一，按桌 AA', fields: ['玩法', '筹码'] },
]

export const PARTY_TYPE_MAP = Object.fromEntries(PARTY_TYPES.map(t => [t.type, t]))

// 拼局模式：realtime 实时局(限50km) / reserved 预约局(不限区域)
export const PARTY_MODES = [
  { value: 'realtime', label: '⚡ 实时局', icon: '⚡', desc: '仅限 50km 内的成员参加', color: '#FBBF24' },
  { value: 'reserved', label: '📅 预约局', icon: '📅', desc: '不限区域，可提前预约时段', color: '#A78BFA' },
]
export const PARTY_MODE_MAP = Object.fromEntries(PARTY_MODES.map(m => [m.value, m]))
export const DURATION_OPTIONS = [1, 2, 3]

// 抽烟筛选：all 不限 / no 无烟 / yes 可抽烟
export const SMOKING_FILTERS = [
  { value: 'all', label: '不限' },
  { value: 'no', label: '🚭 无烟' },
  { value: 'yes', label: '🚬 可抽烟' },
]

// 拼局准入条件选项（与后端 CONDITION_OPTIONS 对齐）
export const GENDERS = [
  { value: '', label: '不限性别' },
  { value: 'male', label: '男' },
  { value: 'female', label: '女' },
  { value: 'secret', label: '保密' },
]
export const ZODIACS = ['白羊座', '金牛座', '双子座', '巨蟹座', '狮子座', '处女座',
  '天秤座', '天蝎座', '射手座', '摩羯座', '水瓶座', '双鱼座']
export const RESIDENTS = [
  { value: 'local', label: '本地居民' },
  { value: 'tourist', label: '外来游客' },
  { value: 'longterm', label: '长居非本地' },
]
export const genderLabel = (v) => ({ male: '男', female: '女', secret: '保密' }[v] || '保密')
export const residentLabel = (v) => ({ local: '本地', tourist: '游客', longterm: '长居' }[v] || '未填')

// 频道覆盖水纹配色：不同频道不同颜色，半透明叠加允许区域部分重叠
export const CHANNEL_COLORS = ['#22D3EE', '#A78BFA', '#F472B6', '#FBBF24', '#34D399', '#60A5FA', '#FB923C']
export function channelColor(i) { return CHANNEL_COLORS[i % CHANNEL_COLORS.length] }

// 频道半径文案 -> 米数（覆盖圆真实半径）。"320m"/"1.2km"/"5km" -> 320/1200/5000
export function channelRadiusMeters(radius) {
  const s = String(radius || '').trim()
  const m = s.match(/^([\d.]+)\s*(km|m)$/i)
  if (!m) return 800   // "附近" 等占位：给一个合理默认覆盖
  const v = parseFloat(m[1]) || 0
  return Math.max(200, m[2].toLowerCase() === 'km' ? v * 1000 : v)
}

// 好友距离：Haversine（公里）
export function distanceKm(a, b) {
  if (!a || !b || !a.lng || !a.lat || !b.lng || !b.lat) return null
  const R = 6371
  const rad = d => d * Math.PI / 180
  const dLat = rad(b.lat - a.lat), dLng = rad(b.lng - a.lng)
  const s = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2
  // 返回 number（不是字符串），调用方才能安全 toFixed / 比较大小
  return Math.round(R * 2 * Math.asin(Math.sqrt(s)) * 1000) / 1000
}
