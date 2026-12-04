<template>
  <div class="map-wrap">
    <div id="amap"></div>

    <div class="map-hint">🗺️ 拖动地图探索 · 点击卡通头像开聊 · 点击场景图标查看实时数据</div>

    <!-- 地图样式切换：彩色 / 深色 -->
    <button class="map-style-toggle" @click="toggleMapStyle" :title="'当前：' + styleMeta.label + ' · 点击切换'">
      {{ styleMeta.icon }} <span>{{ styleMeta.label }}</span>
    </button>

    <!-- 场景详情弹层 -->
    <div v-if="activePOI" class="scene-popover" :style="popoverStyle">
      <h4>{{ activePOI.name }}</h4>
      <div class="sp-meta">{{ activePOI.address }} · ⭐ {{ activePOI.rating }}</div>
      <template v-if="activePOI.category === 'parking'">
        <div class="sp-row"><span>剩余车位</span><span class="val">{{ parkingInfo.available }} / {{ parkingInfo.total }}</span></div>
        <div class="sp-row"><span>停车费</span><span class="val">¥{{ activePOI.meta.price }}/小时</span></div>
        <div class="sp-row"><span>繁忙程度</span><span class="val">{{ busyLevel }}</span></div>
      </template>
      <template v-else-if="activePOI.category === 'food' || activePOI.category === 'mall'">
        <div class="sp-row"><span>当前排队</span><span class="val">{{ queueInfo.waiting }} 桌</span></div>
        <div class="sp-row"><span>预计等待</span><span class="val">{{ queueInfo.wait_min }} 分钟</span></div>
        <div class="sp-row"><span>人均</span><span class="val">{{ activePOI.meta.price || '—' }}</span></div>
        <button class="sp-action" @click="onJoinQueue">取号排队</button>
      </template>
      <template v-else>
        <div class="sp-row"><span>实时热度</span><span class="val">{{ heatRange.text }}</span></div>
        <div class="sp-row" v-if="heatRange.hasData"><span>人流评价</span><span class="val">{{ activePOI.meta.heat }}</span></div>
        <div class="sp-row"><span>客流</span><span class="val">{{ activePOI.meta.visit }}</span></div>
        <div class="sp-row"><span>标签</span><span class="val">{{ activePOI.meta.tag }}</span></div>
        <button class="sp-action" @click="onRouteTo">导航到这里</button>
      </template>
      <button class="tool-btn" style="width:100%;margin-top:8px" @click="activePOI=null">关闭</button>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, watch, h } from 'vue'
import { AVATARS, AVATAR_NAMES, AVATAR_COLORS, channelColor, channelRadiusMeters } from '../config'

const props = defineProps({
  pois: { type: Array, default: () => [] },
  members: { type: Array, default: () => [] },
  scene: { type: Object, default: () => ({}) },
  layers: { type: Object, default: () => ({ heat: true, roles: true, scenic: true, food: true, mall: true, parking: true, building: true, parties: true, channels: true }) },
  me: { type: Object, default: () => ({}) },
  parties: { type: Array, default: () => [] },
  // 附近频道：每个频道在地图上画一个半透明覆盖圆（水纹），不同颜色、可重叠
  channels: { type: Array, default: () => [] },
  activeChannel: { type: String, default: '' },
  // 当前房间成员（仅我所属房间、member 角色），用于画金色拱桥连线
  roomMembers: { type: Array, default: () => [] },
  roomAnchor: { type: Object, default: null },  // 拼局地点坐标 { lng, lat, title }
  roomActive: { type: Boolean, default: false },
})
const emit = defineEmits(['open-chat', 'join-queue', 'route', 'amap-ready', 'toast', 'log', 'party-click'])

let map = null
let mapResizeObserver = null
let heatMap = null
let bubbleInfo = null
const poiMarkers = {}
const roleMarkers = []
const partyMarkers = {}
const bridgeLines = []   // 房间成员金色拱桥连线（历史引用，保留兼容）
const bridgeByMember = new Map()  // memberId -> { glow, line }：复用图层，只更新 path，避免每次坐标刷新重建导致掉绘
const buildingLayers = []
const channelCircles = []    // 频道覆盖水纹圆（含 2 圈扩散波纹），按频道 id 分组复用
let channelRippleTimer = null

