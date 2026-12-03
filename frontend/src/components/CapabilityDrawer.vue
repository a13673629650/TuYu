<template>
  <div class="cap-drawer">
    <div class="cap-drawer-head">
      <span style="font-size:20px">⚡</span>
      <h3>高德能力清单</h3>
      <button class="close" @click="$emit('close')">×</button>
    </div>
    <div class="cap-body">
      <div class="cap-grid">
        <div v-for="c in capabilities" :key="c.id" class="cap-card">
          <div class="cap-id">{{ c.id }}</div>
          <div class="cap-name">{{ c.name }}</div>
          <div class="cap-layer" :class="c.layer === '前端' ? 'fe' : 'be'">{{ c.layer }}</div>
          <div class="cap-desc">{{ c.desc }}</div>
        </div>
      </div>

      <div class="log-title">📡 实时调用记录（举证）</div>
      <div v-if="!log.length" class="log-item"><span class="log-detail">暂无调用记录</span></div>
      <div v-for="(l, i) in log" :key="i" class="log-item">
        <span class="log-time">{{ fmtTime(l.ts) }}</span>
        <span class="log-cap">{{ l.capability }}</span>
        <span class="log-detail">{{ l.detail }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  capabilities: { type: Array, default: () => [] },
  log: { type: Array, default: () => [] },
})
defineEmits(['close'])

function fmtTime(ts) {
  if (!ts) return '--:--:--'
  const d = new Date(ts)
  return d.toLocaleTimeString('zh-CN', { hour12: false })
}
</script>
