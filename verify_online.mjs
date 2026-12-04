/**
 * 线上站点端到端验证：https://map.dehuiai.cn
 *
 * 验证的是「浏览器里真的跑起来了」，不是接口能通：
 *   1. 高德 JS API 加载成功（白名单不含该域名时，这里会拿到 INVALID_USER_DOMAIN）
 *   2. 左上角品牌 icon 渲染出来（SVG 而非 emoji）
 *   3. 地图图层与场景点/成员出现
 *   4. 控制台有无致命错误
 *
 * 输出：online_check.png（截图，仅供人工核对，不是交付物）
 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const URL = 'https://map.dehuiai.cn/';
const PORT = 9333;
const sleep = ms => new Promise(r => setTimeout(r, ms));

const proc = spawn(CHROME, [
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-online-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
  '--window-size=1280,760', URL,
], { stdio: 'ignore' });

let page = null;
for (let i = 0; i < 100; i++) {
  try {
    const list = await (await fetch('http://127.0.0.1:' + PORT + '/json')).json();
    page = list.find(t => t.type === 'page');
    if (page) break;
  } catch (e) {}
  await sleep(300);
}
if (!page) { console.log('FAIL chrome 启动失败'); proc.kill(); process.exit(1); }

const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map(); const logs = [];
ws.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); return; }
  if (m.method === 'Runtime.consoleAPICalled') {
    const t = (m.params.args || []).map(a => a.value ?? a.description ?? '').join(' ');
    if (t) logs.push('[' + m.params.type + '] ' + t.slice(0, 200));
  }
  if (m.method === 'Runtime.exceptionThrown') {
    logs.push('[exception] ' + String(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).split('\n')[0].slice(0, 200));
  }
};
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
await send('Runtime.enable');
await send('Page.enable');
await send('Page.navigate', { url: URL });
await sleep(9000);

const ev = async expr => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) return { __err: r.exceptionDetails.exception?.description?.split('\n')[0] };
  return r.result?.value;
};

const report = await ev(`(() => {
  const svg = document.querySelector('.brand-logo svg');
  const canvas = document.querySelectorAll('canvas');
  const q = s => document.querySelectorAll(s).length;
  return {
    title: document.title,
    amapLoaded: !!window.AMap,
    amapVersion: window.AMap && window.AMap.VERSION,
    brandSvg: !!svg,
    brandSvgPaths: svg ? svg.querySelectorAll('path,circle,rect').length : 0,
    brandText: (document.querySelector('.brand-logo') || {}).textContent || '',
    mapCanvas: canvas.length,
    markers: q('.amap-marker'),
    labels: q('.amap-marker-label'),
    poiIcons: q('.poi-icon, .scene-poi'),
    chips: Array.from(document.querySelectorAll('.stat-chip')).map(e => e.textContent.trim()),
    connPill: (document.querySelector('.conn-pill') || {}).textContent || '',
    favicon: (document.querySelector('link[rel=icon]') || {}).href || '',
    bodyLen: document.body.innerHTML.length,
  };
})()`);

console.log('=== 页面状态 ===');
console.log(JSON.stringify(report, null, 2));
console.log('=== 控制台（最后 15 条）===');
console.log(logs.slice(-15).join('\n') || '(无)');

// 再等一会儿让瓦片和图标稳定
await sleep(3000);
const shot = await send('Page.captureScreenshot', { format: 'png' });
writeFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/online_check.png', Buffer.from(shot.data, 'base64'));
console.log('截图: online_check.png');

ws.close();
proc.kill();
process.exit(0);
