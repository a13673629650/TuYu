<template>
  <div class="chat-panel">
    <div class="chat-head">
      <div>
        <div class="ch-title">💬 {{ channel }}</div>
        <div class="ch-meta">基于高德定位 · 实时频道</div>
      </div>
      <div class="online-count">{{ members.length }} 人在线</div>
      <button class="chat-close" title="收起聊天" @click="$emit('close')">×</button>
    </div>

    <div class="msg-list" ref="msgList">
      <template v-for="msg in messages" :key="msg.id">
        <div v-if="msg.msg_type === 'system'" class="msg-sys">{{ msg.content }}</div>
        <div v-else-if="msg.msg_type === 'party_share'" class="msg" :class="{ mine: msg.user_id === me.id }">
          <img :src="avatarOf(msg.avatar)" />
          <div class="msg-body">
            <div class="msg-name">
              {{ msg.nickname }}
              <span class="msg-id" :class="msg.identity">{{ msg.identity === 'student' ? '🎓学生' : '🎭路人' }}</span>
              <span v-if="locText(msg)" class="msg-loc">📍 {{ locText(msg) }}</span>
              <span class="msg-time">· {{ msg.created_at }}</span>
            </div>
            <div class="party-share-card" @click="$emit('open-party', msg.extra?.party_id)">
              <div class="psc-tag">🎯 拼局邀请 · 点击进房</div>
              <div class="psc-title">{{ msg.extra?.title || msg.content }}</div>
              <div class="psc-meta">
                <span v-if="msg.extra?.type_name">{{ msg.extra.type_name }}</span>
                <span v-if="msg.extra?.poi_name">📍{{ msg.extra.poi_name }}</span>
                <span v-if="msg.extra?.joined != null">{{ msg.extra.joined }}/{{ msg.extra.capacity }} 席</span>
              </div>
              <div class="psc-desc" v-if="msg.extra?.description">{{ msg.extra.description }}</div>
              <div class="psc-actions">
                <button class="psc-open" @click.stop="$emit('open-party', msg.extra?.party_id)">💬 进入房间</button>
                <button class="psc-copy" @click.stop="copyShare(msg)" :title="'复制分享链接：' + shareUrl(msg)">🔗 复制链接</button>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="msg" :class="{ mine: msg.user_id === me.id }">
          <img :src="avatarOf(msg.avatar)" />
          <div class="msg-body">
            <div class="msg-name">
              {{ msg.nickname }}
              <span class="msg-id" :class="msg.identity">{{ msg.identity === 'student' ? '🎓学生' : '🎭路人' }}</span>
              <span v-if="locText(msg)" class="msg-loc">📍 {{ locText(msg) }}</span>
              <span class="msg-time">· {{ msg.created_at }}</span>
            </div>
            <div class="msg-bubble">{{ msg.content }}</div>
          </div>
        </div>
      </template>
      <div v-if="!messages.length" class="msg-sys">暂无消息，说句 hello 开始实时聊天 👋</div>
    </div>

    <div class="chat-input">
      <div class="input-row">
        <input v-model="draft" class="input-box" placeholder="发条消息，大家都能看到…" @keydown.enter="send" />
        <button class="send-btn" @click="send">➤</button>
      </div>
      <div class="input-tools">
        <button class="tool-btn" @click="showShare = !showShare">🎯 分享拼局</button>
        <button class="tool-btn" @click="sendQuick('📍 我在这里，来找我！')">📍 发送位置</button>
        <button class="tool-btn" @click="sendQuick('🍜 有人一起吃饭吗？')">🍜 约饭</button>
      </div>
      <div v-if="showShare" class="share-picker">
        <div class="share-picker-head">选择要分享到频道的拼局 <button @click="showShare = false">×</button></div>
        <div v-if="!shareable.length" class="share-empty">你还没有参与的拼局，先去发起或加入一局</div>
        <button v-for="p in shareable" :key="p.id" class="share-item" @click="shareParty(p)">
          <span class="share-item-icon">{{ typeIcon(p.type) }}</span>
          <span class="share-item-title">{{ p.title }}</span>
          <span class="share-item-slots">{{ p.joined }}/{{ p.capacity }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, watch } from 'vue'
import { AVATARS, distanceKm, PARTY_TYPE_MAP } from '../config'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  members: { type: Array, default: () => [] },
  channel: { type: String, default: '' },
  me: { type: Object, default: () => ({}) },
  parties: { type: Array, default: () => [] },
})
const emit = defineEmits(['send', 'close', 'open-party', 'toast'])

const draft = ref('')
const msgList = ref(null)
const showShare = ref(false)

// 只分享我参与的、未取消的拼局
const shareable = computed(() => props.parties.filter(p =>
  p.status !== 'cancelled' && (p.creator_id === props.me.id || (p.members || []).some(m => m.user_id === props.me.id))
))

function avatarOf(a) { return AVATARS[a] || AVATARS.fox }
function typeIcon(t) { return PARTY_TYPE_MAP[t]?.icon || '🎯' }

// 分享链接：同域 ?party=<id>，落地页自动进房
function shareUrl(msg) {
  const id = msg.extra?.party_id || ''
  const base = typeof location !== 'undefined' ? location.origin + location.pathname : ''
  return id ? `${base}?party=${encodeURIComponent(id)}` : ''
}

async function copyShare(msg) {
  const url = shareUrl(msg)
  if (!url) return
  try {
    await navigator.clipboard.writeText(url)
    emit('toast', '拼局链接已复制，发给朋友即可直接进房')
  } catch (e) {
    emit('toast', '复制失败，链接：' + url)
  }
}

function shareParty(p) {
  showShare.value = false
  const extra = {
    party_id: p.id, title: p.title, type_name: PARTY_TYPE_MAP[p.type]?.name || '',
    poi_name: p.poi_name || '', capacity: p.capacity, joined: p.joined,
    description: (p.description || '').slice(0, 120),
  }
  emit('send', `🎯 分享拼局「${p.title}」`, { msg_type: 'party_share', extra })
}

// 消息位置：发言坐标与我的坐标算距离；自己的消息标"我所在位置"
function locText(msg) {
  if (msg.user_id === props.me.id) return '我所在位置'
  if (msg.lng && msg.lat && props.me.lng && props.me.lat) {
    const d = distanceKm({ lng: msg.lng, lat: msg.lat }, { lng: props.me.lng, lat: props.me.lat })
    if (d == null) return '地图频道'
    return d < 1 ? `${Math.round(d * 1000)}m 内` : `距我 ${d.toFixed(1)}km`
  }
  return msg.lng && msg.lat ? '地图频道' : ''
}

function send() {
  const c = draft.value.trim()
  if (!c) return
  emit('send', c)
  draft.value = ''
}

function sendQuick(c) { emit('send', c) }

watch(() => props.messages.length, () => {
  nextTick(() => {
    if (msgList.value) msgList.value.scrollTop = msgList.value.scrollHeight
  })
})
</script>
