/** 探测：地图瓦片多久就绪 / 切样式能否立刻恢复 —— 用截图字节数当「是否有瓦片」的代理指标 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames';
const state = JSON.parse(readFileSync(join(HERE, 'demo_state.json'), 'utf8'));
const u = state.users.A;
const sleep = ms => new Promise(r => setTimeout(r, ms));

const APP_FN = `(() => {
  const walk = el => {
    if (!el) return null;
    const c = el.__vueParentComponent;
    if (c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
    for (const ch of el.children) { const r = walk(ch); if (r) return r; }
    return null;
  };
  window.__app = walk(document.querySelector('#app'));
  return !!window.__app;
})()`;

const port = 9430;
const proc = spawn(CHROME, [
  '--remote-debugging-port=' + port,
  '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-warm-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
  '--window-size=1280,760', 'http://127.0.0.1:5173/',
], { stdio: 'ignore' });

let page = null;
for (let i = 0; i < 100; i++) {
  try {
    const list = await (await fetch('http://127.0.0.1:' + port + '/json')).json();
    page = list.find(t => t.type === 'page');
    if (page) break;
  } catch (e) {}
  await sleep(300);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); } };
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expression => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) return { __err: r.exceptionDetails.exception?.description || r.exceptionDetails.text };
  return r.result?.value;
};
const t0 = Date.now();
const shot = async name => {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  const p = join(OUT, name + '.png');
  writeFileSync(p, Buffer.from(r.data, 'base64'));
  const kb = Math.round(statSync(p).size / 1024);
  console.log(`t=${((Date.now() - t0) / 1000).toFixed(1)}s ${name} ${kb}KB ${kb > 180 ? '◀ 有瓦片' : ''}`);
  return kb;
};

await send('Runtime.enable');
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });

await send('Page.navigate', { url: 'http://127.0.0.1:5173/' });
await sleep(3000);
await ev(`(() => {
  localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({
    nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat,
    channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident,
  })}));
  localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)});
  localStorage.setItem('map-pulse-mapstyle', 'darkblue');
  localStorage.removeItem('map-pulse-notifications');
  return 1;
})()`);
await send('Page.reload');
await sleep(7000);
await ev(APP_FN);
console.log('app:', await ev(`!!window.__app`));

// 设视角，开始计时观察瓦片
await ev(`(() => { const s=window.__app; s.layers.food=false; s.layers.mall=false; s.layers.parking=false; s.layers.scenic=false;
  s.myMap.setZoomAndCenter(14, [113.6262, 34.7462]); return 1; })()`);
let last = 0;
for (const t of [1, 3, 6, 9, 13]) {
  await sleep((t - last) * 1000);
  last = t;
  await shot('w_' + t);
}

// 切样式：normal → darkblue，看是否能立刻拉齐瓦片
await ev(`(() => { window.__app.myMap.setMapStyle('amap://styles/normal'); return 1; })()`);
await sleep(3000);
await shot('w_style_normal');
await ev(`(() => { window.__app.myMap.setMapStyle('amap://styles/darkblue'); return 1; })()`);
await sleep(3000);
await shot('w_style_dark');

// 再等 10s 看深色瓦片是否补上
await sleep(10000);
await shot('w_style_dark_late');

console.log('DONE');
proc.kill(); ws.close();