const activePOI = ref(null)
const popoverStyle = ref({})

// 地图样式：默认深色科技风，可切回标准彩色；localStorage 记忆选择
//
// 为什么默认深色（不是审美偏好，是功能问题）：
// 拼局成团时「成员 → 拼局地点」的金色拱桥用的是 #FFD97A 一带的金黄，
// 而标准彩色底图的主干道本身就是金黄——线会完全融进路面，看起来像"没画出来"。
// 深色底图才能让这条产品核心视觉真正可见。用户切过彩色会被记忆，不会被覆盖。
const MAP_STYLES = [
  { key: 'normal', url: 'amap://styles/normal', icon: '🌈', label: '彩色' },
  { key: 'darkblue', url: 'amap://styles/darkblue', icon: '🌙', label: '深色' },
]
const styleIndex = ref(1)
try {
  const savedStyle = localStorage.getItem('map-pulse-mapstyle')
  const idx = MAP_STYLES.findIndex(s => s.key === savedStyle)
  if (idx >= 0) styleIndex.value = idx
} catch (e) {}
const styleMeta = computed(() => MAP_STYLES[styleIndex.value])

const parkingInfo = computed(() => props.scene.parking?.[activePOI.value?.id] || { available: '—', total: activePOI.value?.meta?.total || '—' })
const queueInfo = computed(() => props.scene.queue?.[activePOI.value?.id] || { waiting: 0, wait_min: 0 })
const busyLevel = computed(() => {
  const p = parkingInfo.value
  if (p.available === '—') return '—'
  const ratio = p.available / p.total
  return ratio > 0.5 ? '宽松 🟢' : ratio > 0.2 ? '较满 🟡' : '紧张 🔴'
})

// 实时热度人数范围：按场景名匹配热力采样点（area），用采样点 weight 汇总估算在场人数区间。
// 无匹配采样点时回退到静态热度文案（热门/爆满）。
const heatRange = computed(() => {
  const poi = activePOI.value
  if (!poi) return { text: '—', hasData: false }
  const name = (poi.name || '').replace(/平台|观景台|步行街/g, '')
  const pts = (props.scene?.heat || []).filter(p => {
    const area = (p.area || '').replace(/平台|观景台|步行街/g, '')
    return name && area && (name.includes(area) || area.includes(name))
  })
  if (!pts.length) return { text: poi.meta?.heat || '—', hasData: false }
  const sum = pts.reduce((a, p) => a + (Number(p.weight) || 0), 0)
  const lo = Math.max(1, Math.round(sum * 0.85))
  const hi = Math.round(sum * 1.15)
  return { text: `约 ${lo}–${hi} 人`, hasData: true }
})

onMounted(() => {
  initMap()
})

function initMap() {
  if (!window.AMap) {
    // 高德 Web Key 有域名白名单：localhost 不在名单内。给出可操作的修复指引。
    const hint = location.hostname === 'localhost'
      ? '请用 127.0.0.1:5173 打开（localhost 不在高德 Key 白名单）'
      : '请检查网络，或用 127.0.0.1:5173 / 局域网 IP 打开'
    emit('toast', '地图脚本未加载 · ' + hint)
    return
  }
  // 默认中心：优先用上次定位缓存，避免每次打开都回到上海
  let initCenter = [121.4737, 31.2304]
  try {
    const saved = JSON.parse(localStorage.getItem('map-pulse-profile') || '{}')
    if (saved.lng && saved.lat) initCenter = [saved.lng, saved.lat]
  } catch (e) {}
  map = new window.AMap.Map('amap', {
    zoom: 15,
    center: initCenter,
    mapStyle: styleMeta.value.url,
    viewMode: '3D',
    pitch: 45,
    rotation: 0,
  })
  emit('log', 'AMap.Map', `地图初始化 · 3D视角 · ${styleMeta.value.label}样式`)
  emit('amap-ready', map)

  // 侧边抽屉开关/窗口缩放会改变容器尺寸，AMap 不会自己跟着重排 ——
  // 不处理就会在容器变大后露出一条未绘制的白底。监听尺寸变化主动 resize。
  try {
    const el = document.getElementById('amap')
    if (el && window.ResizeObserver) {
      mapResizeObserver = new ResizeObserver(() => {
        try { map && map.resize && map.resize() } catch (e) {}
      })
      mapResizeObserver.observe(el)
    }
  } catch (e) {}

  // 'complete' 在地图每次重绘（尺寸变化、样式切换、缩放结束）后都会触发。
  // 首次才做全量铺图层，否则 POI/头像 marker 会被重复 add，地图上出现重影。
  let bootstrapped = false
  map.on('complete', () => {
    if (bootstrapped) return
    bootstrapped = true
    addBuildings()
    refreshChannels()
    refreshPOIs()
    refreshRoles()
    refreshParties()
    refreshRoomBridges()
    initHeatMap()
  })
}

