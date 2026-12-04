import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames';
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const port = 9475;

const proc = spawn(CHROME, ['--remote-debugging-port=' + port, '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'dbg3-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--window-size=1280,760', 'http://127.0.0.1:5173/'], { stdio: 'ignore' });
let page = null;
for (let i = 0; i < 80; i++) { try { const l = await (await fetch('http://127.0.0.1:' + port + '/json')).json(); page = l.find(t => t.type === 'page'); if (page) break; } catch (e) {} await sleep(300); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map(); const logs = [];
ws.onmessage = ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); return; }
  if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type))
    logs.push('[' + m.params.type + '] ' + m.params.args.map(a => a.value ?? a.description ?? a.type).join(' ').slice(0, 300));
  if (m.method === 'Runtime.exceptionThrown')
    logs.push('[exception] ' + String(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 400));
};
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async e => { const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true }); return r.exceptionDetails ? { __err: r.exceptionDetails.exception?.description } : r.result?.value; };
const shot = async n => { const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false }); writeFileSync(join(OUT, n + '.png'), Buffer.from(r.data, 'base64')); };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });

await sleep(3000);
const u = state.users.A;
await ev(`(() => { localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({ nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat, channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident })})); localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)}); localStorage.setItem('map-pulse-mapstyle','darkblue'); return 1; })()`);
await send('Page.reload');
await sleep(8000);
await ev(`(() => { const walk = el => { if(!el) return null; const c = el.__vueParentComponent;
  if(c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
  for(const ch of el.children){const r=walk(ch); if(r)return r;} return null; };
  window.__app = walk(document.querySelector('#app')); return !!window.__app; })()`);

// 复刻 capture 的 scene_01 → scene_05 序列
await ev(`(() => { const s=window.__app; s.showChat=false; s.showParties=false; s.layers.food=false; s.layers.mall=false; s.layers.parking=false; s.layers.scenic=false; s.myMap.setZoomAndCenter(14,[113.6262,34.7462]); return 1; })()`);
await sleep(2500);
await ev(`(() => { window.__app.showChat = true; return 1; })()`);
await sleep(600);
await ev(`(() => { window.__app.switchChannel('二七广场·逛吃'); return 1; })()`);
await sleep(2600);
await ev(`(() => { window.__app.switchChannel('德化步行街·夜聊'); return 1; })()`);
await sleep(2600);
await ev(`(async () => { const s = window.__app; s.showChat = false; s.showParties = true; await s.api.loadParties(); return 1; })()`);
await sleep(2200);
console.log('state:', JSON.stringify(await ev(`(() => {
  const d = document.querySelector('.party-drawer');
  const r = d ? d.getBoundingClientRect() : null;
  return { sp: window.__app.showParties, drawer: !!d, rect: r ? [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)] : null,
           parties: window.__app.parties.length };
})()`)));
console.log('logs:', JSON.stringify(logs.slice(-10), null, 1));
await shot('dbg_panel_seq');
proc.kill(); ws.close(); process.exit(0);
