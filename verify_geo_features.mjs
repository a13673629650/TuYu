import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = 'https://map.dehuiai.cn';
const PORT = 9352;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SHOTDIR = 'C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/';
const proc = spawn(CHROME, ['--remote-debugging-port='+PORT,'--user-data-dir='+mkdtempSync(join(tmpdir(),'tuyu-geo-')),
  '--headless=new','--disable-gpu','--no-sandbox','--hide-scrollbars','--window-size=1440,900',BASE],{stdio:'ignore'});
let page=null;
for(let i=0;i<100;i++){try{const l=await(await fetch('http://127.0.0.1:'+PORT+'/json')).json();page=l.find(t=>t.type==='page');if(page)break}catch(e){}await sleep(300)}
if(!page){console.log('FAIL no page');proc.kill();process.exit(1)}
const ws=new WebSocket(page.webSocketDebuggerUrl);let id=0;const p=new Map();
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id&&p.has(m.id)){p.get(m.id)(m.result);p.delete(m.id)}};
await new Promise(r=>ws.onopen=r);
const send=(method,params={})=>new Promise(res=>{const i=++id;p.set(i,res);ws.send(JSON.stringify({id:i,method,params}))});
await send('Runtime.enable');await send('Page.enable');await sleep(10000);
const ev=async x=>{const r=await send('Runtime.evaluate',{expression:x,returnByValue:true,awaitPromise:true});return r.exceptionDetails?{__err:r.exceptionDetails.exception?.description?.split('\n')[0]}:r.result?.value};
const shot=async n=>{const s=await send('Page.captureScreenshot',{format:'png'});writeFileSync(SHOTDIR+'geo_'+n+'.png',Buffer.from(s.data,'base64'))};

// ── ① 频道覆盖水纹 ──────────────────────────────
const zones = await ev(`(() => ({
  sidebarCount: document.querySelectorAll('.ch-zone-dot').length,
  sidebarColors: Array.from(document.querySelectorAll('.ch-zone-dot')).map(e=>getComputedStyle(e).backgroundColor),
  mapLabels: Array.from(document.querySelectorAll('.ch-zone-label')).map(e=>({t:e.textContent.trim(),c:getComputedStyle(e).borderColor})),
  layerSwitch: (Array.from(document.querySelectorAll('.layer-name')).find(e=>e.textContent.includes('频道覆盖'))||{}).textContent||'',
  svgCircles: document.querySelectorAll('.amap-overlays svg ellipse, .amap-overlays svg circle, .amap-overlays svg path').length,
}))()`);
console.log('频道覆盖:', JSON.stringify(zones));
await shot('channels');

// 高德真实调用计数（前端能力日志里有没有 AMap.Circle）
const logs = await ev(`(() => {
  const el = Array.from(document.querySelectorAll('*')).find(e=>e.textContent && e.textContent.includes('AMap.Circle') && e.children.length<3);
  return el ? el.textContent.trim().slice(0,160) : '';
})()`);
console.log('能力日志:', logs || '(未在DOM直接找到)');

// ── ② 建局表单：高德搜索选点 ──────────────────────
// 打开拼局抽屉 → 切大厅 → 点"发起一个新拼局"
await ev(`(() => { const b=Array.from(document.querySelectorAll('.cap-btn')).find(x=>x.textContent.includes('拼局')); if(b)b.click(); })()`);
await sleep(1200);
await ev(`(() => { const b=Array.from(document.querySelectorAll('button')).find(x=>/发起一个新拼局|创建新拼局|发起拼局/.test(x.textContent)); if(b)b.click(); })()`);
await sleep(1000);
const picker = await ev(`(() => ({
  exists: !!document.querySelector('.loc-picker'),
  input: !!document.querySelector('.loc-input'),
  searchBtn: (document.querySelector('.loc-search-btn')||{}).textContent?.trim()||'',
  locateBtn: (document.querySelector('.loc-tool')||{}).textContent?.trim()||'',
}))()`);
console.log('选点组件:', JSON.stringify(picker));
await shot('picker');

if (picker.exists) {
  // 真实输入关键词并搜索（高德 PlaceSearch JS API）
  await ev(`(() => { const i=document.querySelector('.loc-input'); if(!i)return;
    const setter=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
    setter.call(i,'上海博物馆'); i.dispatchEvent(new Event('input',{bubbles:true})); })()`);
  await sleep(400);
  await ev(`(() => { const b=document.querySelector('.loc-search-btn'); if(b)b.click(); })()`);
  await sleep(3000);
  const results = await ev(`(() => ({
    n: document.querySelectorAll('.loc-result').length,
    items: Array.from(document.querySelectorAll('.loc-result .loc-r-main b')).map(e=>e.textContent.trim()).slice(0,6),
    msg: (document.querySelector('.loc-msg')||{}).textContent?.trim()||'',
  }))()`);
  console.log('高德搜索结果:', JSON.stringify(results));
  await shot('search_results');

  if (results.n > 0) {
    await ev(`(() => { const b=document.querySelector('.loc-result'); if(b)b.click(); })()`);
    await sleep(600);
    const picked = await ev(`(() => ({
      picked: (document.querySelector('.loc-picked .loc-picked-main b')||{}).textContent?.trim()||'',
      addr: (document.querySelector('.loc-picked .loc-picked-main small')||{}).textContent?.trim()||'',
    }))()`);
    console.log('选中地点:', JSON.stringify(picked));
    await shot('picked');
  }

  // 定位按钮：headless 无定位权限，验证按钮存在且点击后有反馈即可
  await ev(`(() => { const b=document.querySelector('.loc-tool'); if(b)b.click(); })()`);
  await sleep(2500);
  const locate = await ev(`(() => ({
    btn: (document.querySelector('.loc-tool')||{}).textContent?.trim()||'',
    msg: (document.querySelector('.loc-msg')||{}).textContent?.trim()||'',
    picked: (document.querySelector('.loc-picked .loc-picked-main b')||{}).textContent?.trim()||'',
  }))()`);
  console.log('定位反馈:', JSON.stringify(locate));
}

ws.close();proc.kill();process.exit(0);