function addBuildings() {
  if (!window.AMap.Buildings) return
  try {
    const buildings = new window.AMap.Buildings({
      merge: false,
      sort: false,
      zooms: [14, 20],
      zIndex: 120,
    })
    map.add(buildings)
    buildingLayers.push(buildings)
    emit('log', 'AMap.Buildings', '3D 建筑楼块图层已加载')
  } catch (e) {
    emit('toast', '3D 建筑图层加载失败（插件不可用）')
  }
}

function initHeatMap() {
  if (!window.AMap.HeatMap) return
  try {
    heatMap = new window.AMap.HeatMap(map, {
      radius: 28,
      opacity: [0, 0.85],
      gradient: {
        0.2: 'rgba(34,211,238,0.6)',
        0.5: 'rgba(167,139,250,0.7)',
        0.8: 'rgba(244,114,182,0.85)',
        1.0: 'rgba(255,90,90,0.95)',
      },
    })
    emit('log', 'AMap.HeatMap', '热力图图层已初始化')
  } catch (e) {
    emit('toast', '热力图插件加载失败')
  }
}

// 全局点击注册表：高德自定义 content 内无法直接用 Vue 事件，用 data-id + 委托回调
const poiClickRegistry = {}
const roleClickRegistry = {}
const partyClickRegistry = {}
if (typeof window !== 'undefined') {
  window.__mapPulsePOIClick = (id) => poiClickRegistry[id]?.()
  window.__mapPulseRoleClick = (id) => roleClickRegistry[id]?.()
  window.__mapPulsePartyClick = (id) => partyClickRegistry[id]?.()
}

function poiIcon(poi) {
  const icons = { scenic: '🏛️', food: '🍜', mall: '🛍️', parking: '🅿️' }
  const colors = { scenic: '#22D3EE', food: '#F472B6', mall: '#A78BFA', parking: '#34D399' }
  const color = colors[poi.category] || '#22D3EE'
  const badge = poi.category === 'parking' && parkingInfo.value.available !== '—'
    ? `<div class="poi-badge">${parkingInfo.value.available}</div>`
    : poi.category === 'food' && queueInfo.value.waiting
      ? `<div class="poi-badge">${queueInfo.value.waiting}桌</div>` : ''
  return `<div class="poi-marker" style="color:${color};position:relative" onclick="window.__mapPulsePOIClick('${poi.id}')">
    ${badge}
    <div class="poi-icon">${icons[poi.category]}</div>
    <div class="poi-label">${poi.name}</div>
  </div>`
}

