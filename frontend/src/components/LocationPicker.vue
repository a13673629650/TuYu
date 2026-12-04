<template>
  <div class="loc-picker">
    <div class="loc-search-row">
      <input v-model="keyword" class="input-box loc-input"
             placeholder="搜索地点：如 上海博物馆 / 人民广场 / 咖啡馆"
             @keydown.enter.prevent="doSearch" />
      <button class="loc-search-btn" :disabled="searching" @click="doSearch">
        {{ searching ? '搜索中…' : '🔍 搜索' }}
      </button>
    </div>
    <div class="loc-tools">
      <button class="loc-tool" :disabled="locating" @click="locateMe">
        {{ locating ? '定位中…' : '📍 定位当前位置' }}
      </button>
      <button v-if="picked || modelValue" class="loc-tool loc-clear" @click="clearPick">✕ 清除</button>
    </div>
    <div v-if="msg" class="loc-msg" @click="msg = ''">{{ msg }} ✕</div>

    <div v-if="results.length" class="loc-results">
      <div v-for="(r, i) in results" :key="r.id || i" class="loc-result" @click="pick(r)">
        <span class="loc-r-icon">📍</span>
        <span class="loc-r-main">
          <b>{{ r.name }}</b>
          <small>{{ r.address }}</small>
        </span>
        <span class="loc-r-go">选它 ›</span>
      </div>
    </div>

    <div v-if="picked" class="loc-picked">
      <span class="loc-picked-ok">✅</span>
      <span class="loc-picked-main">
        <b>{{ picked.poi_name }}</b>
        <small>{{ picked.address || `${Number(picked.lng).toFixed(4)}, ${Number(picked.lat).toFixed(4)}` }}</small>
      </span>
    </div>
    <div class="loc-hint">用高德地图搜索或定位选点；不选则默认用我的当前位置</div>
  </div>
</template>

<script setup>
import { ref } from 'vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  center: { type: Array, default: () => [121.4737, 31.2304] },
})
const emit = defineEmits(['update:modelValue', 'pick'])

const keyword = ref('')
const results = ref([])
const searching = ref(false)
const locating = ref(false)
const picked = ref(null)
const msg = ref('')
let placeSearch = null

function flash(text) {
  msg.value = text
  setTimeout(() => { if (msg.value === text) msg.value = '' }, 4000)
}

// 高德 JS API：PlaceSearch 是异步插件，用 AMap.plugin 兜底加载（index.html 已加载主脚本）
function ensurePlaceSearch(cb) {
  const AMap = window.AMap
  if (!AMap) { flash('地图脚本未就绪，稍后再试'); return }
  if (AMap.PlaceSearch) {
    if (!placeSearch) placeSearch = new AMap.PlaceSearch({ pageSize: 8, pageIndex: 1, extensions: 'base' })
    return cb(placeSearch)
  }
  AMap.plugin('AMap.PlaceSearch', () => {
    if (!AMap.PlaceSearch) { flash('搜索插件加载失败'); return }
    if (!placeSearch) placeSearch = new AMap.PlaceSearch({ pageSize: 8, pageIndex: 1, extensions: 'base' })
    cb(placeSearch)
  })
}

function doSearch() {
  const kw = keyword.value.trim()
  if (!kw) { flash('先输入地点关键词'); return }
  results.value = []
  searching.value = true
  ensurePlaceSearch((ps) => {
    // 以当前地图中心为搜索偏向点，结果更贴近我现在的位置
    try { ps.setCity('') } catch (e) {}
    ps.search(kw, (status, result) => {
      searching.value = false
      const pois = (status === 'complete' || status === 'no_data') ? (result?.poiList?.pois || []) : []
      results.value = pois.map(p => ({
        id: p.id || '',
        name: p.name || '',
        address: p.address || p.district || '',
        lng: p.location?.lng,
        lat: p.location?.lat,
      })).filter(p => p.name && p.lng && p.lat)
      if (!results.value.length) flash('没搜到地点，换个关键词试试')
    })
  })
}

function pick(r) {
  picked.value = { poi_id: r.id, poi_name: r.name, address: r.address, lng: r.lng, lat: r.lat }
  results.value = []
  keyword.value = r.name
  emit('update:modelValue', r.id || r.name)
  emit('pick', { ...picked.value })
}

// 浏览器定位 + 高德逆地理，拿到"当前所在地点"作为拼局地点
function locateMe() {
  const AMap = window.AMap
  if (!AMap?.Geolocation) { flash('定位插件未就绪，检查地图是否加载'); return }
  locating.value = true
  const geo = new AMap.Geolocation({ enableHighAccuracy: true, timeout: 10000, showCircle: false, showMarker: false })
  geo.getCurrentPosition((status, result) => {
    if (status === 'complete' && result?.position) {
      locating.value = false
      applyLocated(result.position.lng, result.position.lat, '我的当前位置')
      return
    }
    // 浏览器定位被拒（桌面常见）→ 服务端 IP 定位兜底，拿城市中心坐标
    flash('浏览器定位未授权，正在用 IP 定位兜底…')
    const fallback = () => {
      locating.value = false
      // IP 也没定位到：用当前地图中心（=我的定位缓存）作为"当前位置"，保证按钮永远有产出
      const c = props.center || []
      if (c[0] && c[1]) {
        applyLocated(c[0], c[1], '当前地图中心（定位未授权）')
        flash('未取得精确定位，已用当前地图中心；可搜索更准确地点')
      } else {
        flash('定位失败：请允许浏览器定位权限，或用搜索选点')
      }
    }
    fetch('/api/scenes/ip-location').then(r => r.json()).then(d => {
      locating.value = false
      if (d?.ok && d.lng && d.lat) {
        applyLocated(d.lng, d.lat, `${d.city || d.province || '当前城市'}（IP 定位）`)
      } else {
        fallback()
      }
    }).catch(fallback)
  })
}

function applyLocated(lng, lat, name) {
  const AMap = window.AMap
  picked.value = { poi_id: '', poi_name: name, address: '', lng, lat }
  emit('update:modelValue', '')
  emit('pick', { ...picked.value })
  // 逆地理补全地址名（失败不影响已选坐标）
  try {
    AMap.plugin('AMap.Geocoder', () => {
      const gc = new AMap.Geocoder({ city: '全国' })
      gc.getAddress([lng, lat], (s, r) => {
        const addr = s === 'complete' && r?.regeocode?.formattedAddress
        if (addr && picked.value) {
          picked.value.address = addr
          emit('pick', { ...picked.value })
        }
      })
    })
  } catch (e) {}
}

function clearPick() {
  picked.value = null
  keyword.value = ''
  results.value = []
  emit('update:modelValue', '')
  emit('pick', { poi_id: '', poi_name: '', lng: null, lat: null })
}
</script>
