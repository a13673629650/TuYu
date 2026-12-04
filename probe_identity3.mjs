import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function boot(port) {
  const proc = spawn(CHROME, ['--remote-debugging-port=' + port, '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'dbg-' + port + '-')),
    '--headless=new', '--disable-gpu', '--no-sandbox', '--window-size=1280,760', 'http://127.0.0.1:5173/'], { stdio: 'ignore' });
  let page = null;
  for (let i = 0; i < 80; i++) { try { const l = await (await fetch('http://127.0.0.1:' + port + '/json')).json(); page = l.find(t => t.type === 'page'); if (page) break; } catch (e) {} await sleep(300); }
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  ws.onmessage = ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); } };
  await new Promise(r => ws.onopen = r);
  const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async e => { const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true }); return r.exceptionDetails ? { __err: r.exceptionDetails.exception?.description } : r.result?.value; };
  await send('Runtime.enable'); await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
  return { proc, ev, send, ws };
}
const APP = `(() => { const walk = el => { if(!el) return null; const c = el.__vueParentComponent;
  if(c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
  for(const ch of el.children){const r=walk(ch); if(r)return r;} return null; };
  window.__app = walk(document.querySelector('#app')); return !!window.__app; })()`;
async function seed(c, u) {
  await c.send('Page.navigate', { url: 'http://127.0.0.1:5173/' }); await sleep(3000);
  await c.ev(`(() => { localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({ nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat, channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident })})); localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)}); localStorage.setItem('map-pulse-mapstyle','darkblue'); return 1; })()`);
  await c.send('Page.reload');
  for (let i = 0; i < 60; i++) { if (await c.ev(APP)) { const ok = await c.ev(`(() => !!(window.__app && window.__app.rt && window.__app.rt.connected.value))`); if (ok) break; } await sleep(500); }
  return c.ev(APP);
}

const A = await boot(9460), B = await boot(9461);
await seed(A, state.users.A); await seed(B, state.users.B);
console.log('A channel:', await A.ev(`(() => window.__app.channel)()`), '| B channel:', await B.ev(`(() => window.__app.channel)()`));
console.log('A members:', await A.ev(`(() => window.__app.members.map(m=>m.nickname+':'+m.channel))()`));
await sleep(2500);
console.log('A members before:', JSON.stringify(await A.ev(`(() => window.__app.members.map(m=>({n:m.nickname,id:m.identity,school:m.school})))`)));
console.log('B -> passersby:', JSON.stringify(await B.ev(`(async () => {
  const o = await window.__app.api.updateProfile(window.__app.me.id, { identity: 'passersby' });
  return { id: o.user && o.user.identity, changed: o.profile_changed };
})()`)));
await sleep(2500);
console.log('A members after passersby:', JSON.stringify(await A.ev(`(() => window.__app.rt.members.value.map(m=>m.nickname+':'+m.identity))`)));
console.log('B -> student:', JSON.stringify(await B.ev(`(async () => {
  const o = await window.__app.api.updateProfile(window.__app.me.id, { identity: 'student', school: '郑州大学' });
  return { id: o.user && o.user.identity, changed: o.profile_changed };
})()`)));
await sleep(2500);
console.log('A members after student:', JSON.stringify(await A.ev(`(() => window.__app.rt.members.value.map(m=>m.nickname+':'+m.identity))`)));
console.log('A badge html:', await A.ev(`(() => { const b=document.querySelector('.id-badge'); return b ? b.className+'|'+b.textContent.trim() : 'none'; })()`));
A.proc.kill(); B.proc.kill(); A.ws.close(); B.ws.close(); process.exit(0);