function refreshPOIs() {
  if (!map) return
  // 移除旧 marker
  Object.values(poiMarkers).forEach(m => map.remove(m))
  for (const k in poiMarkers) delete poiMarkers[k]

  // 同名地点只标注一次：周边检索会返回同一地标的多个分店/入口，全画出来会糊成一片
  const seenPoi = new Set()
  props.pois.forEach(poi => {
    if (!props.layers[poi.category]) return
    const key = poi.name
    if (seenPoi.has(key)) return
    seenPoi.add(key)
    const marker = new window.AMap.Marker({
      position: [poi.lng, poi.lat],
      title: poi.name,
      label: { show: false },
      offset: new window.AMap.Pixel(-17, -17),
      content: poiIcon(poi),
      zIndex: 200,
    })
    const showDetail = () => {
      activePOI.value = poi
      const px = map.lngLatToContainer([poi.lng, poi.lat])
      popoverStyle.value = {
        left: Math.min(px.x + 20, window.innerWidth - 620) + 'px',
        top: Math.max(px.y - 40, 80) + 'px',
      }
    }
    poiClickRegistry[poi.id] = showDetail
    marker.on('click', showDetail)
    map.add(marker)
    poiMarkers[poi.id] = marker
  })
}

// 拼局 Marker：悬浮显示类型 + 人数进度 + 抽烟标识
function partyIcon(p) {
  const meta = {
    food_combo: { i: '🍜', c: '#F472B6' }, ktv_room: { i: '🎤', c: '#A78BFA' },
    square_dance: { i: '💃', c: '#FBBF24' }, pet_gather: { i: '🐕', c: '#34D399' },
    esports_room: { i: '🎮', c: '#22D3EE' }, script_kill: { i: '🕵️', c: '#F472B6' },
    mahjong: { i: '🀄', c: '#5EEAD4' },
  }[p.type] || { i: '🎯', c: '#22D3EE' }
  const smoke = p.smoking ? '🚬' : '🚭'
  const full = p.status === 'full'
  return `<div class="party-marker" style="--mc:${meta.c}" onclick="window.__mapPulsePartyClick('${p.id}')">
    <div class="pm-icon">${meta.i}<span class="pm-smoke">${smoke}</span></div>
    <div class="pm-info">${p.joined}/${p.capacity}${full ? ' 满' : ''}</div>
  </div>`
}

// 频道覆盖水纹：每个频道一个半透明填充圆 + 两圈向外扩散的波纹圆。
// 不同频道分配不同颜色，半透明叠加 => 区域自然可部分重叠；中心点只对有 center 的频道画。
function refreshChannels() {
  if (!map) return
  channelCircles.forEach(c => { try { map.remove(c) } catch (e) {} })
  channelCircles.length = 0
  if (channelRippleTimer) { clearInterval(channelRippleTimer); channelRippleTimer = null }
  if (!props.layers.channels || !props.channels?.length) return

  const AM = window.AMap
  props.channels.forEach((ch, i) => {
    if (!ch.center || ch.center.length < 2) return
    const color = channelColor(i)
    const center = [Number(ch.center[0]), Number(ch.center[1])]
    if (!center[0] || !center[1]) return
    const radius = channelRadiusMeters(ch.radius)
    const active = props.activeChannel && ch.id === props.activeChannel

    // 底层覆盖圆：填充低透明度，允许与其他频道重叠时透出彼此颜色
    const area = new AM.Circle({
      center, radius,
      fillColor: color, fillOpacity: active ? 0.17 : 0.09,
      strokeColor: color, strokeOpacity: active ? 0.9 : 0.45, strokeWeight: active ? 2.5 : 1.5,
      strokeStyle: 'dashed', strokeDasharray: [6, 5], zIndex: 120,
    })
    map.add(area)
    channelCircles.push(area)

    // 两圈扩散波纹：半径在 0%~100% 循环，透明度随扩散衰减，做出"水纹"呼吸感
    for (let k = 0; k < 2; k++) {
      const ripple = new AM.Circle({
        center, radius: 1,
        fillColor: color, fillOpacity: 0,
        strokeColor: color, strokeOpacity: 0.4, strokeWeight: 1.5, zIndex: 121,
      })
      map.add(ripple)
      channelCircles.push(ripple)
      ripple.__chRipple = { radius, phase: k * 0.5, color, active }
    }

    // 中心标签
    const label = new AM.Marker({
      position: center,
      content: `<div class="ch-zone-label" style="--zc:${color}"><span class="czl-dot"></span>${ch.name || ''}</div>`,
      offset: new AM.Pixel(-60, -12), zIndex: 130,
    })
    map.add(label)
    channelCircles.push(label)
  })

  // 单一 timer 驱动所有波纹，避免每频道一个定时器
  let t = 0
  channelRippleTimer = setInterval(() => {
    t = (t + 0.02) % 1
    channelCircles.forEach(c => {
      const rp = c.__chRipple
      if (!rp) return
      const p = (t + rp.phase) % 1
      try {
        c.setRadius(Math.max(1, rp.radius * p))
        c.setOptions({ strokeOpacity: (rp.active ? 0.55 : 0.35) * (1 - p), strokeWeight: rp.active ? 2 : 1.2 })
      } catch (e) {}
    })
  }, 60)
  if (props.channels.length) emit('log', 'AMap.Circle', `频道覆盖水纹 · ${props.channels.length} 区 · 多色半透明可重叠`)
}

