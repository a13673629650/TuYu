<template>
  <div class="notif-drawer">
    <div class="notif-head">
      <span style="font-size:20px">🔔</span>
      <h3>通知中心</h3>
      <span class="notif-count" v-if="unread">{{ unread }} 条未读</span>
      <button class="close" @click="$emit('close')">×</button>
    </div>
    <div class="notif-actions">
      <button @click="$emit('read-all')">✓ 全部已读</button>
      <button @click="$emit('clear')">🗑 清空</button>
    </div>
    <div class="notif-body">
      <div v-if="!items.length" class="notif-empty">
        <div style="font-size:32px">📭</div>
        <p>暂无通知</p>
        <span>拼局申请、成员动态、系统提示会沉淀在这里</span>
      </div>
      <div v-for="(n, i) in items" :key="i" class="notif-item"
           :class="{ unread: !n.read, clickable: !!n.partyId }" @click="onClick(n)">
        <div class="notif-icon">{{ n.icon || '📢' }}</div>
        <div class="notif-content">
          <div class="notif-title">{{ n.title }}</div>
          <div class="notif-detail" v-if="n.detail">{{ n.detail }}</div>
          <div class="notif-time">{{ fmtTime(n.ts) }}</div>
        </div>
        <span class="notif-dot" v-if="!n.read"></span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({
  notifications: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'read-all', 'clear', 'jump'])
const items = computed(() => props.notifications || [])
const unread = computed(() => items.value.filter(n => !n.read).length)

function fmtTime(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  const now = new Date()
  const diff = (now - d) / 1000
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`
  return d.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' }) + ' ' + d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
}

function onClick(n) {
  if (n.partyId) emit('jump', n)
}
</script>
