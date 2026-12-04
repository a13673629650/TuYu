/**
 * 图遇 TUYU · 演示视频采集（双客户端真实进房版）
 * ------------------------------------------------------------
 * 两个独立 Chrome 实例 = 两个真实用户（陈屿 / 小满），各自持独立 token。
 * 画面全部来自真实后端：频道发言走 WS 广播、加局走 REST、进房由后端
 * party_room_join 广播 room_occupants，深色底图上由 AMap.Polyline 真实绘出
 * 「成员 → 拼局地点」的金色拱桥。
 *
 * 采集按「阶段」组织：面板渲染失败或阶段切换时重载页面，恢复干净的 vDOM
 * （长时间连续开关面板会让 Vue 补丁错乱、抽屉不渲染）。
 *
 * 输出：../video_frames/scene_XX.png（主视角 A）+ b_scene_XX.png（B 视角画中画）
 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, mkdirSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/video_frames';
mkdirSync(OUT, { recursive: true });
const state = JSON.parse(readFileSync(join(HERE, 'demo_state.json'), 'utf8'));
const PID = state.party_id;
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

async function boot(port) {
  const proc = spawn(CHROME, [
    '--remote-debugging-port=' + port,
    '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-' + port + '-')),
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
  if (!page) throw new Error('chrome 启动失败 port=' + port);
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0; const pending = new Map(); const errs = [];
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); return; }
    if (m.method === 'Runtime.exceptionThrown')
      errs.push(String(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).split('\n')[0].slice(0, 140));
  };
  await new Promise(r => ws.onopen = r);
  const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  const rawEval = async expression => {
    const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) return { __err: r.exceptionDetails.exception?.description || r.exceptionDetails.text };
    return r.result?.value;
  };
  // 页面 reload 后 window.__app 会丢；任何用到 __app 的表达式先重新抓一次句柄
  const ev = async expression => {
    if (expression.includes('__app')) { await rawEval(APP_FN); }
    return rawEval(expression);
  };
  const shot = async name => {
    const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    writeFileSync(join(OUT, name + '.png'), Buffer.from(r.data, 'base64'));
    console.log('    ▸', name + '.png');
  };
  await send('Runtime.enable');
  await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
  return { proc, ws, ev, shot, send, errs };
}

async function login(c, u, reloadOnly = false) {
  if (!reloadOnly) {
    await c.send('Page.navigate', { url: 'http://127.0.0.1:5173/' });
    await sleep(3000);
    await c.ev(`(() => {
      localStorage.setItem('map-pulse-profile', JSON.stringify(${JSON.stringify({
        nickname: u.nickname, avatar: u.avatar, lng: u.lng, lat: u.lat,
        channel: '德化步行街·夜聊', age: u.age, gender: u.gender, zodiac: u.zodiac, resident: u.resident,
      })}));
      localStorage.setItem('map-pulse-token', ${JSON.stringify(u.token)});
      localStorage.setItem('map-pulse-mapstyle', 'darkblue');
      localStorage.removeItem('map-pulse-notifications');
      return 1;
    })()`);
  }
  await c.send('Page.reload');
  // ⚠️ 不能固定等固定时长：高德 SDK + WS 首连耗时波动很大，脚本拿不到 __app 就会
  // 拍出「附近·夜聊 / 瓦片空白」的降级画面。改为轮询到真正就绪（组件已挂载 + 地理编码完成）。
  const ready = `(() => {
    const ok = ${APP_FN};
    if (!ok) return 'no-app';
    const s = window.__app;
    const me = s.me && (s.me.value !== undefined ? s.me.value : s.me);
    if (!me || !me.lng) return 'no-geo';
    if (!s.rt || !s.rt.connected.value) return 'no-ws';
    return 'ok';
  })()`;
  for (let i = 0; i < 60; i++) {
    const st = await c.ev(ready);
    if (st === 'ok') {
      await sleep(1200);   // 再给瓦片/标记一点绘制时间
      return true;
    }
    await sleep(500);
  }
  console.log('    等待就绪超时:', await c.ev(ready));
  return false;
}

const A = await boot(9470);
console.log('login', await login(A, state.users.A));
await sleep(2000);
console.log('me:', JSON.stringify(await A.ev(`(() => { const s=window.__app; const m=s.me.value!==undefined?s.me.value:s.me; return { id:m.id, n:m.nickname, ident:m.identity, school:m.school }; })()`)));
console.log('members:', JSON.stringify(await A.ev(`(() => window.__app.rt.members.value.map(m=>({id:m.id,n:m.nickname,ident:m.identity,school:m.school})))`)));
console.log('markers:', JSON.stringify(await A.ev(`(() => Array.from(document.querySelectorAll('.role-marker')).map(e=>(e.querySelector('.tag')||{}).textContent+' // '+(e.querySelector('.id-badge')||{}).textContent))`)));
A.proc.kill(); A.ws.close(); process.exit(0);
