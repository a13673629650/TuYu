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

const A = await boot(9420);
const B = await boot(9421);
await seed(A, state.users.A); await seed(B, state.users.B);
await A.ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); window.__app.showChat = false; return 1; })()`);
await sleep(1200);
await B.ev(`(async () => { await window.__app.selectRoom(${JSON.stringify(state.party_id)}); return 1; })()`);
await sleep(3000);

// 关掉会遮挡的图层，居中
await A.ev(`(() => { const s=window.__app; s.layers.food=false; s.layers.mall=false; s.layers.parking=false; s.layers.scenic=false;
  s.myMap.setZoomAndCenter(14, [113.6262, 34.7462]); return 1; })()`);
await sleep(2000);

const variant = await A.ev(`(() => {
  const s = window.__app, m = s.myMap;
  const a=[113.6182,34.7518], b=[113.6262,34.7462];
  const bez = t => {
    const mx=(a[0]+b[0])/2, my=(a[1]+b[1])/2, dx=b[0]-a[0], dy=b[1]-a[1], len=Math.hypot(dx,dy)||1, lift=0.18;
    const cx=mx+(-dy/len)*len*lift, cy=my+(dx/len)*len*lift, pts=[];
    for(let i=0;i<=24;i++){const u=1-i/24,t=i/24; pts.push([u*u*a[0]+2*u*t*cx+t*t*b[0], u*u*a[1]+2*u*t*cy+t*t*b[1]]);}
    return pts;
  };
  const p = bez();
  m.add(new window.AMap.Polyline({ path: p, strokeColor:'#FF00FF', strokeWeight:9, strokeOpacity:1, zIndex:960 }));
  m.add(new window.AMap.Polyline({ path: p, strokeColor:'#FFD97A', strokeWeight:9, strokeOpacity:1, zIndex:961 }));
  m.add(new window.AMap.Polyline({ path: [a,b], strokeColor:'#00FF00', strokeWeight:6, strokeOpacity:1, zIndex:962, strokeStyle:'dashed' }));
  // 强制刷新原有金线
  const ovs = m.getAllOverlays('polyline');
  ovs.slice(0,4).forEach(o => o.setOptions({ strokeWeight: 6 }));
  return { total: m.getAllOverlays('polyline').length };
})()`);
console.log('variant', JSON.stringify(variant));
await sleep(2000);
await A.shot('probe_variants');
console.log('DONE');
A.proc.kill(); B.proc.kill();
A.ws.close(); B.ws.close();
process.exit(0);
