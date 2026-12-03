import { ref } from 'vue'
import { API_BASE } from '../config'

// 会话令牌：join 后由服务端签发，敏感操作凭此鉴权（不信任明文 user_id）
let sessionToken = localStorage.getItem('map-pulse-token') || ''
export function setSessionToken(t) {
  sessionToken = t || ''
  if (t) localStorage.setItem('map-pulse-token', t)
}
export function getSessionToken() { return sessionToken }

async function req(path, options = {}) {
  const url = `${API_BASE}${path}`
  const r = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(sessionToken ? { 'X-User-Token': sessionToken } : {}),
      ...(options.headers || {}),
    },
    ...options,
  })
  if (!r.ok) {
    let detail = ''
    try { detail = (await r.json()).detail || '' } catch (e) {}
    // 错误提示只带状态码 + 后端友好文案，绝不带接口地址（防内部路径泄露）
    throw new Error(detail || `请求失败（${r.status}）`)
  }
  return r.json()
}

export function useApi() {
  const pois = ref([])
  const caps = ref([])
  const capLog = ref([])
  const wsStats = ref({})
  const parties = ref([])
  const partyTypes = ref([])

  async function joinUser(payload) {
    return req('/api/users/join', { method: 'POST', body: JSON.stringify(payload) })
  }

  async function seedScenes() {
    return req('/api/scenes/seed', { method: 'POST' })
  }

  async function loadPOIs(category) {
    const q = category ? `?category=${category}` : ''
    pois.value = await req(`/api/scenes/pois${q}`)
    return pois.value
  }

  // 按定位坐标拉真实周边场景（场景随城市变）
  async function loadNearbyPOIs(lng, lat) {
    const q = new URLSearchParams({ lng, lat })
    pois.value = await req(`/api/scenes/nearby?${q}`)
    return pois.value
  }

  // 按定位坐标生成附近频道（频道随城市变）
  async function loadNearbyChannels(lng, lat) {
    const q = new URLSearchParams({ lng, lat })
    return req(`/api/channels/nearby?${q}`)
  }

  async function joinQueue(poiId, partySize = 2) {
    return req('/api/scenes/queue/join', {
      method: 'POST', body: JSON.stringify({ poi_id: poiId, party_size: partySize }),
    })
  }

  async function searchAMap(keywords, location) {
    const q = new URLSearchParams({ keywords, location: location || '121.4737,31.2304' })
    return req(`/api/scenes/search/amap?${q}`)
  }

  async function reverseGeo(lng, lat) {
    return req(`/api/scenes/reverse/${lng}/${lat}`)
  }

  async function direction(origin, destination) {
    const q = new URLSearchParams({ origin, destination })
    return req(`/api/scenes/direction?${q}`)
  }

  async function ipLocation() {
    return req(`/api/scenes/ip-location`)
  }

  async function history(channel) {
    return req(`/api/chat/history?channel=${encodeURIComponent(channel)}`)
  }

  async function loadCaps() {
    caps.value = (await req('/api/caps/list')).capabilities
    return caps.value
  }

  async function loadCapLog() {
    capLog.value = (await req('/api/caps/log')).log
    return capLog.value
  }

  async function loadStats() {
    wsStats.value = await req('/api/caps/stats')
    return wsStats.value
  }

  // ---------- 拼局 ----------
  async function seedParties(lng, lat, reset = false) {
    const q = []
    if (lng != null && lat != null) q.push(`lng=${lng}`, `lat=${lat}`)
    if (reset) q.push('reset=true')
    return req('/api/parties/seed' + (q.length ? '?' + q.join('&') : ''), { method: 'POST' })
  }

  async function loadPartyTypes() {
    partyTypes.value = (await req('/api/parties/types')).types
    return partyTypes.value
  }

  async function loadParties({ type, smoking, status, sort, lng, lat } = {}) {
    const q = new URLSearchParams()
    if (type) q.set('type', type)
    if (smoking !== undefined && smoking !== null) q.set('smoking', smoking)
    if (status) q.set('status', status)
    if (sort) q.set('sort', sort)
    if (lng !== undefined && lng !== null) q.set('lng', lng)
    if (lat !== undefined && lat !== null) q.set('lat', lat)
    const s = q.toString()
    parties.value = await req(`/api/parties${s ? '?' + s : ''}`)
    return parties.value
  }

  async function createParty(payload) {
    return req('/api/parties', { method: 'POST', body: JSON.stringify(payload) })
  }

  function joinBody(me, extra = {}) {
    return JSON.stringify({
      user_id: me.id, nickname: me.nickname, avatar: me.avatar,
      age: me.age || 0, gender: me.gender || '', zodiac: me.zodiac || '', resident: me.resident || '',
      lng: me.lng, lat: me.lat, ...extra,
    })
  }

  async function joinParty(partyId, me, extra = {}) {
    return req(`/api/parties/${partyId}/join`, {
      method: 'POST', body: joinBody(me, extra),
    })
  }

  async function leaveParty(partyId, me) {
    return req(`/api/parties/${partyId}/leave`, { method: 'POST', body: joinBody(me) })
  }

  async function updatePartyConditions(partyId, conditions) {
    return req(`/api/parties/${partyId}/conditions`, {
      method: 'PATCH', body: JSON.stringify(conditions),
    })
  }

  async function approveMember(partyId, memberId) {
    return req(`/api/parties/${partyId}/members/${memberId}/approve`, { method: 'POST' })
  }

  async function rejectMember(partyId, memberId) {
    return req(`/api/parties/${partyId}/members/${memberId}/reject`, { method: 'POST' })
  }

  async function kickMember(partyId, memberId) {
    return req(`/api/parties/${partyId}/members/${memberId}/kick`, { method: 'POST' })
  }

  async function getRoomMessages(partyId) {
    return req(`/api/parties/${partyId}/room`)
  }

  async function getCredit(userId) {
    return req(`/api/users/${userId}/credit`)
  }

  async function getHistory(userId) {
    return req(`/api/users/${userId}/history`)
  }

  // ---------- 手机号验证 ----------
  async function sendSmsCode(phone) {
    return req('/api/auth/send-code', { method: 'POST', body: JSON.stringify({ phone }) })
  }
  async function verifySmsCode(phone, code) {
    return req('/api/auth/verify-code', { method: 'POST', body: JSON.stringify({ phone, code }) })
  }
  async function authStatus() {
    return req('/api/auth/status')
  }

  // ---------- 赴约状态机 ----------
  async function startVote(partyId) {
    return req(`/api/parties/${partyId}/attendance/start-vote`, { method: 'POST' })
  }
  async function castVote(partyId, userId, vote) {
    return req(`/api/parties/${partyId}/attendance/vote`, {
      method: 'POST', body: JSON.stringify({ user_id: userId, vote }),
    })
  }
  async function kickVoter(partyId, memberId) {
    return req(`/api/parties/${partyId}/attendance/kick-voter`, {
      method: 'POST', body: JSON.stringify({ member_id: memberId }),
    })
  }
  async function markArrived(partyId, userId) {
    return req(`/api/parties/${partyId}/attendance/arrive`, {
      method: 'POST', body: JSON.stringify({ user_id: userId }),
    })
  }
  async function verifyArrival(partyId, memberId, result, reason) {
    return req(`/api/parties/${partyId}/attendance/verify`, {
      method: 'POST', body: JSON.stringify({ member_id: memberId, result, reason }),
    })
  }

  async function updateProfile(userId, payload) {
    return req(`/api/users/${userId}/profile`, { method: 'PATCH', body: JSON.stringify(payload) })
  }

  return {
    pois, caps, capLog, wsStats, parties, partyTypes,
    joinUser, seedScenes, loadPOIs, loadNearbyPOIs, loadNearbyChannels, joinQueue,
    searchAMap, reverseGeo, direction, ipLocation, history,
    loadCaps, loadCapLog, loadStats,
    seedParties, loadPartyTypes, loadParties, createParty, joinParty, leaveParty,
    updatePartyConditions, approveMember, rejectMember, kickMember, getRoomMessages, updateProfile, getCredit, getHistory,
    sendSmsCode, verifySmsCode, authStatus,
    startVote, castVote, kickVoter, markArrived, verifyArrival,
  }
}
