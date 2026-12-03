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
        <button class="tool-btn" @click="sendQuick('📍 我在这里，来找我！')">📍 发送位置</button>
        <button class="tool-btn" @click="sendQuick('🍜 有人一起吃饭吗？')">🍜 约饭</button>
        <button class="tool-btn" @click="sendQuick('🏛️ 有人去景点吗？')">🏛️ 约逛</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, watch } from 'vue'
import { AVATARS, distanceKm } from '../config'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  members: { type: Array, default: () => [] },
  channel: { type: String, default: '' },
  me: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['send', 'close'])

const draft = ref('')
const msgList = ref(null)

function avatarOf(a) { return AVATARS[a] || AVATARS.fox }

// 消息位置：发言坐标与我的坐标算距离；自己的消息标"我所在位置"
function locText(msg) {
  if (msg.user_id === props.me.id) return '我所在位置'
  if (msg.lng && msg.lat && props.me.lng && props.me.lat) {
    const d = distanceKm({ lng: msg.lng, lat: msg.lat }, { lng: props.me.lng, lat: props.me.lat })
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
