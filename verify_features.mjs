/**
 * 线上新功能端到端验证（真实浏览器）。
 * 用法：node verify_features.mjs
 * 输出：features_check.png（截图供人工核对）
 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = 'https://map.dehuiai.cn';
const PORT = 9342;
const sleep = ms => new Promise(r => setTimeout(r, ms));

const parties = await (await fetch(BASE + '/api/parties')).json();
const pid = parties[0]?.id || '';
console.log('测试拼局:', pid, parties[0]?.title);

const proc = spawn(CHROME, [
  '--remote-debugging-port=' + PORT,
  '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-feat-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
  '--window-size=1440,900', BASE + (pid ? '/?party=' + pid : '/'),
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
    if (t) logs.push('[' + m.params.type + '] ' + t.slice(0, 180));
  }
  if (m.method === 'Runtime.exceptionThrown') {
    logs.push('[exception] ' + String(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).split('\n')[0].slice(0, 180));
  }
};
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
await send('Runtime.enable');
await send('Page.enable');
await sleep(9000);

const ev = async expr => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) return { __err: r.exceptionDetails.exception?.description?.split('\n')[0] };
  return r.result?.value;
};
const clickText = async (sel, text) => ev(`(() => {
  const e = Array.from(document.querySelectorAll(${JSON.stringify(sel)})).find(x => (x.textContent||'').includes(${JSON.stringify(text)}));
  if (e) { e.click(); return true; } return false;
})()`);

const out = {};
// 1. 分享链接落地
out['1_分享链接落地'] = await ev(`(() => ({
  search: location.search,
  drawerOpen: !!document.querySelector('.party-drawer'),
  roomTitle: (document.querySelector('.room-head')||{}).textContent||'',
  shareBtnInRoom: Array.from(document.querySelectorAll('.room-share-btn')).map(b=>b.textContent.trim()),
}))()`);

// 2. 测试服假验证码：打开“我的资料”→去验证
// 顶部头像/品牌区点开资料：找带“游客”或“未验证”的元素
await ev("(() => { const b=Array.from(document.querySelectorAll('.cap-btn')).find(x=>(x.textContent||'').includes('我的资料')); if(b){b.click();return true} return false })()");
await sleep(500);
const wentVerify = await ev("(() => { const b=Array.from(document.querySelectorAll('.phone-verify-btn')).find(x=>(x.textContent||'').includes('去验证')); if(b){b.click();return true} return false })()");
await sleep(800);
out['2_测试服验证码'] = await ev(`(() => {
  const modal = document.querySelector('.dm-modal');
  const tip = document.querySelector('.verify-demo.test-tip');
  const fill = document.querySelector('.verify-fill');
  if (fill) fill.click();
  const code = Array.from(document.querySelectorAll('.dm-modal input[type=text]')).map(i=>i.value);
  return {
    modalOpen: !!modal,
    tip: tip ? tip.textContent.replace(/\\s+/g,' ').trim() : '',
    fillBtn: !!fill,
    filledCode: code,
  };
})()`);
// 关闭弹窗
await ev(`(() => { const b=document.querySelector('.dm-close'); if(b) b.click(); const x=document.querySelector('.party-close'); if(x) x.click(); })()`);
await sleep(400);

// 3. 拼局描述：打开大厅→发起新拼局
await ev("(() => { const b=Array.from(document.querySelectorAll('.party-mode button')).find(x=>(x.textContent||'').includes('大厅')); if(b){b.click();return true} return false })()");
await sleep(400);
const toggled = await ev("(() => { const b=document.querySelector('.create-toggle'); if(b){b.click();return true} return false })()");
await sleep(400);
out['3_拼局描述输入'] = await ev(`(() => ({
  toggled: ${toggled},
  descInput: !!document.querySelector('.desc-input'),
  placeholder: (document.querySelector('.desc-input')||{}).placeholder||'',
  maxlength: (document.querySelector('.desc-input')||{}).maxLength||0,
}))()`);

// 4. 频道分享拼局：打开聊天
await ev(`(() => { const b=document.querySelector('.party-close'); if(b) b.click(); })()`);
await sleep(300);
await ev("(() => { const b=Array.from(document.querySelectorAll('.cap-btn')).find(x=>(x.textContent||'').includes('聊天')); if(b){b.click();return true} return false })()");
await sleep(500);
const shareBtn = await ev("(() => { const b=document.querySelector('.input-tools .tool-btn'); if(b){b.click();return true} return false })()");
await sleep(400);
out['4_频道分享'] = await ev(`(() => ({
  shareBtnFound: ${shareBtn},
  pickerOpen: !!document.querySelector('.share-picker'),
  shareItems: Array.from(document.querySelectorAll('.share-item')).map(e=>e.textContent.trim()).slice(0,5),
}))()`);

// 5. 热度人数范围：关闭聊天，点 scenic marker
await ev(`(() => { const b=document.querySelector('.chat-close'); if(b) b.click(); })()`);
await sleep(300);
await ev(`(() => {
  const m = Array.from(document.querySelectorAll('.amap-marker')).find(e => /博物馆|南京东路|外滩|新世界/.test(e.textContent||''));
  if (m) m.click();
})()`);
await sleep(600);
out['5_热度人数范围'] = await ev(`(() => {
  const pop = document.querySelector('.scene-popover');
  if (!pop) return { popoverOpen: false };
  return { popoverOpen: true, rows: Array.from(pop.querySelectorAll('.sp-row')).map(r=>r.textContent.replace(/\\s+/g,' ').trim()) };
})()`);

const shot = await send('Page.captureScreenshot', { format: 'png' });
writeFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/features_check.png', Buffer.from(shot.data, 'base64'));

console.log('=== 新功能验证 ===');
console.log(JSON.stringify(out, null, 2));
console.log('=== 控制台（最后 12 条）===');
console.log(logs.slice(-12).join('\n') || '(无)');
console.log('截图: features_check.png');
ws.close(); proc.kill(); process.exit(0);