function refreshParties() {
  if (!map) return
  Object.values(partyMarkers).forEach(m => map.remove(m))
  for (const k in partyMarkers) delete partyMarkers[k]
  if (!props.layers.parties) return

  // 已进房时只保留当前这一局：种子拼局都锚在用户附近，全画出来会挤成一团
  const list = (props.roomActive && props.roomAnchor && props.roomAnchor.title)
    ? props.parties.filter(p => p.title === props.roomAnchor.title)
    : props.parties
  list.forEach((p, i) => {
    const marker = new window.AMap.Marker({
      position: [p.lng, p.lat],
      title: p.title,
      // 上移一截并压在人物头像之上：种子拼局与人头坐标很近，原来同锚点会被头像完全盖住且点不到
      offset: new window.AMap.Pixel(-20, -58),
      content: partyIcon(p),
      zIndex: 920 + i,
    })
    const open = () => emit('party-click', p)
    partyClickRegistry[p.id] = open
    marker.on('click', open)
    map.add(marker)
    partyMarkers[p.id] = marker
  })
}

function isMe(member) {
  return !!props.me?.id && member.id === props.me.id
}

// 身份徽章：学生显示 🎓+学校简称，路人甲显示 🎭。学生需 school_verified 才显示认证样式。
function identityBadge(member) {
  const id = member.identity || 'passersby'
  if (id === 'student') {
    const school = (member.school || '').replace(/大学|学院|学校/g, '').trim().slice(0, 4) || '学生'
    return `<div class="id-badge student ${member.school_verified ? 'verified' : ''}" title="学生${member.school ? ' · ' + member.school : ''}">🎓 ${school}</div>`
  }
  return `<div class="id-badge passersby" title="路人甲">🎭 路人</div>`
}

function roleIcon(member) {
  const color = member.color || AVATAR_COLORS[member.avatar] || '#22D3EE'
  const img = AVATARS[member.avatar] || AVATARS.fox
  const name = member.nickname || AVATAR_NAMES[member.avatar] || '旅人'
  const badge = identityBadge(member)
  // 自己：专属造型（青色定位环 + 旋转虚线 + 顶部箭头 + "我"徽章），和其他人明显区分
  if (isMe(member)) {
    return `<div class="role-marker is-me" onclick="window.__mapPulseRoleClick('${member.id}')">
      <div class="me-pointer"></div>
      <div class="me-ring"></div>
      <div class="halo"></div>
      <img src="${img}" />
      <div class="me-badge">我</div>
      <div class="tag">📍 我 · ${name}</div>
      ${badge}
    </div>`
  }
  return `<div class="role-marker" style="color:${color}" onclick="window.__mapPulseRoleClick('${member.id}')">
    <div class="halo"></div>
    <img src="${img}" />
    <div class="online-dot"></div>
    <div class="tag">${name}</div>
    ${badge}
  </div>`
}

