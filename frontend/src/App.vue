<template>
  <div class="app-shell">
    <!-- 顶栏 -->
    <header class="topbar">
      <div class="brand">
        <div class="brand-logo"><BrandMark /></div>
        <div>
          <div class="brand-name">图遇</div>
          <div class="brand-sub">TUYU</div>
        </div>
      </div>
      <div class="topbar-spacer"></div>

      <div class="stat-chip"><b>{{ members.length }}</b> 人在线</div>
      <div class="stat-chip"><b>{{ pois.length }}</b> 个场景点</div>
      <div class="stat-chip"><b>{{ parties.length }}</b> 个拼局</div>

      <div class="conn-pill" :class="{ off: !connected }">
        <span class="conn-dot"></span>
        {{ connected ? '实时已连接' : '重连中…' }}
      </div>

      <button class="cap-btn notif-btn" @click="toggleNotif">
        🔔 通知<span v-if="unreadCount" class="notif-badge">{{ unreadCount > 99 ? '99+' : unreadCount }}</span>
      </button>
      <button class="cap-btn" @click="toggleParties">🎯 拼局</button>
      <button class="cap-btn" @click="toggleChat">💬 聊天</button>
      <button class="cap-btn" @click="showProfile = true">👤 我的资料</button>
      <button class="cap-btn" @click="toggleCaps">⚡ 能力清单</button>

      <div class="me-chip">
        <img :src="avatarOf(me.avatar)" />
        <span>{{ me.nickname }}</span>
      </div>
    </header>

    <!-- 主体 -->
    <div class="main-area">
      <!-- 左侧栏 -->
      <aside class="sidebar">
        <div class="sidebar-section">
          <div class="section-title">📡 附近频道</div>
          <div v-for="(ch, ci) in channels" :key="ch.id" class="channel-item"
               :class="{ active: ch.id === channel }" @click="switchChannel(ch.id)">
            <span class="ch-zone-dot" :style="{ background: channelColor(ci), boxShadow: `0 0 8px ${channelColor(ci)}` }"></span>
            <span class="ch-name">{{ ch.name }}</span>
            <span class="ch-dist">{{ ch.radius }}</span>
          </div>
        </div>

        <div class="sidebar-section">
          <div class="section-title">🗺️ 场景图层</div>
          <div class="layer-item" @click="toggleLayer('channels')">
            <span class="swatch" style="background:#22D3EE;color:#22D3EE"></span>
            <span class="layer-name">频道覆盖水纹</span>
            <span class="toggle" :class="{ on: layers.channels }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('heat')">
            <span class="swatch" style="background:#F472B6;color:#F472B6"></span>
            <span class="layer-name">实时人流热力</span>
            <span class="toggle" :class="{ on: layers.heat }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('scenic')">
            <span class="swatch" style="background:#22D3EE;color:#22D3EE"></span>
            <span class="layer-name">热门景点</span>
            <span class="toggle" :class="{ on: layers.scenic }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('food')">
            <span class="swatch" style="background:#F472B6;color:#F472B6"></span>
            <span class="layer-name">美食排队</span>
            <span class="toggle" :class="{ on: layers.food }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('mall')">
            <span class="swatch" style="background:#A78BFA;color:#A78BFA"></span>
            <span class="layer-name">商城排队</span>
            <span class="toggle" :class="{ on: layers.mall }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('parking')">
            <span class="swatch" style="background:#34D399;color:#34D399"></span>
            <span class="layer-name">停车余位</span>
            <span class="toggle" :class="{ on: layers.parking }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('building')">
            <span class="swatch" style="background:#8B5CF6;color:#8B5CF6"></span>
            <span class="layer-name">3D 建筑</span>
            <span class="toggle" :class="{ on: layers.building }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('roles')">
            <span class="swatch" style="background:#5EEAD4;color:#5EEAD4"></span>
            <span class="layer-name">在线角色</span>
            <span class="toggle" :class="{ on: layers.roles }"></span>
          </div>
          <div class="layer-item" @click="toggleLayer('parties')">
            <span class="swatch" style="background:#FBBF24;color:#FBBF24"></span>
            <span class="layer-name">拼局活动</span>
            <span class="toggle" :class="{ on: layers.parties }"></span>
          </div>
        </div>

        <div class="sidebar-footer">
          <div class="howto">
            <b>玩法</b><br>
            · 点击头像 → 展开悬浮气泡开聊<br>
            · 点头像 Marker → 打开私聊<br>
            · 点场景图标 → 排队/车位/导航<br>
            · 多开标签页 → 体验多人实时
          </div>
        </div>
      </aside>

      <!-- 地图 -->
      <MapCanvas ref="mapRef" :pois="pois" :members="members" :scene="rt.scene"
                 :layers="layers" :me="me" :parties="parties"
                 :channels="channels" :active-channel="channel"
                 :room-members="roomBridgeMembers" :room-anchor="roomAnchor" :room-active="roomBridgeActive"
                 @open-chat="openChat" @join-queue="joinQueue" @route="routeTo"
                 @party-click="openPartiesAt" @amap-ready="onMapReady" @toast="toast" @log="addCapLog" />

      <!-- 聊天面板 -->
      <ChatPanel v-if="showChat" :messages="messages" :members="members" :channel="channel"
                 :me="me" :parties="parties" @send="sendChat" @close="showChat = false"
                 @open-party="openRoom" @toast="toast" />
    </div>

    <!-- 拼局抽屉 -->
    <PartyPanel v-if="showParties" :parties="parties" :pois="pois" :types="partyTypes"
                :me="me" :room-messages="roomMessages" :active-room-id="activeRoomId"
                :apply-events="applyEvents" :room-occupants="roomOccupants" :my-room-role="myRoomRole"
                :room-focus-tick="roomFocusTick"
                @close="showParties = false" @create="createParty" @join="joinParty"
                @locate="locateParty" @toast="toast" @open-room="openRoom" @select-room="selectRoom"
                @send-room="sendRoom" @approve="approveMember" @reject="rejectMember"
                @edit-conditions="editConditions" @open-profile="showProfile = true"
                @leave-room="leaveRoom" @quit-party="quitParty" @share-party="sharePartyToChannel"
                @start-vote="startVote" @cast-vote="castVote" @kick-voter="kickVoter"
                @arrive="markArrived" @verify="verifyArrival" />

    <!-- 我的资料弹窗 -->
    <div v-if="showProfile" class="modal-mask" @click.self="showProfile = false">
      <div class="modal profile-modal">
        <div class="modal-title">👤 我的资料 <span class="modal-hint">用于拼局准入判定，也可手动定位</span></div>

        <!-- 手机号身份 -->
        <div class="phone-card">
          <div>
            <span class="phone-label">手机号</span>
            <b v-if="phoneVerified">✅ {{ phoneMasked || '已验证' }}</b>
            <b v-else class="phone-unverified">未验证（游客）</b>
          </div>
          <button v-if="!phoneVerified" class="phone-verify-btn" @click="showProfile = false; openVerify()">去验证</button>
          <button v-else class="phone-logout-btn" @click="logout">退出登录</button>
        </div>

        <!-- 信誉积分卡片：仅验证手机号的正式身份展示；游客显示引导 -->
        <div v-if="!phoneVerified" class="credit-locked">
          <div class="locked-icon">🔒</div>
          <div class="locked-body">
            <b>信誉档案未开启</b>
            <span>信誉积分与手机号身份绑定。验证手机号后展示积分、周恢复与赴约统计。</span>
            <button class="phone-verify-btn" @click="showProfile = false; openVerify()">验证手机号开启</button>
          </div>
        </div>
        <div v-else class="credit-card">
          <div class="credit-head">
            <div class="credit-score">
              <span class="credit-label">信誉积分</span>
              <b :class="{ low: (credit?.credit ?? 100) < 80 }">{{ credit?.credit ?? 100 }}</b>
              <span class="credit-max">/{{ credit?.credit_max ?? 100 }}</span>
            </div>
            <button class="credit-refresh" @click="refreshCredit">🔄 刷新</button>
          </div>
          <div class="credit-bar"><i :style="{ width: ((credit?.credit ?? 100) / (credit?.credit_max ?? 100) * 100) + '%' }"></i></div>
          <div class="credit-restore" v-if="credit">
            <span>📅 每周恢复 +{{ credit.restore_per_week }}，下次 {{ credit.next_restore_at?.slice(5,16)?.replace('T',' ') || '—' }}</span>
            <span v-if="credit.restored_this_time" class="credit-gained">本次已恢复 +{{ credit.restored_this_time }}</span>
          </div>
          <div class="credit-stats" v-if="credit">
            <div><b>{{ credit.total_parties }}</b><span>拼局场次</span></div>
            <div><b>{{ credit.success_parties }}</b><span>成功成团</span></div>
            <div class="ok"><b>{{ credit.attended_parties }}</b><span>赴约</span></div>
            <div class="bad"><b>{{ credit.no_show_parties }}</b><span>不赴约</span></div>
          </div>
          <div class="credit-rule" v-if="credit">成团 8 分钟后退出扣 {{ credit.penalty_late_quit }} 分 · 成团不赴约扣 {{ credit.penalty_no_show }} 分</div>
          <!-- 拼局历史 -->
          <div class="history-block">
            <div class="history-head">
              <b>📜 拼局历史</b>
              <button class="credit-refresh" @click="refreshHistory">🔄 刷新</button>
            </div>
            <div v-if="!history?.items?.length" class="history-empty">还没有参与记录</div>
            <div v-else class="history-list">
              <div v-for="h in history.items" :key="h.party_id" class="history-item">
                <div class="hi-top">
                  <span class="hi-title">{{ h.title }}</span>
                  <span class="hi-status" :class="h.status">{{ historyStatus(h) }}</span>
                </div>
                <div class="hi-meta">
                  <span v-if="h.start_at">🕐 {{ h.start_at.slice(5,16).replace('T',' ') }}</span>
                  <span>📍 {{ h.poi_name || '未指定地点' }}</span>
                  <span v-if="h.is_creator">👑 我发起</span>
                </div>
                <div class="hi-bottom">
                  <span :class="'hi-att-'+h.my_attendance">{{ historyAtt(h) }}</span>
                  <span v-if="h.formed_at">✅ 已成团</span>
                  <span v-else-if="h.status === 'cancelled'">🚫 已取消</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="form-row grid2">
          <div><label>年龄</label><input v-model.number="profileForm.age" type="number" min="0" max="120" /></div>
          <div><label>性别</label>
            <select v-model="profileForm.gender">
              <option v-for="g in GENDERS" :key="g.value" :value="g.value">{{ g.label }}</option>
            </select>
          </div>
        </div>
        <div class="form-row">
          <label>星座</label>
          <select v-model="profileForm.zodiac">
            <option value="">未填写</option>
            <option v-for="z in ZODIACS" :key="z" :value="z">{{ z }}</option>
          </select>
        </div>
        <div class="form-row">
          <label>居住身份</label>
          <select v-model="profileForm.resident">
            <option value="">未填写</option>
            <option v-for="r in RESIDENTS" :key="r.value" :value="r.value">{{ r.label }}</option>
          </select>
        </div>
        <div class="form-row">
          <label>身份标签（二选一）</label>
          <div class="identity-choices">
            <button type="button" class="identity-chip" :class="{ active: profileForm.identity === 'student' }"
                    @click="pickIdentity('student')">🎓 学生</button>
            <button type="button" class="identity-chip" :class="{ active: profileForm.identity === 'passersby' }"
                    @click="pickIdentity('passersby')">🚶 路人甲</button>
            <button v-if="profileForm.identity" type="button" class="identity-clear" @click="pickIdentity('')">清除</button>
          </div>
        </div>
        <div v-if="profileForm.identity === 'student'" class="form-row">
          <label>学校名称 <span class="identity-verified" v-if="profileForm.school_verified">✅ 已认证</span></label>
          <input v-model="profileForm.school" placeholder="填写学校名称（填写即视为已认证）" />
        </div>
        <div v-if="profileForm.identity === 'passersby'" class="identity-note">🚶 路人甲身份仅展示「路人甲」标签，无需额外信息。</div>
        <div class="form-row geo-row">
          <button class="geo-btn" @click="locateMe">📍 开启地图定位（获取当前位置）</button>
          <span v-if="myLocation">{{ myLocation }}</span>
        </div>
        <div class="modal-warn">画像变更会自动重校验你已加入的拼局，不符合条件的将自动退出。</div>
        <div class="modal-actions">
          <button @click="showProfile = false">关闭</button>
          <button class="primary" @click="saveProfile">保存资料</button>
        </div>
      </div>
    </div>

    <!-- 手机号验证弹窗（敏感操作门禁） -->
    <div v-if="showVerify" class="modal-mask verify-mask" @click.self="closeVerify">
      <div class="modal verify-modal">
        <div class="modal-title">
          📱 手机号验证
          <button class="dm-close" @click="closeVerify">×</button>
        </div>
        <div class="verify-lead">为保护信誉体系，参加拼局、发起拼局、赴约投票与核验均需先验证手机号。</div>
        <div class="form-row">
          <label>手机号</label>
          <input v-model="verifyPhone" type="tel" maxlength="11" placeholder="11 位手机号" />
        </div>
        <div class="form-row">
          <label>验证码</label>
          <div class="verify-code-row">
            <input v-model="verifyCode" type="text" maxlength="6" placeholder="6 位验证码" />
            <button class="verify-send" :disabled="verifyCountdown > 0" @click="doSendCode">
              {{ verifyCountdown > 0 ? verifyCountdown + 's' : '获取验证码' }}
            </button>
          </div>
        </div>
        <div v-if="demoMode" class="verify-demo test-tip">
          🧪 当前为测试服，默认验证码 <b>{{ demoCode || '123456' }}</b>
          <button class="verify-fill" @click="verifyCode = demoCode || '123456'">一键填入</button>
          <div class="test-tip-sub">测试服不发送真实短信，输入该码或直接点“一键填入”即可完成体验</div>
        </div>
        <div v-else-if="demoCode" class="verify-demo">🧪 演示模式验证码：<b>{{ demoCode }}</b>（未配置阿里云短信，未真实下发）</div>
        <div v-if="verifyError" class="verify-error">{{ verifyError }}</div>
        <div class="modal-warn">游客可正常浏览、聊天；验证手机号后才能参加/发起拼局与赴约操作。</div>
        <div class="modal-actions">
          <button @click="closeVerify">稍后再说</button>
          <button class="primary" :disabled="verifying" @click="doVerifyCode">
            {{ verifying ? '验证中…' : '验证并继续' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 能力抽屉 -->
    <CapabilityDrawer v-if="showCaps" :capabilities="capabilities" :log="localCapLog"
                      @close="showCaps = false" />

    <!-- 通知中心 -->
    <NotificationCenter v-if="showNotif" :notifications="notifications"
                        @close="showNotif = false" @read-all="readAllNotif"
                        @clear="clearNotif" @jump="jumpNotification" />

    <!-- 私聊弹层（点头像开聊） -->
    <div v-if="privateChat" class="modal-mask dm-mask" @click.self="privateChat = null">
      <div class="modal dm-modal">
        <div class="modal-title">
          💬 与 {{ privateChat.nickname }} 私聊
          <button class="dm-close" @click="privateChat = null">×</button>
        </div>
        <div class="dm-distance">
          <span class="dm-id" :class="privateChat.identity">
            {{ privateChat.identity === 'student' ? '🎓 学生' + (privateChat.school ? ' · ' + privateChat.school : '') : '🎭 路人甲' }}
          </span>
          <span v-if="dmDistance" class="dm-dist">📍 距你 <b>{{ dmDistance }}</b></span>
        </div>
        <div class="dm-body">
          <div v-if="!privateMsgs.length" class="dm-empty">打个招呼，开启对话 👋</div>
          <div v-for="m in privateMsgs" :key="m.id" class="dm-msg" :class="{ mine: m.mine }">
            <div v-if="m.type === 'party'" class="dm-party-card" @click="openPartyFromDm(m.extra.party_id)">
              <div class="dpc-tag">🎯 拼局邀请 · 点击进房</div>
              <div class="dpc-title">{{ m.extra.title }}</div>
              <div class="dpc-meta">
                <span v-if="m.extra.type_name">{{ m.extra.type_name }}</span>
                <span v-if="m.extra.poi_name">📍{{ m.extra.poi_name }}</span>
                <span>{{ m.extra.joined }}/{{ m.extra.capacity }} 席</span>
              </div>
              <div v-if="m.extra.description" class="dpc-desc">{{ m.extra.description }}</div>
              <div class="dpc-actions">
                <button @click.stop="openPartyFromDm(m.extra.party_id)">💬 进入房间</button>
                <button @click.stop="copyPartyLink(m.extra.party_id)">🔗 复制链接</button>
              </div>
            </div>
            <span v-else class="dm-bubble">{{ m.content }}</span>
          </div>
        </div>
        <div class="dm-input-row">
          <input v-model="privateDraft" class="input-box" placeholder="说点什么…" @keydown.enter="sendPrivate" />
          <button class="send-btn" @click="sendPrivate">➤</button>
        </div>
        <div class="dm-tools">
          <button class="tool-btn" @click="showDmShare = !showDmShare">🎯 分享拼局给 TA</button>
        </div>
        <div v-if="showDmShare" class="share-picker dm-share-picker">
          <div class="share-picker-head">选择要私享给 {{ privateChat.nickname }} 的拼局 <button @click="showDmShare = false">×</button></div>
          <div v-if="!shareableDm.length" class="share-empty">你还没有参与的拼局，先去发起或加入一局</div>
          <button v-for="p in shareableDm" :key="p.id" class="share-item" @click="sharePartyToDm(p)">
            <span class="share-item-icon">{{ dmPartyIcon(p) }}</span>
            <span class="share-item-title">{{ p.title }}</span>
            <span class="share-item-slots">{{ p.joined }}/{{ p.capacity }}</span>
          </button>
        </div>
        <div class="modal-warn">私聊在当前频道内广播，仅你与该成员可见彼此的招呼语；分享的拼局卡片 TA 也能在频道里点到。</div>
      </div>
    </div>

    <!-- Toast -->
    <div class="toast-wrap">
      <div v-for="t in toasts" :key="t.id" class="toast">{{ t.text }}</div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch, nextTick } from 'vue'
import BrandMark from './components/BrandMark.vue'
import MapCanvas from './components/MapCanvas.vue'
import ChatPanel from './components/ChatPanel.vue'
import CapabilityDrawer from './components/CapabilityDrawer.vue'
import PartyPanel from './components/PartyPanel.vue'
import NotificationCenter from './components/NotificationCenter.vue'
import { useRealtime } from './composables/useRealtime'
import { useApi, setSessionToken, getSessionToken } from './composables/useApi'
import { AVATARS, AVATAR_NAMES, CHANNELS, GENDERS, ZODIACS, RESIDENTS, distanceKm, channelColor } from './config'

const api = useApi()
const channel = ref(CHANNELS[0].id)
const channels = ref([...CHANNELS])   // 定位后由高德动态生成附近频道
const cityName = ref('上海')          // 当前定位城市，频道/场景随它变

const me = ref({ id: 'me', nickname: '我', avatar: 'fox', color: '#22D3EE' })
const rt = useRealtime(channel, me)

const layers = reactive({ heat: true, roles: true, scenic: true, food: true, mall: true, parking: true, building: true, parties: true, channels: true })
const showCaps = ref(false)
const showParties = ref(false)
// 地图点拼局图标时自增，强制右侧抽屉切到“我的房间”页
const roomFocusTick = ref(0)
const showProfile = ref(false)
const showNotif = ref(false)
const showChat = ref(true)
const privateChat = ref(null)   // 点头像打开的私聊对象
const privateDraft = ref('')
const notifications = ref([])   // 通知中心：沉淀所有实时事件
const toasts = ref([])
const localCapLog = ref([])
const mapRef = ref(null)
let myMap = null

// 拼局房间 / 资料
const roomMessages = ref([])
const activeRoomId = ref('')
const applyEvents = ref([])
const myLocation = ref('')
const profileForm = reactive({ age: 0, gender: '', zodiac: '', resident: '', identity: '', school: '', school_verified: false })
// 信誉档案：周恢复 + 四项统计（仅验证手机号的正式身份）
const credit = ref(null)
const history = ref(null)
// 身份标签二选一：切学生清路人甲、切路人甲清学校
function pickIdentity(v) {
  profileForm.identity = v
  if (v !== 'student') { profileForm.school = ''; profileForm.school_verified = false }
  if (!v) { profileForm.identity = '' }
}
async function refreshCredit() {
  if (!me.value?.id || !phoneVerified.value) return
  try {
    credit.value = await api.getCredit(me.value.id)
  } catch (e) {}
}
async function refreshHistory() {
  if (!me.value?.id || !phoneVerified.value) return
  try {
    history.value = await api.getHistory(me.value.id)
  } catch (e) {}
}
function historyStatus(h) {
  return { open: '招募中', full: '已成团', cancelled: '已取消', closed: '已结束' }[h.status] || h.status
}
function historyAtt(h) {
  return { attended: '✅ 已赴约', no_show: '❌ 未赴约', left: '退出', pending: '待赴约' }[h.my_attendance] || h.my_attendance
}
watch(showProfile, (v) => { if (v) { refreshCredit(); refreshHistory() } })

// 手机号验证：敏感操作门禁
const showVerify = ref(false)
const phoneVerified = ref(false)
const phoneMasked = ref('')
const verifyPhone = ref('')
const verifyCode = ref('')
const verifyCountdown = ref(0)
const demoCode = ref('')
const demoMode = ref(false)          // 测试服假验证码模式：常驻提示默认验证码
const verifyError = ref('')
const verifying = ref(false)
let verifyTimer = null
let pendingAction = null   // 验证成功后要续做的敏感操作

async function refreshAuthStatus() {
  try {
    const s = await api.authStatus()
    phoneVerified.value = !!s.phone_verified
    phoneMasked.value = s.phone_masked || ''
    demoMode.value = !!s.demo_mode
    if (s.demo_code) demoCode.value = s.demo_code
    return s
  } catch (e) { return null }
}

function openVerify(action = null) {
  pendingAction = action
  verifyError.value = ''
  verifyCode.value = ''
  // 测试服假验证码：弹窗打开即常驻默认码，无需先点“获取验证码”
  demoCode.value = demoMode.value ? (demoCode.value || '123456') : ''
  showVerify.value = true
}
function closeVerify() {
  showVerify.value = false
  pendingAction = null
  if (verifyTimer) { clearInterval(verifyTimer); verifyTimer = null }
}

async function doSendCode() {
  verifyError.value = ''
  const phone = (verifyPhone.value || '').trim()
  if (!/^1[3-9]\d{9}$/.test(phone)) { verifyError.value = '请输入有效的 11 位手机号'; return }
  try {
    const r = await api.sendSmsCode(phone)
    demoCode.value = r.demo_code || ''
    toast(`验证码已发送至 ${r.phone_masked}`)
    verifyCountdown.value = r.expires_in || 60
    if (verifyTimer) clearInterval(verifyTimer)
    verifyTimer = setInterval(() => {
      verifyCountdown.value = Math.max(0, verifyCountdown.value - 1)
      if (verifyCountdown.value === 0 && verifyTimer) { clearInterval(verifyTimer); verifyTimer = null }
    }, 1000)
  } catch (e) { verifyError.value = '发送失败：' + e.message }
}

async function doVerifyCode() {
  verifyError.value = ''
  const phone = (verifyPhone.value || '').trim()
  const code = (verifyCode.value || '').trim()
  if (!phone || !code) { verifyError.value = '请填写手机号和验证码'; return }
  verifying.value = true
  try {
    const r = await api.verifySmsCode(phone, code)
    // 手机号 = 账号主键：后端返回 token + user，同号恢复历史身份，新号绑定当前游客
    const u = r.user || {}
    if (r.token) setSessionToken(r.token)
    phoneVerified.value = true
    phoneMasked.value = r.phone_masked || phone.slice(0, 3) + '****' + phone.slice(-4)
    Object.assign(me.value, u, { id: u.id || me.value.id })

    if (r.restored) {
      // 同号恢复：画像/信誉/身份标签随号入库，全部还原
      Object.assign(profileForm, {
        age: u.age || 0, gender: u.gender || '', zodiac: u.zodiac || '', resident: u.resident || '',
        identity: u.identity || 'passersby', school: u.school || '', school_verified: !!u.school_verified,
        lng: u.lng || profileForm.lng, lat: u.lat || profileForm.lat,
      })
      try { localStorage.setItem('map-pulse-profile', JSON.stringify(profileForm)) } catch (e) {}
      // 身份 id 变了 → 重连 WS，让服务端按恢复的身份关联位置/房间
      rt.switchChannel(channel.value)
      refreshCredit(); refreshHistory()
      toast('已恢复该手机号的账号与资料')
      pushNotification({ icon: '👤', title: '账号已恢复', body: `欢迎回来，${u.nickname || '旅人'}。信誉与资料已随手机号找回`, type: 'system' })
    } else {
      toast('手机号验证成功')
    }
    addCapLog('SMS.Verify', `${phoneMasked.value} ${r.restored ? '恢复账号' : '绑定新账号'}`)
    const action = pendingAction
    closeVerify()
    if (typeof action === 'function') await action()
  } catch (e) {
    verifyError.value = '验证失败：' + e.message
  } finally {
    verifying.value = false
  }
}

// 敏感操作门禁：未验证则弹验证框，验证后自动续做；已验证直接放行（由调用方继续执行主体）
// 注意：已验证时绝不能再调 action，否则 action 内再次 guardVerified → 无限递归栈溢出
function guardVerified(action, label) {
  if (phoneVerified.value) return false
  toast(`「${label}」需先验证手机号`)
  openVerify(action)
  return true
}

// 退出登录：清本地会话 + 资料还原默认游客（路人甲），可重新绑其它手机号。
// 服务端账号仍在（同号再验证可恢复），这里只清本地身份态。
async function logout() {
  if (!window.confirm('退出登录？本地资料会还原为游客（路人甲），再次验证手机号可恢复账号。')) return
  setSessionToken('')
  localStorage.removeItem('map-pulse-profile')
  // me 还原默认游客
  me.value = { id: 'me', nickname: '我', avatar: 'fox', color: '#22D3EE', identity: 'passersby', school: '' }
  Object.assign(profileForm, { age: 0, gender: '', zodiac: '', resident: '', identity: 'passersby', school: '', school_verified: false })
  phoneVerified.value = false
  phoneMasked.value = ''
  credit.value = null
  history.value = null
  showProfile.value = false
  // 以游客身份重新 join + 重连 WS
  try {
    const u = await api.joinUser({ channel: channel.value, lng: me.value.lng, lat: me.value.lat })
    setSessionToken(u.token)
    Object.assign(me.value, u, { id: u.id })
  } catch (e) {}
  rt.switchChannel(channel.value)
  try { await refreshAuthStatus() } catch (e) {}
  toast('已退出登录，当前为游客身份')
}

const members = computed(() => {
  // 按 id 去重：WebSocket 广播 + 本地兜底 me 可能同时含自己，避免地图上出现多个"我"
  const seen = new Set()
  const arr = []
  for (const m of rt.members.value) {
    if (!m?.id || seen.has(m.id)) continue
    seen.add(m.id); arr.push(m)
  }
  if (!seen.has(me.value.id)) {
    // 兜底坐标用自身实际位置，不再写死上海
    arr.push({ ...me.value, lng: me.value.lng || 121.4737, lat: me.value.lat || 31.2304 })
  }
  return arr
})

// 通知未读数
const unreadCount = computed(() => notifications.value.filter(n => !n.read).length)

// 把普通对象里的 ref 暴露为顶层 ref，模板中才能自动解包成数组
const pois = computed(() => api.pois.value)
const messages = computed(() => rt.messages.value)
const connected = computed(() => rt.connected.value)
const capabilities = computed(() => api.caps.value)
const parties = computed(() => api.parties.value)
const partyTypes = computed(() => api.partyTypes.value)

function avatarOf(a) { return AVATARS[a] || AVATARS.fox }

function toast(text) {
  const id = Date.now() + Math.random()
  toasts.value.push({ id, text })
  setTimeout(() => { toasts.value = toasts.value.filter(t => t.id !== id) }, 2800)
}

function addCapLog(cap, detail) {
  localCapLog.value.unshift({ capability: cap, detail, ts: Date.now() })
}

onMounted(async () => {
  // 0. 先读本地缓存画像（供 join 时带给服务端，避免入库后改画像撞冷却）
  let saved = {}
  try { saved = JSON.parse(localStorage.getItem('map-pulse-profile') || '{}') } catch (e) {}
  Object.assign(profileForm, saved)

  // 1. 恢复身份：有本地令牌先用它恢复同一账号（刷新后手机号绑定/信誉/身份标签都不丢）
  let recovered = false
  if (getSessionToken()) {
    try {
      const st = await api.authStatus()
      if (st?.user?.id) {
        const u = st.user
        setSessionToken(u.token || getSessionToken())
        me.value = { ...u, id: u.id }
        // 画像/身份随账号恢复；坐标不恢复，按当前定位重新取
        Object.assign(profileForm, {
          age: u.age || 0, gender: u.gender || '', zodiac: u.zodiac || '', resident: u.resident || '',
          identity: u.identity || 'passersby', school: u.school || '', school_verified: !!u.school_verified,
        })
        phoneVerified.value = !!st.phone_verified
        phoneMasked.value = st.phone_masked || ''
        recovered = true
      }
    } catch (e) {}
  }
  // 1.2 无有效本地身份才新建游客（把画像带上，服务端权威落库）
  if (!recovered) {
    try {
      const u = await api.joinUser({
        channel: channel.value,
        identity: saved.identity || 'passersby', school: saved.school || '',
        age: saved.age || 0, gender: saved.gender || '',
        zodiac: saved.zodiac || '', resident: saved.resident || '',
        lng: saved.lng, lat: saved.lat,
      })
      setSessionToken(u.token)
      me.value = { ...u, id: u.id }
    } catch (e) {
      Object.assign(me.value, saved)
      toast('后端未连接，使用本地身份')
    }
    // 手机号验证状态
    await refreshAuthStatus()
  }
  // 2. 场景种子 + POI
  try {
    await api.seedScenes()
    await api.loadPOIs()
  } catch (e) {
    toast('场景数据加载失败')
  }
  // 3. 能力清单
  try { await api.loadCaps() } catch (e) {}
  // 4. 拼局类型 + 种子 + 列表
  try {
    await api.loadPartyTypes()
    await api.seedParties()
    await api.loadParties()
  } catch (e) {
    toast('拼局数据加载失败')
  }
  // 5. 连 WebSocket（连接带令牌，服务端用真实身份关联位置与房间）
  rt.connect()

  // 6. 分享链接落地：?party=<id> 自动打开对应拼局房间
  try {
    const shareId = new URLSearchParams(location.search).get('party')
    if (shareId) {
      const target = parties.value.find(p => p.id === shareId)
      if (target) {
        openRoom(shareId)
        toast(`已从分享链接进入「${target.title}」`)
      } else {
        toast('分享的拼局不存在或已取消')
      }
    }
  } catch (e) {}
})

// 实时拼局变更 → 局部刷新列表
watch(() => rt.partyEvent.value, (ev) => {
  if (!ev) return
  api.loadParties().catch(() => {})
  const verbs = { create: '发起', join: '加入', leave: '退出', seats: '加席', apply: '申请加入',
                  approve: '通过申请', reject: '拒绝申请', conditions: '修改条件', kick: '踢出成员',
                  vote_start: '发起赴约投票', vote_auto_start: '自动发起赴约投票', vote_cast: '投票',
                  vote_passed: '全员通过赴约', vote_rejected: '赴约未成团', vote_timeout: '投票超时',
                  vote_kick: '踢出未投票成员', arrive: '上报到达', verify: '核验赴约', settled: '完成赴约结算' }
  // 赴约状态机关键节点：明确提示 + 沉淀通知
  const attendIcons = {
    vote_start: '🗳️', vote_auto_start: '🗳️', vote_passed: '✅', vote_rejected: '❌',
    vote_timeout: '⚠️', vote_kick: '⚠️', arrive: '📍', verify: '🔍', settled: '🏁',
  }
  if (attendIcons[ev.action]) {
    const icon = attendIcons[ev.action]
    const title = `${icon} ${verbs[ev.action]}：「${ev.party?.title || '拼局'}」`
    pushNotification({ kind: 'attendance', icon, title,
                       detail: ev.reason || ev.voter || '', partyId: ev.party?.id })
    toast(title)
    return
  }
  if (ev.action === 'apply') {
    applyEvents.value.unshift(ev)
    if (applyEvents.value.length > 20) applyEvents.value.pop()
    pushNotification({ kind: 'apply', icon: '📥', title: `${ev.applicant?.nickname || '有人'} 申请加入「${ev.party?.title || '拼局'}」`,
                       detail: ev.applicant?.message || '点击查看并处理', partyId: ev.party?.id })
    // 只给发起人弹提示
    if (ev.party?.creator_id === me.value.id) {
      toast(`📥 ${ev.applicant?.nickname} 申请加入你的「${ev.party?.title}」`)
    }
    return
  }
  if (ev.action === 'kick' && ev.system_message) {
    pushNotification({ kind: 'system', icon: '⚠️', title: ev.system_message.content, detail: ev.party?.title || '', partyId: ev.party?.id })
    toast(ev.system_message.content)
    return
  }
  // 条件变更也带系统提示 → 沉淀给全员
  if (ev.system_message) {
    pushNotification({ kind: 'system', icon: '📢', title: ev.system_message.content, detail: ev.party?.title || '', partyId: ev.party?.id })
  } else {
    pushNotification({ kind: 'party', icon: '🎯',
                       title: `${ev.party?.creator_name || '有人'} ${verbs[ev.action] || '更新'}了「${ev.party?.title || '拼局'}」`,
                       detail: ev.party?.poi_name || '', partyId: ev.party?.id })
  }
  toast(`${ev.party?.creator_name || '有人'} ${verbs[ev.action] || '更新'}了「${ev.party?.title || '拼局'}」`)
})

// 房间消息（含系统提示）→ 若正在看该房间则实时追加
watch(() => rt.partyRoomMsg.value, (ev) => {
  if (!ev || ev.party_id !== activeRoomId.value) return
  const m = ev.message
  if (m && !roomMessages.value.find(x => x.id === m.id)) roomMessages.value.push(m)
})

// 成员实时移动 → 刷新拼局坐标，距离自动重算（自己发的 partyRefresh 也触发）
watch(() => rt.locationEvent.value, (ev) => {
  if (!ev) return
  api.loadParties().catch(() => {})
})

// 房间在线占用者 / 我在房间的身份（模板自动解包）
// 后端按 WebSocket 连接推送占用者，同一用户多端/重连会重复出现 → 这里按用户 id 去重
const roomOccupants = computed(() => {
  const seen = new Set()
  const out = []
  for (const o of rt.roomOccupants.value) {
    if (!o?.id || seen.has(o.id)) continue
    seen.add(o.id)
    out.push(o)
  }
  return out
})
const myRoomRole = computed(() => rt.myRoomRole.value)

// 金色拱桥：每个房间成员连到「拼局地点」，成员之间不连线。
// 仅当我在房间里（非路人）才渲染；坐标优先用频道实时 members（跟随移动），否则回退到房间快照。
const roomBridgeMembers = computed(() => {
  if (!activeRoomId.value || !rt.myRoomRole.value || rt.myRoomRole.value === 'passerby') return []
  return roomOccupants.value
    .filter(o => o.role === 'member' && (o.lng || o.lat))
    .map(o => {
      const live = members.value.find(m => m.id === o.id)
      return {
        id: o.id, nickname: o.nickname,
        lng: live?.lng ?? o.lng, lat: live?.lat ?? o.lat,
      }
    })
})
// 拼局地点：当前活跃房间对应的拼局坐标（兜底用第一个 member 的位置避免线飞出去）
const roomAnchor = computed(() => {
  if (!activeRoomId.value) return null
  const p = parties.value.find(x => x.id === activeRoomId.value)
  if (p && p.lng && p.lat) return { lng: p.lng, lat: p.lat, title: p.title }
  const first = roomBridgeMembers.value[0]
  return first ? { lng: first.lng, lat: first.lat, title: '拼局地点' } : null
})
const roomBridgeActive = computed(() => roomBridgeMembers.value.length >= 1 && !!roomAnchor.value)

// ============ 通知中心：把所有实时事件沉淀成可回看的列表 ============
const NOTIF_KEY = 'map-pulse-notifications'
function loadNotif() {
  try {
    const arr = JSON.parse(localStorage.getItem(NOTIF_KEY) || '[]')
    notifications.value = Array.isArray(arr) ? arr.slice(0, 100) : []
  } catch (e) { notifications.value = [] }
}
function saveNotif() {
  try { localStorage.setItem(NOTIF_KEY, JSON.stringify(notifications.value.slice(0, 100))) } catch (e) {}
}
function pushNotification(notif) {
  if (!notif || !notif.title) return
  if (notifications.value[0]?.title === notif.title && notifications.value[0]?.ts && notif.ts - notifications.value[0].ts < 800) return
  notifications.value.unshift({ read: false, ts: Date.now(), ...notif })
  if (notifications.value.length > 100) notifications.value.pop()
  saveNotif()
}
function toggleNotif() { showNotif.value = !showNotif.value }
function readAllNotif() {
  notifications.value.forEach(n => { n.read = true })
  saveNotif()
}
function clearNotif() { notifications.value = []; saveNotif() }
function jumpNotification(n) {
  if (n.partyId) {
    showNotif.value = false
    showParties.value = true
    nextTick(() => { if (n.partyId) selectRoom(n.partyId) })
  }
}
loadNotif()

// 候选通知类型：成员进出 / 频道切换 / 拼局变更
watch(() => rt.events.value, (evs) => {
  const newest = evs?.[0]
  if (!newest) return
  const t = newest.type
  if (t === 'member_join') pushNotification({ kind: 'member', icon: '👋', title: `${newest.payload?.user?.nickname || '新成员'} 上线了`, detail: channel.value })
  else if (t === 'member_leave') pushNotification({ kind: 'member', icon: '👋', title: `${newest.payload?.user?.nickname || '成员'} 离开了`, detail: channel.value })
}, { deep: false })

function onMapReady(map) {
  myMap = map
  // 先用缓存坐标把地图挪到上次位置，避免闪回上海
  try {
    const saved = JSON.parse(localStorage.getItem('map-pulse-profile') || '{}')
    if (saved.lng && saved.lat) {
      map.setZoomAndCenter(15, [saved.lng, saved.lat])
      me.value.lng = saved.lng; me.value.lat = saved.lat
      myLocation.value = `${Number(saved.lng).toFixed(4)}, ${Number(saved.lat).toFixed(4)}（缓存）`
      // 缓存坐标也要联动频道+场景：定位 API 失败/刷新页面时，业务仍跟着缓存位置走
      refreshByLocation(saved.lng, saved.lat)
    }
  } catch (e) {}
  // 后台自动定位，成功后覆盖缓存坐标
  locateMe(false)
}

function toggleLayer(key) {
  layers[key] = !layers[key]
  toast(`${key} 图层已${layers[key] ? '开启' : '关闭'}`)
}

function switchChannel(id) {
  if (id === channel.value) return
  channel.value = id
  rt.switchChannel(id)
  toast('已切换到 ' + id)
}

function sendChat(content, opts = {}) {
  if (!rt.connected.value) { toast('未连接，稍候重试'); return }
  // 发言前同步一次自身坐标，保证后端 chat 消息带的位置快照=我头顶的位置
  if (me.value.lng && me.value.lat) rt.sendLocation(me.value.lng, me.value.lat)
  if (opts.msg_type === 'party_share') {
    rt.sendChat(content, opts.extra || {}, 'party_share')
  } else {
    rt.sendChat(content)
  }
  // 气泡由 chatBubble watch 统一驱动（定位到发言者自己头顶），这里不再手动弹到别人头上
}

// 频道消息气泡：定位到发言者自己的头像上方；自己发的也弹在自己头顶
watch(() => rt.chatBubble.value, (m) => {
  if (!m || !mapRef.value) return
  const speaker = {
    id: m.user_id, nickname: m.nickname, avatar: m.avatar,
    lng: m.lng, lat: m.lat, identity: m.identity,
  }
  // showBubbleAt 用发言坐标定位（没有地图 marker 的成员也能弹在正确位置）
  mapRef.value.showBubbleAt(speaker, {
    nickname: m.nickname, avatar: m.avatar, content: m.content,
    created_at: m.created_at || '刚刚',
  })
})

// 频道自动分裂：新频道实时并入频道列表并提示
watch(() => rt.channelNew.value, (ev) => {
  if (!ev?.channel) return
  const ch = ev.channel
  if (!channels.value.some(c => c.id === ch.id)) {
    channels.value.unshift({ id: ch.id, name: ch.name, center: ch.center, radius: ch.radius })
  }
  toast(`🎉 人群聚集，已自动生成频道「${ch.name}」`)
  pushNotification({ icon: '📢', title: '新频道已开启', body: `「${ch.name}」由附近 ${ch.members || 0} 人聚集自动创建`, type: 'channel' })
})

const privateMsgs = ref([])
const showDmShare = ref(false)
// 私聊可分享：我发起或参与的、未取消的拼局（与频道分享同一套筛选）
const shareableDm = computed(() => parties.value.filter(p =>
  p.status !== 'cancelled' && (p.creator_id === me.value.id || (p.members || []).some(m => m.user_id === me.value.id))
))
function dmPartyIcon(p) { return (partyTypes.value.find(t => t.type === p.type) || {}).icon || '🎯' }

// 私聊分享：窗口内出卡片，同时在频道发一条 @对方的 party_share，TA 点卡片即可进房
function sharePartyToDm(p) {
  if (!p?.id || !privateChat.value) return
  showDmShare.value = false
  const typeName = (partyTypes.value.find(t => t.type === p.type) || {}).name || ''
  const extra = {
    party_id: p.id, title: p.title, type_name: typeName,
    poi_name: p.poi_name || '', capacity: p.capacity, joined: p.joined,
    description: (p.description || '').slice(0, 120),
  }
  privateMsgs.value.push({ id: Date.now(), type: 'party', extra, mine: true })
  privateDraft.value = ''
  if (!rt.connected.value) { toast('未连接，稍候重试'); return }
  rt.sendChat(`@${privateChat.value.nickname} 🎯 分享拼局「${p.title}」`, extra, 'party_share')
  toast(`已把「${p.title}」分享给 ${privateChat.value.nickname}`)
}

function openPartyFromDm(id) {
  if (!id) return
  privateChat.value = null
  openRoom(id)
}

async function copyPartyLink(id) {
  if (!id) return
  const url = `${location.origin}${location.pathname}?party=${encodeURIComponent(id)}`
  try {
    await navigator.clipboard.writeText(url)
    toast('拼局链接已复制，发给朋友即可直接进房')
  } catch (e) {
    toast('复制失败，链接：' + url)
  }
}
// 私聊对象与我的实时距离（高德坐标算，对方移动时跟随刷新）
const dmDistance = computed(() => {
  const p = privateChat.value
  if (!p || !me.value.lng || !me.value.lat) return ''
  // 优先用实时广播里的坐标（跟随对方移动），否则用点击时的快照
  const live = members.value.find(m => m.id === p.id) || p
  if (!live.lng || !live.lat) return ''
  const d = distanceKm({ lng: live.lng, lat: live.lat }, { lng: me.value.lng, lat: me.value.lat })
  if (d == null) return ''
  return d < 1 ? `${Math.round(d * 1000)} m` : `${d.toFixed(1)} km`
})
function openChat(member) {
  // 不能和自己私聊：地图头像列表里包含自己，点自己直接拦掉
  if (!member || (member.id && member.id === me.value.id)) {
    toast('不能和自己私聊 😄')
    return
  }
  privateChat.value = member
  privateMsgs.value = []
  privateDraft.value = ''
  addCapLog('AMap.Marker', `打开与 ${member.nickname} 的私聊`)
}

function toggleChat() { showChat.value = !showChat.value }

function sendPrivate() {
  const c = privateDraft.value.trim()
  if (!c || !privateChat.value) return
  privateMsgs.value.push({ id: Date.now(), content: c, mine: true })
  privateDraft.value = ''
  rt.sendChat(`@${privateChat.value.nickname} ${c}`)
  if (mapRef.value) mapRef.value.showBubbleAt(privateChat.value, { nickname: me.value.nickname, avatar: me.value.avatar, content: c, created_at: '刚刚' })
}

function sendQuickTo(member) {
  const c = `嗨 ${member.nickname}，我在地图上看到你了！`
  rt.sendChat(c)
  if (mapRef.value) mapRef.value.showBubbleAt(member, { nickname: me.value.nickname, avatar: me.value.avatar, content: c, created_at: '刚刚' })
}

async function joinQueue(poi) {
  try {
    const r = await api.joinQueue(poi.id, 2)
    toast(`取号成功！${poi.name} 第 ${r.ticket_no} 号，约等 ${r.wait_min} 分钟`)
  } catch (e) {
    toast('取号失败：' + e.message)
  }
}

async function routeTo(poi) {
  toast(`正在规划到「${poi.name}」的路线…`)
  // 前端真实调用高德步行规划（通过后端代理）
  try {
    await api.direction('121.4737,31.2304', `${poi.lng},${poi.lat}`)
    addCapLog('AMap.Web.Direction.Walking', `到 ${poi.name}`)
    toast(`路线已规划到 ${poi.name}（能力调用已记录）`)
  } catch (e) {
    toast('路径规划调用失败')
  }
}

function toggleParties() {
  showParties.value = !showParties.value
  if (showParties.value) api.loadParties().catch(() => {})
}

async function createParty(payload, cb) {
  // 建局需手机号验证：未验证时弹框，验证后自动续做本次建局
  if (guardVerified(() => createParty(payload, cb), '发起拼局')) return
  try {
    const out = await api.createParty({
      ...payload,
      // 实时局 50km 围栏依赖局的真实坐标；建局时带上我的定位，避免落到默认上海
      lng: payload.lng ?? me.value.lng,
      lat: payload.lat ?? me.value.lat,
      creator_id: me.value.id,
      creator_name: me.value.nickname,
      creator_avatar: me.value.avatar,
    })
    toast(`拼局已发布：${out.title}（${out.smoking ? '可抽烟' : '无烟'}）`)
    await api.loadParties()
    addCapLog('Party.create', `${out.type} · ${out.title}`)
    if (cb) cb(true)
  } catch (e) {
    // 后端权威门禁：前端状态过期时兜底弹验证框，验证后续做
    if (String(e.message).includes('PHONE_REQUIRED')) { phoneVerified.value = false; openVerify(() => createParty(payload, cb)); return }
    toast('发布失败：' + e.message)
    if (cb) cb(false)
  }
}

async function joinParty(p, extra = {}) {
  // 参加拼局需已验证身份（未验证弹框，验证后自动续做；已验证放行不递归）
  if (guardVerified(() => joinParty(p, extra), '参加拼局')) return
  try {
    const out = await api.joinParty(p.id, me.value, extra)
    if (out.pending) { toast(`申请已提交给发起人，等待审批`); await api.loadParties(); return }
    if (out.duplicate) { toast(out.reason || '你已经在这个拼局里了'); return }
    toast(`已加入「${p.title}」· ${out.joined}/${out.capacity} 席 · 占 ${out.seats_added || 1} 席`)
    await api.loadParties()
    addCapLog('Party.join', `${p.title} · 占 ${out.seats_added || 1} 席`)
  } catch (e) {
    if (String(e.message).includes('PHONE_REQUIRED')) { phoneVerified.value = false; openVerify(() => joinParty(p, extra)); return }
    toast('加入失败：' + e.message)
  }
}

// ---------- 拼局房间 ----------
async function selectRoom(id) {
  if (activeRoomId.value && activeRoomId.value !== id) rt.leaveRoom(activeRoomId.value)
  activeRoomId.value = id
  roomMessages.value = []
  rt.roomOccupants.value = []
  rt.myRoomRole.value = null
  if (!id) return
  try {
    roomMessages.value = await api.getRoomMessages(id)
    rt.joinRoom(id)
  } catch (e) {
    toast('房间消息加载失败：' + e.message)
  }
}

// 退出房间：仅离开聊天室 WebSocket 订阅，不影响拼局成员身份
function leaveRoom(id) {
  if (!id) return
  rt.leaveRoom(id)
  activeRoomId.value = ''
  roomMessages.value = []
  rt.roomOccupants.value = []
  rt.myRoomRole.value = null
  toast('已退出房间（拼局成员身份保留）')
}

// 退出拼局：真正离局，成团超 8 分钟且未签到会扣分
async function quitParty(p) {
  if (!p) return
  const mine = (p.members || []).find(m => m.user_id === me.value.id)
  const formed = p.formed_at ? (Date.now() - new Date(p.formed_at).getTime()) / 60000 : -1
  const willPenalty = formed > 8 && (!mine || !mine.attendance || mine.attendance === 'pending')
  const isHost = p.creator_id === me.value.id
  const others = (p.members || []).filter(m => m.user_id !== me.value.id && m.status === 'joined')
  let tip = `确认退出「${p.title}」？`
  if (isHost) {
    tip = others.length
      ? `你是房主，退出后房主身份将转移给「${others[0].nickname}」。${willPenalty ? '\n⚠ 已成团超 8 分钟且未签到，将扣 10 信誉分。' : ''}\n确认退出？`
      : `你是房主且房间仅剩你一人，退出将解散该拼局。确认退出？`
  } else if (willPenalty) {
    tip = `「${p.title}」已成团超过 8 分钟且你未签到，退出将扣 10 信誉分。确认退出？`
  }
  if (!window.confirm(tip)) return
  try {
    const out = await api.leaveParty(p.id, me.value)
    if (out.left_ok) {
      rt.leaveRoom(p.id)
      activeRoomId.value = ''
      rt.roomOccupants.value = []
      rt.myRoomRole.value = null
      if (out.dissolved) {
        toast('你是房主，房间仅剩你一人，拼局已解散')
      } else if (out.transfer) {
        toast(`已退出 · 房主身份已转移给 ${out.transfer.to}`)
        pushNotification({ icon: '👑', title: `你已退出「${p.title}」`, body: `房主身份已转移给 ${out.transfer.to}`, type: 'system' })
      }
      if (out.penalty) {
        toast(`已退出 · 扣 ${out.penalty.deducted} 信誉分（当前 ${out.penalty.credit}）`)
        pushNotification({ icon: '⚠️', title: `退出「${p.title}」扣 ${out.penalty.deducted} 信誉分`, body: out.penalty.reason, type: 'credit' })
      } else if (!out.dissolved && !out.transfer) {
        toast('已退出拼局')
      }
      await refreshCredit()
      await api.loadParties()
    } else {
      toast('退出失败：' + (out.reason || '未知原因'))
    }
  } catch (e) { toast('退出失败：' + e.message) }
}

function openRoom(id) {
  showParties.value = true
  nextTick(() => {
    // 切到房间 tab：Panel 内部 mode 无外部入口，用 activeRoomId 触发其展示
    selectRoom(id)
  })
}

function sendRoom({ partyId, content }) {
  if (!rt.sendRoomChat(partyId, content)) toast('未连接，稍候重试')
}

// 房间内“分享到频道”：把拼局卡片发到当前聊天频道，并打开聊天面板
function sharePartyToChannel(p) {
  if (!p?.id) return
  if (!rt.connected.value) { toast('未连接，稍候重试'); return }
  const typeName = (partyTypes.value.find(t => t.type === p.type) || {}).name || ''
  const extra = {
    party_id: p.id, title: p.title, type_name: typeName,
    poi_name: p.poi_name || '', capacity: p.capacity, joined: p.joined,
    description: (p.description || '').slice(0, 120),
  }
  rt.sendChat(`🎯 分享拼局「${p.title}」`, extra, 'party_share')
  showChat.value = true
  showParties.value = false
  toast(`已把「${p.title}」分享到频道`)
}

async function approveMember({ partyId, memberId }) {
  try {
    await api.approveMember(partyId, memberId)
    applyEvents.value = applyEvents.value.filter(e => e.applicant?.member_id !== memberId)
    toast('已通过申请')
    await api.loadParties()
  } catch (e) { toast('审批失败：' + e.message) }
}

async function rejectMember({ partyId, memberId }) {
  try {
    await api.rejectMember(partyId, memberId)
    applyEvents.value = applyEvents.value.filter(e => e.applicant?.member_id !== memberId)
    toast('已拒绝申请')
    await api.loadParties()
  } catch (e) { toast('操作失败：' + e.message) }
}

async function editConditions({ partyId, conditions }) {
  try {
    const out = await api.updatePartyConditions(partyId, conditions)
    await api.loadParties()
    if (out.kicked?.length) {
      toast(`已更新条件，${out.kicked.length} 人不符合并自动退出`)
    } else {
      toast('条件已更新，现有成员全部符合')
    }
  } catch (e) { toast('修改条件失败：' + e.message) }
}

// ---------- 赴约状态机 ----------
async function startVote(partyId) {
  if (guardVerified(() => startVote(partyId), '发起赴约投票')) return
  try {
    const out = await api.startVote(partyId)
    toast('已发起赴约投票（5 分钟内全员赞成方可成团）')
    await api.loadParties()
    addCapLog('Attendance.vote', `${out.title} · 发起投票`)
  } catch (e) { toast('发起投票失败：' + e.message) }
}

async function castVote({ partyId, vote }) {
  try {
    const out = await api.castVote(partyId, me.value.id, vote)
    toast(vote === 'approve' ? '已投赞成票' : '已投反对票')
    await api.loadParties()
    addCapLog('Attendance.vote', `${out.title} · 我投 ${vote}`)
  } catch (e) { toast('投票失败：' + e.message) }
}

async function kickVoter({ partyId, memberId }) {
  if (guardVerified(() => kickVoter({ partyId, memberId }), '踢出未投票成员')) return
  try {
    const out = await api.kickVoter(partyId, memberId)
    toast(out.penalty ? `已移出成员，扣 ${out.penalty.deducted} 信誉分（不计未赴约）` : '已移出成员')
    await api.loadParties()
    await refreshCredit()
  } catch (e) { toast('操作失败：' + e.message) }
}

async function markArrived(partyId) {
  try {
    const out = await api.markArrived(partyId, me.value.id)
    toast('已上报到达，等待发起人核验')
    await api.loadParties()
    addCapLog('Attendance.arrive', `${out.title} · 我上报到达`)
  } catch (e) { toast('上报失败：' + e.message) }
}

async function verifyArrival({ partyId, memberId, result, reason }) {
  if (guardVerified(() => verifyArrival({ partyId, memberId, result, reason }), '核验赴约')) return
  try {
    const out = await api.verifyArrival(partyId, memberId, result, reason || '')
    toast(result === 'confirmed' ? '已确认该成员赴约' : (out.penalty ? `已判未赴约，扣 ${out.penalty.deducted} 分` : '已判未赴约'))
    await api.loadParties()
    await refreshCredit()
  } catch (e) { toast('核验失败：' + e.message) }
}

// ---------- 我的资料 / 定位 ----------
async function saveProfile() {
  try {
    const out = await api.updateProfile(me.value.id, profileForm)
    Object.assign(me.value, profileForm)
    // 立即同步地图成员快照里自己那条（不等 WS 广播），身份标签当场更新
    const u = out.user || {}
    const idx = rt.members.value.findIndex(m => m.id === me.value.id)
    if (idx >= 0) {
      const next = [...rt.members.value]
      next[idx] = { ...next[idx], identity: u.identity ?? profileForm.identity,
                    school: u.school ?? profileForm.school,
                    school_verified: u.school_verified ?? profileForm.school_verified }
      rt.members.value = next
    }
    localStorage.setItem('map-pulse-profile', JSON.stringify(profileForm))
    if (out.kicked) {
      toast(`资料已保存，${out.kicked} 个不符条件的拼局已自动退出`)
    } else {
      toast('资料已保存' + (out.profile_changed ? '，拼局准入已重算' : ''))
    }
    showProfile.value = false
    await api.loadParties()
  } catch (e) {
    // 429 冷却提示直接透传后端的剩余秒数
    toast(e.message.includes('429') ? e.message.replace(/^\d+\s*/, '') : '保存失败：' + e.message)
  }
}

// 定位成功后：按新坐标刷新附近频道 + 真实场景 POI（业务随定位变的核心）
let lastRefreshKey = ''
let autoChannelSwitched = false   // 自动进最近频道只做一次，避免运行期反复重连 WS
async function refreshByLocation(lng, lat) {
  // 约 1km 网格内不重复拉取，避免定位抖动导致反复调 API
  const key = `${lng.toFixed(2)},${lat.toFixed(2)}`
  if (key === lastRefreshKey) return
  lastRefreshKey = key
  // 1. 附近频道（真实地标生成），失败降级现有频道
  try {
    const out = await api.loadNearbyChannels(lng, lat)
    // 逆地理失败时后端会降级成「附近·夜聊」这类占位频道 —— 不能拿它覆盖真实地标频道，
    // 否则两个用户的客户端会各自落进「附近」频道、彼此收不到消息，看起来像实时功能坏了。
    const degraded = out?.degraded === true || String(out?.channels?.[0]?.id || '').startsWith('附近')
    if (degraded) {
      lastRefreshKey = ''   // 允许下次定位/重试时再拉一次真实地标
      addCapLog('AMap.Web.Channel.Gen', '逆地理降级：保留当前真实地标频道')
    }
    if (out?.channels?.length && !degraded) {
      channels.value = out.channels
      cityName.value = out.city || cityName.value
      // 进来就在「离自己最近」的频道（自己的频道），不在默认上海频道发言
      const stillHere = out.channels.find(c => c.id === channel.value && c.id !== CHANNELS[0].id)
      // ⚠️ 只在「首次定位 + 还没说过话 + 没进拼局房间」时自动切：
      // switchChannel 会清空消息并重连 WS，运行期再切会让刚发的消息凭空消失、在线名单抖动。
      const canAutoSwitch = !autoChannelSwitched && rt.messages.value.length === 0 && !activeRoomId.value
      if (!stillHere && canAutoSwitch) {
        autoChannelSwitched = true
        const nearest = [...out.channels].sort((a, b) => {
          const da = a.center ? distanceKm({ lng, lat }, { lng: a.center[0], lat: a.center[1] }) : Infinity
          const db = b.center ? distanceKm({ lng, lat }, { lng: b.center[0], lat: b.center[1] }) : Infinity
          return da - db
        })[0]
        const target = nearest?.id || out.channels[0].id
        channel.value = target
        rt.switchChannel(target)
        addCapLog('Channel.Nearest', `自动进入离我最近的频道「${target}」`)
      }
      addCapLog('AMap.Web.Channel.Gen', `${cityName.value} · ${out.channels.length} 个附近频道`)
    }
  } catch (e) {
    lastRefreshKey = ''   // 请求失败也允许重试，否则一次抖动就永久停在默认频道
  }
  // 2. 真实周边场景，失败 useApi 内部已降级种子平移
  try {
    const list = await api.loadNearbyPOIs(lng, lat)
    addCapLog('AMap.Web.Nearby.POI', `${cityName.value} · ${list.length} 个真实场景点`)
  } catch (e) {}
  // 3. 种子拼局锚定到当前定位，避免实时局 50km 校验下异地用户全军覆没
  try {
    const seedOut = await api.seedParties(lng, lat)
    if (seedOut?.patched || seedOut?.status === 'seeded') await api.loadParties()
    addCapLog('Party.Anchor', `种子拼局锚定到 ${cityName.value} · ${lng.toFixed(3)},${lat.toFixed(3)}`)
  } catch (e) {}
}

// 统一落地定位结果：更新自身坐标、移动地图、写缓存、回写服务端、广播位置
function applyMyLocation(lng, lat, source, silent = false) {
  me.value.lng = lng; me.value.lat = lat
  myLocation.value = `${lng.toFixed(4)}, ${lat.toFixed(4)}（${source}）`
  rt.sendLocation(lng, lat)
  if (mapRef.value) mapRef.value.focusAt(lng, lat, source === '精确定位' ? 16 : 14)
  // 缓存进画像：刷新后地图直接恢复到这里，不再回到上海
  profileForm.lng = lng; profileForm.lat = lat
  try { localStorage.setItem('map-pulse-profile', JSON.stringify(profileForm)) } catch (e) {}
  if (me.value.id) api.updateProfile(me.value.id, { lng, lat }).catch(() => {})
  addCapLog('AMap.Geolocation', `定位成功(${source}) ${myLocation.value}`)
  // 业务随定位变：刷新频道 + 场景
  refreshByLocation(lng, lat)
  if (!silent) toast(`定位成功（${source}）`)
}

// 高德 IP 定位兜底：Geolocation 插件已在 index.html 加载，直接复用，绝不重复加载脚本
function amapIPLocate(done) {
  const run = () => {
    try {
      const geo = new window.AMap.Geolocation({
        enableHighAccuracy: false,
        timeout: 10000,
        useNative: false,   // 强制走 IP 定位，绕开 HTTP 下被浏览器拒绝的原生定位
        showMarker: false,
      })
      geo.getCurrentPosition((status, result) => {
        if (status === 'complete' && result.position) {
          done(true, result.position.lng, result.position.lat)
        } else {
          done(false)
        }
      })
    } catch (e) { done(false) }
  }
  if (window.AMap && window.AMap.Geolocation) run()
  else if (window.AMap) window.AMap.plugin('AMap.Geolocation', run)
  else done(false)
}

// 浏览器原生定位（localhost / HTTPS 下可用，局域网 HTTP 会被拒）
function browserLocate(done) {
  if (!navigator.geolocation) { done(false); return }
  navigator.geolocation.getCurrentPosition(
    pos => done(true, pos.coords.longitude, pos.coords.latitude),
    () => done(false),
    { enableHighAccuracy: false, timeout: 6000, maximumAge: 300000 }
  )
}

// 服务端 IP 定位兜底：不依赖浏览器权限，本地访问按出口公网 IP 归属地定位
async function serverIPLocate() {
  try {
    const out = await api.ipLocation()
    if (out && out.ok && out.lng && out.lat) {
      return { ok: true, lng: out.lng, lat: out.lat, city: out.city || out.province || '' }
    }
  } catch (e) {}
  return { ok: false }
}

// manual=true 用户主动点击；false 启动时后台自动定位
function locateMe(manual = true) {
  if (manual) toast('正在获取定位…')
  browserLocate(async (ok, lng, lat) => {
    if (ok) { applyMyLocation(lng, lat, '精确定位', !manual); return }
    // 浏览器定位被拒（局域网 HTTP）→ 高德 JS IP 定位
    amapIPLocate(async (ok2, lng2, lat2) => {
      if (ok2) { applyMyLocation(lng2, lat2, 'IP定位·城市级', !manual); return }
      // 高德 JS IP 定位也被拒 → 服务端 Web 服务 IP 定位兜底
      const srv = await serverIPLocate()
      if (srv.ok) {
        applyMyLocation(srv.lng, srv.lat, `IP定位·${srv.city || '城市级'}`, !manual)
      } else if (manual) {
        toast('定位失败，地图保留当前位置')
      }
    })
  })
}

function locateParty(p) {
  if (mapRef.value && p.lng && p.lat) {
    try { mapRef.value.focusAt(p.lng, p.lat) } catch (e) {}
  }
}

// 点地图上的拼局图标：直接把右侧抽屉切到该拼局的房间，并让地图聚焦过去
function openPartiesAt(p) {
  showParties.value = true
  roomFocusTick.value++
  api.loadParties().catch(() => {})
  if (p?.id) {
    locateParty(p)
    nextTick(() => selectRoom(p.id))
  }
}

async function toggleCaps() {
  showCaps.value = !showCaps.value
  if (showCaps.value) {
    try { await api.loadCapLog() } catch (e) {}
    // 合并本地 + 后端日志
    const merged = [...localCapLog.value, ...(api.capLog.value || []).map(l => ({
      capability: l.capability, detail: l.detail, ts: l.ts,
    }))]
    merged.sort((a, b) => b.ts - a.ts)
    localCapLog.value = merged
  }
}
</script>
