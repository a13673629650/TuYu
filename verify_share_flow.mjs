/** 用已验证身份验证「分享拼局」完整流程：发消息 → party_share 卡片 → 复制链接 */
import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = 'https://map.dehuiai.cn';
const PORT = 9345;
const TOKEN = process.env.TUYU_TOKEN || '';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const proc = spawn(CHROME, ['--remote-debugging-port='+PORT,'--user-data-dir='+mkdtempSync(join(tmpdir(),'tuyu-share-')),
  '--headless=new','--disable-gpu','--no-sandbox','--hide-scrollbars','--window-size=1440,900',BASE],{stdio:'ignore'});
let page=null;
for(let i=0;i<100;i++){try{const l=await(await fetch('http://127.0.0.1:'+PORT+'/json')).json();page=l.find(t=>t.type==='page');if(page)break}catch(e){}await sleep(300)}
const ws=new WebSocket(page.webSocketDebuggerUrl);let id=0;const p=new Map();
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id&&p.has(m.id)){p.get(m.id)(m.result);p.delete(m.id)}};
await new Promise(r=>ws.onopen=r);
const send=(method,params={})=>new Promise(res=>{const i=++id;p.set(i,res);ws.send(JSON.stringify({id:i,method,params}))});
await send('Runtime.enable');await send('Page.enable');await sleep(3000);
const ev=async x=>{const r=await send('Runtime.evaluate',{expression:x,returnByValue:true,awaitPromise:true});return r.exceptionDetails?{__err:r.exceptionDetails.exception?.description?.split('\n')[0]}:r.result?.value};

// 注入 token 并刷新，恢复已验证身份
if (TOKEN) {
  await ev(`localStorage.setItem('map-pulse-token', ${JSON.stringify(TOKEN)}); 'ok'`);
  await send('Page.navigate',{url:BASE});
  await sleep(9000);
}
const idState = await ev(`(() => ({ verified: !!document.querySelector('.phone-verified'), nickname: (document.querySelector('.user-nick')||{}).textContent||'', chatOpen: !!document.querySelector('.chat-panel') }))()`);
console.log('身份:', JSON.stringify(idState));

// 打开分享选择器
await ev(`(() => { const b=document.querySelector('.input-tools .tool-btn'); if(b)b.click(); })()`);
await sleep(600);
const picker = await ev(`(() => ({ open:!!document.querySelector('.share-picker'), items:Array.from(document.querySelectorAll('.share-item')).map(e=>e.textContent.trim()).slice(0,5) }))()`);
console.log('分享列表:', JSON.stringify(picker));

// 点第一个拼局分享
await ev(`(() => { const b=document.querySelector('.share-item'); if(b)b.click(); })()`);
await sleep(3000);
const card = await ev(`(() => {
  const c=document.querySelector('.party-share-card');
  if(!c)return{found:false,msgCount:document.querySelectorAll('.msg').length};
  return{ found:true, text:c.textContent.replace(/\\s+/g,' ').trim().slice(0,160),
    copyBtn:!!c.querySelector('.psc-copy'), openBtn:!!c.querySelector('.psc-open') };
})()`);
console.log('分享卡片:', JSON.stringify(card));
const allMsgs=await ev("(() => Array.from(document.querySelectorAll('.msg')).map(m=>({cls:m.className,text:m.textContent.replace(/\s+/g,' ').trim().slice(0,100)})))()");console.log('所有消息:',JSON.stringify(allMsgs));
const s=await send('Page.captureScreenshot',{format:'png'});
writeFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/panel_share_card.png',Buffer.from(s.data,'base64'));
ws.close();proc.kill();process.exit(0);
