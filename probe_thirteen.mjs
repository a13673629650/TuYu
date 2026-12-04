import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames';
mkdirSync(OUT, { recursive: true });
const state = JSON.parse(readFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/map-pulse-pro/demo_state.json', 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function boot(port) {
  const proc = spawn(CHROME, [
    '--remote-debugging-port=' + port,
    '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'mp-cli-' + port + '-')),
    '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
    '--window-size=1280,760', 'http://127.0.0.1:5173/',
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
  const shotRaw = async (name, params) => {
    const r = await send('Page.captureScreenshot', { format: 'png', ...params });
    writeFileSync(join(OUT, name + '.png'), Buffer.from(r.data, 'base64'));
  };
  await send('Runtime.enable');
  await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
  return { proc, ws, send, ev, shotRaw };
}

const APP_FN = `(() => {
  const walk = el => { if(!el) return null; const c = el.__vueParentComponent;
    if(c?.setupState && 'toggleParties' in c.setupState) return c.setupState;
    for(const ch of el.children){const r=walk(ch); if(r)return r;} return null; };
  window.__app = walk(document.querySelector('#app')); return !!window.__app;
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

const A = await boot(9420);
const B = await boot(9421);
await seed(A, state.users.A); await seed(B, state.users.B);
await A.ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); window.__app.showChat = false; return 1; })()`);
await sleep(1500);
await B.ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); return 1; })()`);
await sleep(3000);
await A.ev(`(() => { const s=window.__app; s.layers.food=false; s.layers.mall=false; s.layers.parking=false; s.layers.scenic=false; s.myMap.setZoomAndCenter(15,[113.6262,34.7462]); return 1; })()`);
await sleep(2500);

// 扫地图容器的所有 canvas，统计金色像素
console.log('canvas scan:', JSON.stringify(await A.ev(`(() => {
  const out = [];
  document.querySelectorAll('#amap canvas, .amap-maps canvas').forEach((cv, i) => {
    let gold = 0, total = 0;
    try {
      const ctx = cv.getContext('2d');
      if (ctx) {
        const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
        total = d.length / 4;
        for (let p = 0; p < d.length; p += 4) {
          const r = d[p], g = d[p+1], b = d[p+2], a = d[p+3];
          if (a > 40 && r > 200 && g > 160 && g < 235 && b < 170) gold++;
        }
      }
    } catch (e) { out.push({ i, err: e.message, w: cv.width, h: cv.height }); return; }
    out.push({ i, w: cv.width, h: cv.height, total, gold });
  });
  return out;
})()`), null, 1));

await A.shotRaw('p14_default', {});
await A.shotRaw('p14_nosurface', { fromSurface: false });
await A.shotRaw('p14_beyond', { captureBeyondViewport: true });

// 强力重绘：连续两次缩放
await A.ev(`(() => { const m=window.__app.myMap; m.setZoom(15.5); return 1; })()`);
await sleep(1200);
await A.ev(`(() => { const m=window.__app.myMap; m.setZoom(15); return 1; })()`);
await sleep(2000);
await A.shotRaw('p14_zoomnudge', {});
console.log('DONE');
A.proc.kill(); B.proc.kill();
A.ws.close(); B.ws.close();
process.exit(0);
