import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function boot(port, tag) {
  const proc = spawn(CHROME, ['--remote-debugging-port=' + port, '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'rep-' + tag + '-')),
    '--headless=new', '--disable-gpu', '--no-sandbox', '--window-size=1280,760', 'http://127.0.0.1:5173/'], { stdio: 'ignore' });
  let page = null;
  for (let i = 0; i < 80; i++) { try { const l = await (await fetch('http://127.0.0.1:' + port + '/json')).json(); page = l.find(t => t.type === 'page'); if (page) break; } catch (e) {} await sleep(300); }
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map(); const errs = [];
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); return; }
    if (m.method === 'Runtime.exceptionThrown') errs.push(String(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text));
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errs.push('[console] ' + m.params.args.map(a => a.value ?? a.description).join(' '));
  };
  await new Promise(r => ws.onopen = r);
  const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async e => { const r = await send('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true }); return r.exceptionDetails ? { __err: r.exceptionDetails.exception?.description } : r.result?.value; };
  await send('Runtime.enable'); await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
  return { proc, ev, send, ws, errs };
}
const APP = `(() => { const walk = el => { if(!el) return null; const c = el.__vueParentComponent;
  if(c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
  for(const ch of el.children){const r=walk(ch); if(r)return r;} return null; };
  window.__app = walk(document.querySelector('#app')); return !!window.__app; })()`;
async function seed(c, u) {
  await c.send('Page.navigate', { url: 'http://127.0.0.1:5173/' }); await sleep(3000);
  await c.ev(`(() => { localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({ nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat, channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident })})); localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)}); localStorage.setItem('map-pulse-mapstyle','darkblue'); return 1; })()`);
  await c.send('Page.reload'); await sleep(7500); return c.ev(APP);
}

const A = await boot(9480, 'A'), B = await boot(9481, 'B');
await seed(A, state.users.A); await seed(B, state.users.B);
console.log('both up. A errs:', A.errs.length, 'B errs:', B.errs.length);

// 只做一件事：打开拼局大厅
await A.ev(`(async () => { const s = window.__app; s.showChat = false; s.showParties = true; await s.api.loadParties(); return 1; })()`);
await sleep(2000);
console.log('drawer:', await A.ev(`(() => !!document.querySelector('.party-drawer'))()`));
console.log('A errs after:', A.errs.length);
if (A.errs.length) console.log('FIRST ERR FULL:\n' + A.errs[0].slice(0, 2000));
A.proc.kill(); B.proc.kill(); A.ws.close(); B.ws.close(); process.exit(0);
