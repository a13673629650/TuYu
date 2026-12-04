import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const port = 9470;

const proc = spawn(CHROME, ['--remote-debugging-port=' + port, '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'dbg2-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--window-size=1280,760', 'http://127.0.0.1:5173/'], { stdio: 'ignore' });
let page = null;
for (let i = 0; i < 80; i++) { try { const l = await (await fetch('http://127.0.0.1:' + port + '/json')).json(); page = l.find(t => t.type === 'page'); if (page) break; } catch (e) {} await sleep(300); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map(); const logs = [];
ws.onmessage = ev => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); return; }
  if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type)) {
    logs.push('[' + m.params.type + '] ' + m.params.args.map(a => a.value ?? a.description ?? a.type).join(' ').slice(0, 400));
  }
  if (m.method === 'Runtime.exceptionThrown') {
    logs.push('[exception] ' + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 600));
  }
};
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async e => { const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true }); return r.exceptionDetails ? { __err: r.exceptionDetails.exception?.description } : r.result?.value; };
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

const shot = async (n) => { const r = await send('Page.captureScreenshot', { format:'png', captureBeyondViewport:false }); require('node:fs').writeFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames/'+n+'.png', Buffer.from(r.data,'base64')); };
await shot('dbg_panel');
console.log('before:', await ev(`(() => ({ sp: window.__app.showParties, drawer: !!document.querySelector('.party-drawer') }))()`));
await ev(`(async () => { await window.__app.api.loadParties(); window.__app.showParties = true; return 1; })()`);
await sleep(2000);
console.log('after:', await ev(`(() => ({ sp: window.__app.showParties, drawer: !!document.querySelector('.party-drawer'), parties: window.__app.parties.length }))()`));
await shot('dbg_panel_after');
const box = await ev(\);
console.log('drawer box:', JSON.stringify(box));
console.log('logs:', JSON.stringify(logs.slice(-12), null, 1));
proc.kill(); ws.close(); process.exit(0);
