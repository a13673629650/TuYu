import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames';
mkdirSync(OUT, { recursive: true });
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function boot(port, extraFlags = []) {
  const proc = spawn(CHROME, [
    '--remote-debugging-port=' + port,
    '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'mp-cli-' + port + '-')),
    '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
    '--window-size=1280,760', ...extraFlags, 'http://127.0.0.1:5173/',
  ], { stdio: 'ignore' });
  let page = null;
  for (let i = 0; i < 80; i++) {
    try {
      const list = await (await fetch('http://127.0.0.1:' + port + '/json')).json();
      page = list.find(t => t.type === 'page');
      if (page) break;
    } catch (e) {}
    await sleep(300);
  }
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
  return { proc, ws, send, ev, shot };
}

const APP_FN = `(() => {
  const walk = el => {
    if(!el) return null;
    const c = el.__vueParentComponent;
    if(c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
    for(const ch of el.children){const r=walk(ch); if(r)return r;}
    return null;
  };
  window.__app = walk(document.querySelector('#app'));
  return !!window.__app;
})()`;

async function seed(c, u) {
  await c.send('Page.navigate', { url: 'http://127.0.0.1:5173/' });
  await sleep(3500);
  await c.ev(`(() => {
    localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({
      nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat,
      channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident,
    })}));
    localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)});
    localStorage.removeItem('map-pulse-notifications');
    return 1;
  })()`);
  await c.send('Page.reload');
  await sleep(7000);
  return c.ev(APP_FN);
}

// GPU 开启版（默认 headless 会走 swiftshader）
const A = await boot(9420);
const B = await boot(9421);
await seed(A, state.users.A); await seed(B, state.users.B);
await A.ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); window.__app.showChat = false; return 1; })()`);
await sleep(1200);
await B.ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); return 1; })()`);
await sleep(3000);
await A.shot('p13_1_before');

const webgl = await A.ev(`(() => {
  const c = document.createElement('canvas');
  const gl = c.getContext('webgl') || c.getContext('experimental-webgl');
  if (!gl) return 'no-webgl';
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  return dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : 'webgl-ok';
})()`);
console.log('webgl:', webgl);

await A.ev(`(() => { const s=window.__app; s.myMap.setZoomAndCenter(15, [113.6262, 34.7462]); return 1; })()`);
await sleep(2500);
await A.shot('p13_room_z14');
await A.ev(`(() => { const s=window.__app; s.layers.food=false; s.layers.mall=false; s.layers.parking=false; s.layers.scenic=false; s.layers.heat=false; return 1; })()`);
await sleep(1500);
await A.shot('p13_clean');
console.log('DONE');
A.proc.kill(); B.proc.kill();
A.ws.close(); B.ws.close();
process.exit(0);