function refreshRoles() {
  if (!map) return
  roleMarkers.forEach(m => map.remove(m))
  roleMarkers.length = 0
  if (!props.layers.roles) return

  props.members.forEach((member, i) => {
    const lng = member.lng || 121.4737 + (i - 2) * 0.0012
    const lat = member.lat || 31.2304 + (i % 3 - 1) * 0.0009
    const mine = isMe(member)
    const marker = new window.AMap.Marker({
      position: [lng, lat],
      title: mine ? `我（${member.nickname}）` : member.nickname,
      offset: new window.AMap.Pixel(mine ? -31 : -26, mine ? -31 : -26),
      content: roleIcon(member),
      zIndex: mine ? 950 : 500 + i,
    })
    const openChat = () => emit('open-chat', member)
    roleClickRegistry[member.id] = openChat
    marker.on('click', openChat)
    map.add(marker)
    roleMarkers.push(marker)
  })
}

// ---------- 房间成员金色拱桥连线（仅房间内成员可见）----------
// 生成二次贝塞尔拱桥：两点中垂线方向抬高控制点，形成拱形
function archPath(a, b, lift = 0.18) {
  const [x1, y1] = a, [x2, y2] = b
  const mx = (x1 + x2) / 2, my = (y1 + y2) / 2
  const dx = x2 - x1, dy = y2 - y1
  const len = Math.hypot(dx, dy) || 1
  // 中垂线单位向量（-dy, dx），乘距离比例得到拱高
  const cx = mx + (-dy / len) * len * lift
  const cy = my + (dx / len) * len * lift
  const pts = []
  for (let i = 0; i <= 24; i++) {
    const t = i / 24, u = 1 - t
    pts.push([
      u * u * x1 + 2 * u * t * cx + t * t * x2,
      u * u * y1 + 2 * u * t * cy + t * t * y2,
    ])
  }
  return pts
}

// 每个房间成员 → 拼局地点 的金色拱桥（辐条式），成员之间不再连线
// 图层按成员 id 复用：坐标刷新时只 setPath，不删了重建（重建会闪、且在部分渲染环境下会掉图）
function refreshRoomBridges() {
  if (!map) return
  const anchor = props.roomAnchor
  const active = props.roomActive && anchor && anchor.lng && anchor.lat
  const ms = active ? (props.roomMembers || []).filter(m => m.lng && m.lat) : []
  const dest = active ? [anchor.lng, anchor.lat] : null
  const alive = new Set()

  ms.forEach(m => {
    const a = [m.lng, m.lat]
    if (dest && Math.abs(a[0] - dest[0]) < 1e-7 && Math.abs(a[1] - dest[1]) < 1e-7) return // 人就在地点上，不画
    alive.add(m.id)
    const path = dest ? archPath(a, dest) : null
    let pair = bridgeByMember.get(m.id)
    if (!pair) {
      // 底层柔光 + 上层金线，形成发光拱桥；zIndex 提到 900+ 避免被场景/拼局标记盖住
      const glow = new window.AMap.Polyline({
        path, strokeColor: '#FBBF24', strokeWeight: 10,
        strokeOpacity: 0.22, zIndex: 900,
      })
      const line = new window.AMap.Polyline({
        path, strokeColor: '#FFD97A', strokeWeight: 3,
        strokeOpacity: 0.95, zIndex: 901, showDir: true,
        dirColor: '#FFF0B8', lineJoin: 'round',
      })
      map.add([glow, line])
      pair = { glow, line }
      bridgeByMember.set(m.id, pair)
    } else if (path) {
      pair.glow.setPath(path)
      pair.line.setPath(path)
    }
  })

  // 已离开房间 / 已在地点上的人 → 移除其连线
  for (const [id, pair] of bridgeByMember) {
    if (alive.has(id)) continue
    map.remove(pair.glow)
    map.remove(pair.line)
    bridgeByMember.delete(id)
  }

  if (ms.length) emit('log', 'AMap.Polyline', `成员→拼局地点拱桥 · ${ms.length} 成员 · ${bridgeByMember.size} 条`)
}

function bubbleContent(msg) {
  const img = AVATARS[msg.avatar] || AVATARS.fox
  const idTag = msg.identity === 'student'
    ? `<span class="bubble-id student">🎓 学生</span>`
    : `<span class="bubble-id">🎭 路人</span>`
  return `<div class="bubble">
    <div class="bubble-head">
      <img src="${img}" />
      <span class="bubble-name">${msg.nickname}</span>
      ${idTag}
      <span class="bubble-time">${msg.created_at || ''}</span>
    </div>
    <div class="bubble-text">${msg.content}</div>
    <div class="bubble-foot">📍 来自发言人头顶 · 频道实时消息</div>
  </div>`
}

