import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames';
mkdirSync(OUT, { recursive: true });
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const port = 9431;

const proc = spawn(CHROME, [
  '--remote-debugging-port=' + port,
  '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'mp-headful-')),
  '--no-first-run', '--no-default-browser-check', '--disable-session-crashed-bubble',
  '--window-position=80,60', '--window-size=1300,800',
  'http://127.0.0.1:5173/',
], { stdio: 'ignore' });

let page = null;
for (let i = 0; i < 100; i++) {
  try {
    const list = await (await fetch('http://127.0.0.1:' + port + '/json')).json();
    page = list.find(t => t.type === 'page');
    if (page) break;
  } catch (e) {}
  await sleep(400);
}
if (!page) { console.log('NO PAGE'); process.exit(1); }

const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map();
ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); } };
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expression => {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) return { __err: r.exceptionDetails.exception?.description || r.exceptionDetails.text };
  return r.result?.value;
};
const shot = async name => {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  writeFileSync(join(OUT, name + '.png'), Buffer.from(r.data, 'base64'));
};
await send('Runtime.enable');
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });

await sleep(3000);
const u = state.users.A;
await ev(`(() => { localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({
  nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat,
  channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident,
})})); localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)}); localStorage.removeItem('map-pulse-notifications'); return 1; })()`);
await send('Page.reload');
await sleep(9000);
const boot = await ev(`(() => {
  const walk = el => { if(!el) return null; const c = el.__vueParentComponent;
    if(c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
    for(const ch of el.children){const r=walk(ch); if(r)return r;} return null; };
  window.__app = walk(document.querySelector('#app')); return !!window.__app;
})()`);
console.log('boot', boot);

// B 也要在房间里，否则只有 1 条线
await ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); window.__app.showChat=false; return 1; })()`);
await sleep(3000);
console.log('occ', JSON.stringify(await ev(`(() => window.__app.rt.roomOccupants.value.map(o=>o.nickname+':'+o.role))()`)));

await ev(`(() => { const s=window.__app; s.layers.food=false; s.layers.mall=false; s.layers.parking=false; s.layers.scenic=false; s.myMap.setZoomAndCenter(15,[113.6262,34.7462]); return 1; })()`);
await sleep(3000);
await shot('headful_onscreen');
console.log('overlays', await ev(`(() => window.__app.myMap.getAllOverlays('polyline').length)()`));
console.log('DONE');
proc.kill();
ws.close();
process.exit(0);
