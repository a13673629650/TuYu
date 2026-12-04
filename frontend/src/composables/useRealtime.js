import { ref, reactive, onUnmounted } from 'vue'
import { API_BASE } from '../config'
import { getSessionToken } from './useApi'

/**
 * 多人实时交互：WebSocket 连接 + 消息/在线/场景事件
 */
export function useRealtime(channel, me) {
  const connected = ref(false)
  const messages = ref([])
  const members = ref([])
  const scene = reactive({
    heat: [],
    parking: {},
    queue: {},
  })
  const events = ref([])
  const partyEvent = ref(null)  // 最新拼局变更，供父组件刷新列表
  const partyRoomMsg = ref(null) // 最新房间消息/系统提示
  const partyApply = ref(null)   // 新加入申请（发起人处理）
  const locationEvent = ref(null) // 其他成员位置更新
  const chatBubble = ref(null)    // 最新带位置的频道发言 → 地图气泡定位到发言者头顶
  const channelNew = ref(null)    // 频道自动分裂派生出的新频道
  const roomOccupants = ref([])   // 当前拼局房间在线占用者（含成员/路人身份）
  const myRoomRole = ref(null)    // 我在当前房间的身份

  let ws = null
  let heartbeat = null
  let reconnectTimer = null
  let manualClose = false   // 主动切换频道/卸载时的关闭，不应触发自动重连（否则会多开一条连接）
  // 连接代际：close() 的 onclose 是异步的，仅靠 manualClose 布尔量会被下一次 connect()
  // 立刻改回 false，导致旧连接的回调又排一次重连 —— 结果同一用户存在两条 WS，广播重复。
  let wsGen = 0
  let lastSeen = 0   // 最近一次收到服务端消息的时间（假死检测用）

  function pushEvent(type, payload) {
    events.value.unshift({ type, payload, ts: Date.now() })
    if (events.value.length > 100) events.value.pop()
  }

  function connect() {
    manualClose = false
    const gen = ++wsGen
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = API_BASE ? new URL(API_BASE, location.href).host : location.host
    const token = getSessionToken()
    const url = `${proto}//${host}/ws/chat?channel=${encodeURIComponent(channel.value)}&nickname=${encodeURIComponent(me.value.nickname)}&avatar=${me.value.avatar}${token ? '&token=' + encodeURIComponent(token) : ''}`
    window.__wsUrl = url   // 调试句柄：用于对照两个客户端实际订阅的频道

    try {
      ws = new WebSocket(url)
    } catch (e) {
      scheduleReconnect()
      return
    }

    ws.onopen = () => {
      if (gen !== wsGen) return
      connected.value = true
      lastSeen = Date.now()
      pushEvent('connected', { channel: channel.value })
      clearInterval(heartbeat)
      heartbeat = setInterval(() => {
        if (!ws || ws.readyState !== 1) return
        // 假死检测：浏览器休眠/切后台后 WS 可能半死（不报错但收不到包），
        // 只靠 onclose 永远等不到。超过 45s 没收到任何消息就主动重连。
        if (Date.now() - lastSeen > 45000) {
          lastSeen = Date.now()
          try { ws.close() } catch (e) {}
          wsGen++
          connect()
          return
        }
        ws.send(JSON.stringify({ type: 'heartbeat' }))
      }, 20000)
      // 连上后立刻对一次名单，不必等 20s 的常态心跳
      setTimeout(() => {
        if (gen === wsGen && ws && ws.readyState === 1) ws.send(JSON.stringify({ type: 'heartbeat' }))
      }, 400)
    }

    ws.onmessage = (e) => {
      if (gen !== wsGen) return
      lastSeen = Date.now()
      let msg
      try { msg = JSON.parse(e.data) } catch { return }
      handle(msg)
    }

    ws.onclose = () => {
      if (gen !== wsGen) return    // 已被新连接取代，静默退出
      connected.value = false
      clearInterval(heartbeat)
      if (!manualClose) scheduleReconnect()
    }

    ws.onerror = () => {
      if (gen !== wsGen) return
      connected.value = false
    }
  }

  function handle(msg) {
    const p = msg.payload || {}
    switch (msg.type) {
      case 'hello':
        members.value = p.members || []
        break
      case 'heartbeat':
        // 心跳回包带全量名单，用于纠正漏收 presence 造成的陈旧在线数
        if (p.members) members.value = p.members
        break
      case 'presence':
        members.value = p.members || []
        pushEvent(p.action === 'join' ? 'member_join' : 'member_leave', { user: p.user })
        break
      case 'member_update':
        // 某用户改了身份/画像 → 就地更新成员快照，地图头像标签实时刷新
        {
          const idx = members.value.findIndex(m => m.id === p.user_id)
          if (idx >= 0) {
            const next = [...members.value]
            next[idx] = { ...next[idx], identity: p.identity, school: p.school,
                          school_verified: p.school_verified, nickname: p.nickname || next[idx].nickname }
            members.value = next
          }
        }
        pushEvent('member_update', { user_id: p.user_id, identity: p.identity })
        break
      case 'chat':
        // 去重：chat_ack 回来的同一 id 不重复添加
        if (!messages.value.find(m => m.id === p.id)) messages.value.push(p)
        // 带坐标的发言 → 地图气泡定位到发言者自己的头顶
        if (p.lng && p.lat) chatBubble.value = p
        break
      case 'chat_ack':
        if (!messages.value.find(m => m.id === p.id)) messages.value.push(p)
        if (p.lng && p.lat) chatBubble.value = p
        break
      case 'channel_new':
        channelNew.value = p
        pushEvent('channel_new', { name: p.channel?.name, from: p.from_channel })
        break
      case 'location':
        locationEvent.value = p
        break
      case 'party_location':
        // 某成员实时移动 → 触发拼局列表刷新，距离随坐标重算
        locationEvent.value = { ...p, partyRefresh: true }
        break
      case 'scene':
        if (p.subtype === 'heat') scene.heat = p.points || []
        if (p.subtype === 'parking') scene.parking[p.poi_id] = { available: p.available, total: p.total }
        if (p.subtype === 'queue') scene.queue[p.poi_id] = { waiting: p.waiting, wait_min: p.wait_min }
        pushEvent('scene_' + p.subtype, p)
        break
      case 'party':
        partyEvent.value = p
        pushEvent('party_' + p.action, { title: p.party?.title, type: p.party?.type })
        // 踢人/审批产生的全员可见系统提示，同步进房间消息流
        if (p.system_message) partyRoomMsg.value = p
        if (p.action === 'apply' && p.applicant) partyApply.value = p
        break
      case 'party_room':
        if (p.action === 'occupants') {
          roomOccupants.value = p.occupants || []
          const mine = roomOccupants.value.find(o => o.id === me.value.id)
          myRoomRole.value = mine ? mine.role : null
          pushEvent('party_room_occupants', { party_id: p.party_id, count: roomOccupants.value.length })
        } else {
          partyRoomMsg.value = p
          pushEvent('party_room_' + (p.action || 'message'), { party_id: p.party_id })
        }
        break
      case 'party_room_joined':
        if (p.you) myRoomRole.value = p.you.role
        pushEvent('party_room_joined', { party_id: p.party_id })
        break
    }
  }

  // msgType 可显式指定（如 party_share 分享拼局卡片）；不传则按 extra 推断，兼容旧调用
  function sendChat(content, extra = {}, msgType = '') {
    if (!ws || ws.readyState !== 1) return false
    const type = msgType || (extra.location ? 'location' : 'text')
    ws.send(JSON.stringify({ type: 'chat', content, extra, msg_type: type }))
    return true
  }

  function sendLocation(lng, lat) {
    if (!ws || ws.readyState !== 1) return
    ws.send(JSON.stringify({ type: 'location', lng, lat }))
  }

  function joinRoom(partyId) {
    if (ws && ws.readyState === 1) ws.send(JSON.stringify({ type: 'party_room_join', party_id: partyId }))
  }

  function leaveRoom(partyId) {
    if (ws && ws.readyState === 1) ws.send(JSON.stringify({ type: 'party_room_leave', party_id: partyId }))
  }

  function sendRoomChat(partyId, content) {
    if (!ws || ws.readyState !== 1) return false
    ws.send(JSON.stringify({ type: 'party_room_chat', party_id: partyId, content }))
    return true
  }

  function scheduleReconnect() {
    clearTimeout(reconnectTimer)
    reconnectTimer = setTimeout(() => connect(), 3000)
  }

  function switchChannel(newChannel) {
    channel.value = newChannel
    wsGen++                    // 旧连接的所有回调立刻失效
    if (ws) { manualClose = true; ws.close(); ws = null }
    messages.value = []
    members.value = []
    connect()
  }

  onUnmounted(() => {
    wsGen++
    clearInterval(heartbeat)
    clearTimeout(reconnectTimer)
    manualClose = true
    if (ws) ws.close()
  })

  return {
    connected, messages, members, scene, events, partyEvent,
    partyRoomMsg, partyApply, locationEvent, chatBubble, channelNew, roomOccupants, myRoomRole,
    connect, sendChat, sendLocation, switchChannel,
    joinRoom, leaveRoom, sendRoomChat,
  }
}