function showBubbleAt(member, content) {
  if (!map || !props.layers.roles) return
  const lng = member.lng || 121.4737
  const lat = member.lat || 31.2304
  // 同屏只留一个气泡：新发言直接顶掉旧的，避免多个 InfoWindow 叠在一起挡住头像
  closeBubble()
  const info = new window.AMap.InfoWindow({
    content: bubbleContent(content),
    offset: new window.AMap.Pixel(0, -40),
    closeButtonUrl: '',
  })
  info.open(map, [lng, lat])
  bubbleInfo = info
  emit('log', 'AMap.InfoWindow', `气泡展示 · ${content.nickname}`)
  setTimeout(() => { if (bubbleInfo === info) closeBubble() }, 12000)
}

function closeBubble() {
  if (!bubbleInfo) return
  try { bubbleInfo.close() } catch (e) {}
  bubbleInfo = null
}

function onJoinQueue() {
  emit('join-queue', activePOI.value)
  activePOI.value = null
}

function onRouteTo() {
  emit('route', activePOI.value)
}

// 监听场景热力
watch(() => props.scene.heat, (pts) => {
  if (!heatMap || !props.layers.heat || !pts?.length) return
  const data = pts.map(p => ({ lng: p.lng, lat: p.lat, count: p.weight }))
  heatMap.setDataSet({ data, max: 100 })
}, { deep: true })

// 监听图层开关
watch(() => ({ ...props.layers }), () => {
  refreshChannels()
  refreshPOIs()
  refreshRoles()
  refreshParties()
  if (heatMap) {
    if (props.layers.heat && props.scene.heat?.length) {
      heatMap.setDataSet({ data: props.scene.heat.map(p => ({ lng: p.lng, lat: p.lat, count: p.weight })), max: 100 })
    } else {
      heatMap.setDataSet({ data: [], max: 100 })
    }
  }
  buildingLayers.forEach(b => {
    if (props.layers.building) map?.add(b)
    else map?.remove(b)
  })
}, { deep: true })

watch(() => props.pois, refreshPOIs, { deep: true })
watch(() => props.members, refreshRoles, { deep: true })
watch(() => props.parties, refreshParties, { deep: true })
watch(() => [props.channels, props.activeChannel], refreshChannels, { deep: true })
// 进出房间会改变「只显示当前局」的过滤范围，需要重画拼局标记
watch(() => [props.roomActive, props.roomAnchor], refreshParties, { deep: true })
// 房间成员坐标/身份/拼局地点变化 → 重画拱桥（跟随实时位置）
watch(() => [props.roomActive, props.roomMembers, props.roomAnchor], refreshRoomBridges, { deep: true })

// 暴露给父组件：弹出气泡 + 定位到坐标
// 切换地图样式：彩色 ↔ 深色，setMapStyle 即时生效（不重建地图），记忆选择
function toggleMapStyle() {
  styleIndex.value = (styleIndex.value + 1) % MAP_STYLES.length
  const s = styleMeta.value
  try { localStorage.setItem('map-pulse-mapstyle', s.key) } catch (e) {}
  if (map) {
    map.setMapStyle(s.url)
    emit('log', 'AMap.Map.setMapStyle', `切换为${s.label}地图`)
  }
  emit('toast', `已切换为${s.label}地图`)
}

function focusAt(lng, lat, zoom = 16) {
  if (!map || !lng || !lat) return
  map.setZoomAndCenter(zoom, [lng, lat])
}

defineExpose({ showBubbleAt, focusAt, toggleMapStyle, closeBubble })

onUnmounted(() => {
  try { mapResizeObserver && mapResizeObserver.disconnect() } catch (e) {}
  if (channelRippleTimer) { clearInterval(channelRippleTimer); channelRippleTimer = null }
  if (map) map.destroy()
})
</script>
