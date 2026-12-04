<template>
  <!--
    图遇品牌符号：一座金色拱桥，两端各一个节点。
    直接对应产品最独特的视觉——拼局成团时的金色拱桥连线——
    而不是通用的「地图定位针」，避免和所有地图类产品撞脸。

    几何只用三种元素（底、拱、双点），保证 16px 标签栏下也认得出。
  -->
  <svg class="brand-mark" viewBox="0 0 40 40" role="img" aria-label="图遇 TUYU">
    <defs>
      <linearGradient id="tuyu-bg" x1="4" y1="2" x2="34" y2="40" gradientUnits="userSpaceOnUse">
        <stop offset="0" stop-color="#1B2B47" />
        <stop offset="0.55" stop-color="#111C30" />
        <stop offset="1" stop-color="#080E1A" />
      </linearGradient>
      <linearGradient id="tuyu-edge" x1="0" y1="0" x2="40" y2="40" gradientUnits="userSpaceOnUse">
        <stop offset="0" stop-color="#22D3EE" />
        <stop offset="1" stop-color="#A78BFA" />
      </linearGradient>
      <linearGradient id="tuyu-arch" x1="8" y1="28" x2="32" y2="14" gradientUnits="userSpaceOnUse">
        <stop offset="0" stop-color="#FFE9A8" />
        <stop offset="0.45" stop-color="#FBBF24" />
        <stop offset="1" stop-color="#FFD97A" />
      </linearGradient>
      <filter id="tuyu-glow" x="-70%" y="-70%" width="240%" height="240%">
        <feGaussianBlur stdDeviation="1.6" />
      </filter>
    </defs>

    <!-- 底：深色玻璃块 + 青紫渐变描边 -->
    <rect x="0.8" y="0.8" width="38.4" height="38.4" rx="11.4"
          fill="url(#tuyu-bg)" stroke="url(#tuyu-edge)" stroke-opacity="0.7" stroke-width="1.3" />
    <!-- 左上角一层极淡的高光，避免整块死黑 -->
    <path d="M3 9.5C3 5.4 5.4 3 9.5 3h21C34.6 3 37 5.4 37 9.5v3.2C37 8.6 34.6 6.2 30.5 6.2h-21C5.4 6.2 3 8.6 3 12.7z"
          fill="#FFFFFF" fill-opacity="0.05" />

    <!-- 拱桥：先一层柔光再叠实线，小尺寸下才有「发光」而不是「糊掉」 -->
    <path d="M8.6 28.4Q20 12.6 31.4 28.4" fill="none" stroke="#FBBF24"
          stroke-opacity="0.45" stroke-width="5" stroke-linecap="round" filter="url(#tuyu-glow)" />
    <path d="M8.6 28.4Q20 12.6 31.4 28.4" fill="none" stroke="url(#tuyu-arch)"
          stroke-width="2.6" stroke-linecap="round" />

    <!-- 两端节点：左青（我）右紫（对方），就是「相遇」 -->
    <circle cx="8.6" cy="28.4" r="2.6" fill="#5EEAD4" />
    <circle cx="31.4" cy="28.4" r="2.6" fill="#A78BFA" />
  </svg>
</template>

<style scoped>
.brand-mark {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
