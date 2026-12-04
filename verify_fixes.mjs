/** 端到端验证三项修复：拼局图标层级 / 点击进房 / 私聊分享拼局 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = 'https://map.dehuiai.cn';
const PORT = 9347;
const TOKEN = process.env.TUYU_TOKEN || '';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const OUT = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24';
const proc = spawn(CHROME, ['--remote-debugging-port=' + PORT, '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-fix-')),
  '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars', '--window-size=1440,900', BASE], { stdio: 'ignore' });
let page = null;
for (let i = 0; i < 100; i++) {
  try { const l = await (await fetch('http://127.0.0.1:' + PORT + '/json')).json(); page = l.find(t => t.type === 'page'); if (page) break } catch (e) {}
  await sleep(300);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const p = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && p.has(m.id)) { p.get(m.id)(m.result); p.delete(m.id) } };
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(res => { const i = ++id; p.set(i, res); ws.send(JSON.stringify({ id: i, method, params })) });
await send('Runtime.enable'); await send('Page.enable'); await sleep(3000);
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true }); return r.exceptionDetails ? { __err: r.exceptionDetails.exception?.description?.split('\n')[0] } : r.result?.value };
const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync(join(OUT, name), Buffer.from(s.data, 'base64')) };

// 恢复已验证身份：新文档注入保证页面脚本执行前 token 已就位；带时间戳强制真刷新
await send('Page.addScriptToEvaluateOnNewDocument', { source: `try{localStorage.setItem('map-pulse-token', ${JSON.stringify(TOKEN)})}catch(e){}` });
await ev(`localStorage.setItem('map-pulse-token', ${JSON.stringify(TOKEN)}); 'ok'`);
await send('Page.navigate', { url: BASE + '?v=' + Date.now() });
await sleep(11000);
console.log('身份:', JSON.stringify(await ev(`(() => ({
  token: (localStorage.getItem('map-pulse-token')||'').slice(0,8),
  verified: !!document.querySelector('.phone-verified'),
  nick: (document.querySelector('.user-nick')||{}).textContent?.trim()||'',
  partyMarkers: document.querySelectorAll('.party-marker').length,
  roleMarkers: document.querySelectorAll('.role-marker').length,
  chatOpen: !!document.querySelector('.chat-panel')
}))()`)));

// 拉第二个账号上线，A 页面才有可点私聊的头像
const TOKEN2 = process.env.TUYU_TOKEN2 || '';
let ws2 = null, proc2 = null;
if (TOKEN2) {
  proc2 = spawn(CHROME, ['--remote-debugging-port=' + (PORT + 1), '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'tuyu-fix2-')),
    '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars', '--window-size=1024,768', BASE], { stdio: 'ignore' });
  let page2 = null;
  for (let i = 0; i < 100; i++) {
    try { const l = await (await fetch('http://127.0.0.1:' + (PORT + 1) + '/json')).json(); page2 = l.find(t => t.type === 'page'); if (page2) break } catch (e) {}
    await sleep(300);
  }
  if (page2) {
    ws2 = new WebSocket(page2.webSocketDebuggerUrl);
    let id2 = 0; const p2 = new Map();
    ws2.onmessage = e => { const m = JSON.parse(e.data); if (m.id && p2.has(m.id)) { p2.get(m.id)(m.result); p2.delete(m.id) } };
    await new Promise(r => ws2.onopen = r);
    const send2 = (method, params = {}) => new Promise(res => { const i = ++id2; p2.set(i, res); ws2.send(JSON.stringify({ id: i, method, params })) });
    await send2('Runtime.enable');
    await send2('Page.addScriptToEvaluateOnNewDocument', { source: `try{localStorage.setItem('map-pulse-token', ${JSON.stringify(TOKEN2)})}catch(e){}` });
    await send2('Page.navigate', { url: BASE + '?v=' + Date.now() });
    await sleep(7000);
  }
}
await sleep(4000); // 等 presence 广播把第二个成员推到 A 页面
console.log('在线成员数:', JSON.stringify(await ev(`({ n:document.querySelectorAll('.role-marker').length, online:(document.querySelector('.online-count')||{}).textContent?.trim()||'' })`)));

// ① 拼局图标必须可见且压在人物头像之上：真实鼠标点它的中心
const pm = await ev(`(() => {
  const el = Array.from(document.querySelectorAll('.party-marker .pm-icon')).find(e => e.getBoundingClientRect().width > 0);
  if (!el) return { found:false, n:document.querySelectorAll('.party-marker').length };
  const r = el.getBoundingClientRect();
  const zs = Array.from(document.querySelectorAll('.party-marker')).slice(0,3).map(e => getComputedStyle(e.parentElement||e).zIndex);
  return { found:true, x:r.left+r.width/2, y:r.top+r.height/2, w:r.width, h:r.height, zs };
})()`);
console.log('拼局图标:', JSON.stringify(pm));
await shot('fixes_map.png');
if (pm.found) {
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: pm.x, y: pm.y, button: 'left', clickCount: 1 });
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: pm.x, y: pm.y, button: 'left', clickCount: 1 });
  await sleep(2800);
}

// ② 点击后右侧必须切到“我的房间”并显示房间标题
const room = await ev(`(() => ({
  drawer: !!document.querySelector('.party-drawer'),
  activeTab: (document.querySelector('.party-mode button.active')||{}).textContent?.trim()||'',
  roomHead: (document.querySelector('.room-head')||{}).textContent?.replace(/\\s+/g,' ').trim()||'',
  empty: !!document.querySelector('.room-empty'),
  dmOpenedByMistake: !!document.querySelector('.dm-modal')
}))()`);
console.log('点击进房:', JSON.stringify(room));
await shot('fixes_room.png');

// ③ 私聊分享：关抽屉 → 开私聊 → 分享选择器 → 出卡片
await ev(`(() => { const b=document.querySelector('.party-close'); if(b)b.click(); })()`);
await sleep(600);
const opened = await ev(`(() => {
  const el = Array.from(document.querySelectorAll('.role-marker:not(.is-me)')).find(e => e.getBoundingClientRect().width > 0);
  if (!el) return false;
  const oc = el.getAttribute('onclick') || '';
  const m = oc.match(/\\('([^']+)'\\)/);
  if (m && typeof window.__mapPulseRoleClick === 'function') { window.__mapPulseRoleClick(m[1]); return true }
  return false;
})()`);
await sleep(1200);
const dm = await ev(`(() => ({ opened:!!document.querySelector('.dm-modal'), title:(document.querySelector('.dm-modal .modal-title')||{}).textContent?.replace(/\\s+/g,' ').trim()||'' }))()`);
console.log('私聊弹层:', JSON.stringify({ trigger: opened, ...dm }));
await ev(`(() => { const b=document.querySelector('.dm-tools .tool-btn'); if(b)b.click(); })()`);
await sleep(700);
const picker = await ev(`(() => ({
  open: !!document.querySelector('.dm-share-picker'),
  items: Array.from(document.querySelectorAll('.dm-share-picker .share-item')).map(e=>e.textContent.replace(/\\s+/g,' ').trim()).slice(0,5)
}))()`);
console.log('私聊分享列表:', JSON.stringify(picker));
await ev(`(() => { const b=document.querySelector('.dm-share-picker .share-item'); if(b)b.click(); })()`);
await sleep(2200);
const card = await ev(`(() => {
  const c = document.querySelector('.dm-party-card');
  if (!c) return { found:false, bubbles:Array.from(document.querySelectorAll('.dm-bubble')).map(e=>e.textContent) };
  return { found:true, text:c.textContent.replace(/\\s+/g,' ').trim().slice(0,200),
           desc:!!c.querySelector('.dpc-desc'), openBtn:!!c.querySelector('.dpc-actions button'),
           channelCard:!!document.querySelector('.party-share-card') };
})()`);
console.log('私聊分享卡片:', JSON.stringify(card));
await shot('fixes_dm.png');

if (ws2) ws2.close(); if (proc2) proc2.kill(); ws.close(); proc.kill(); process.exit(0);
