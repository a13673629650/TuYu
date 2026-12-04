/**
 * 逐面板验证：每个面板单独打开 → 断言元素 → 截图，避免状态互相干扰。
 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = 'https://map.dehuiai.cn';
const PORT = 9343;
const sleep = ms => new Promise(r => setTimeout(r, ms));

const proc = spawn(CHROME, [
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-panel-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
  '--window-size=1440,900', BASE,
], { stdio: 'ignore' });
let page = null;
for (let i = 0; i < 100; i++) {
  try { const l = await (await fetch('http://127.0.0.1:' + PORT + '/json')).json(); page = l.find(t => t.type === 'page'); if (page) break; } catch (e) {}
  await sleep(300);
}
if (!page) { console.log('FAIL chrome'); proc.kill(); process.exit(1); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); } };
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
await send('Runtime.enable'); await send('Page.enable');
await sleep(9000);
const ev = async expr => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) return { __err: r.exceptionDetails.exception?.description?.split('\n')[0] };
  return r.result?.value;
};
const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/panel_' + name + '.png', Buffer.from(s.data, 'base64')); };

const out = {};

// A. 拼局大厅 → 建局表单描述
await ev(`(() => { const b=Array.from(document.querySelectorAll('.cap-btn')).find(x=>x.textContent.includes('拼局')); if(b)b.click(); })()`);
await sleep(800);
out['拼局抽屉'] = await ev(`(() => ({ open: !!document.querySelector('.party-drawer'), tabs: Array.from(document.querySelectorAll('.party-mode button')).map(b=>b.textContent.trim()) }))()`);
await ev(`(() => { const b=document.querySelector('.create-toggle'); if(b)b.click(); })()`);
await sleep(500);
out['描述输入'] = await ev(`(() => ({
  formOpen: !!document.querySelector('.create-form'),
  descInput: !!document.querySelector('.desc-input'),
  placeholder: (document.querySelector('.desc-input')||{}).placeholder||'',
  maxlength: (document.querySelector('.desc-input')||{}).maxLength||0,
}))()`);
await shot('create');

// B. 频道聊天 → 分享拼局
await ev(`(() => { const c=document.querySelector('.party-close'); if(c)c.click(); const b=Array.from(document.querySelectorAll('.cap-btn')).find(x=>x.textContent.includes('聊天')); if(b)b.click(); })()`);
await sleep(800);
out['聊天工具'] = await ev(`(() => ({
  chatOpen: !!document.querySelector('.chat-panel'),
  tools: Array.from(document.querySelectorAll('.input-tools .tool-btn')).map(b=>b.textContent.trim()),
}))()`);
await ev(`(() => { const b=document.querySelector('.input-tools .tool-btn'); if(b)b.click(); })()`);
await sleep(400);
out['分享选择器'] = await ev(`(() => ({
  pickerOpen: !!document.querySelector('.share-picker'),
  items: Array.from(document.querySelectorAll('.share-item')).map(e=>e.textContent.trim()).slice(0,5),
}))()`);
await shot('share');

// C. 热度：点一个 scenic marker
await ev(`(() => { const c=document.querySelector('.chat-close'); if(c)c.click(); })()`);
await sleep(400);
out['点击marker'] = await ev(`(() => {
  const ms = Array.from(document.querySelectorAll('.amap-marker'));
  const m = ms.find(e => /上海博物馆|南京东路|外滩|新世界/.test(e.textContent||''));
  if (m) { m.click(); return { clicked: true, text: m.textContent.trim().slice(0,40) }; }
  return { clicked: false, markers: ms.length };
})()`);
await sleep(700);
out['热度弹层'] = await ev(`(() => {
  const pop = document.querySelector('.scene-popover');
  if (!pop) return { open: false };
  return { open: true, rows: Array.from(pop.querySelectorAll('.sp-row')).map(r=>r.textContent.replace(/\\s+/g,' ').trim()) };
})()`);
await shot('heat');

console.log(JSON.stringify(out, null, 2));
ws.close(); proc.kill(); process.exit(0);
