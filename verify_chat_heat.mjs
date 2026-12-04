import { spawn } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const BASE = 'https://map.dehuiai.cn';
const PORT = 9344;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const proc = spawn(CHROME, ['--remote-debugging-port='+PORT,'--user-data-dir='+mkdtempSync(join(tmpdir(),'tuyu-chat-')),
  '--headless=new','--disable-gpu','--no-sandbox','--hide-scrollbars','--window-size=1440,900',BASE],{stdio:'ignore'});
let page=null;
for(let i=0;i<100;i++){try{const l=await(await fetch('http://127.0.0.1:'+PORT+'/json')).json();page=l.find(t=>t.type==='page');if(page)break}catch(e){}await sleep(300)}
if(!page){console.log('FAIL');proc.kill();process.exit(1)}
const ws=new WebSocket(page.webSocketDebuggerUrl);let id=0;const p=new Map();
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id&&p.has(m.id)){p.get(m.id)(m.result);p.delete(m.id)}};
await new Promise(r=>ws.onopen=r);
const send=(method,params={})=>new Promise(res=>{const i=++id;p.set(i,res);ws.send(JSON.stringify({id:i,method,params}))});
await send('Runtime.enable');await send('Page.enable');await sleep(9000);
const ev=async x=>{const r=await send('Runtime.evaluate',{expression:x,returnByValue:true,awaitPromise:true});return r.exceptionDetails?{__err:r.exceptionDetails.exception?.description?.split('\n')[0]}:r.result?.value};
const shot=async n=>{const s=await send('Page.captureScreenshot',{format:'png'});writeFileSync('C:/Users/admin/WorkBuddy/2026-12-03-09-14-24/panel_'+n+'.png',Buffer.from(s.data,'base64'))};

// 1) 聊天：直接点 .cap-btn 里含"聊天"的，等久一点
await sleep(500);
const chat = await ev(`(() => ({ open: !!document.querySelector('.chat-panel'), tools: Array.from(document.querySelectorAll('.input-tools .tool-btn')).map(b=>b.textContent.trim()) }))()`);
console.log('聊天面板:', JSON.stringify(chat));
if (chat.open) {
  await ev(`(() => { const b=document.querySelector('.input-tools .tool-btn'); if(b)b.click(); })()`);
  await sleep(600);
  const picker = await ev(`(() => ({ open: !!document.querySelector('.share-picker'), items: Array.from(document.querySelectorAll('.share-item')).map(e=>e.textContent.trim()).slice(0,5) }))()`);
  console.log('分享选择器:', JSON.stringify(picker));
  await shot('chat_share');
  // 发一条分享消息验证 party_share 卡片
  await ev(`(() => { const b=document.querySelector('.share-item'); if(b)b.click(); })()`);
  await sleep(1200);
  const cards = await ev(`(() => ({ cards: document.querySelectorAll('.party-share-card').length, text: (document.querySelector('.party-share-card')||{}).textContent?.replace(/\\s+/g,' ').trim().slice(0,120)||'' }))()`);
  console.log('分享卡片:', JSON.stringify(cards));
  await shot('chat_card');
}

// 2) 热度：关聊天，等，然后用 marker 的 data 或直接 dispatchEvent
await ev(`(() => { const c=document.querySelector('.chat-close'); if(c)c.click(); })()`);
await sleep(800);
const heatClick = await ev(`(() => {
  const ms=Array.from(document.querySelectorAll('.amap-marker'));
  const m=ms.find(e=>/上海博物馆|南京东路/.test(e.textContent||''));
  if(!m) return {clicked:false,n:ms.length};
  const r=m.getBoundingClientRect();
  return {x:r.left+r.width/2,y:r.top+r.height/2,cls:m.className};
})()`);
console.log('热力marker:', JSON.stringify(heatClick));
if(heatClick.x){
  await send('Input.dispatchMouseEvent',{type:'mousePressed',x:heatClick.x,y:heatClick.y,button:'left',clickCount:1});
  await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:heatClick.x,y:heatClick.y,button:'left',clickCount:1});
}
console.log('热力点击:', JSON.stringify(heatClick));
await sleep(1200);
const heat = await ev(`(() => { const pop=document.querySelector('.scene-popover'); if(!pop)return{open:false};return{open:true,rows:Array.from(pop.querySelectorAll('.sp-row')).map(r=>r.textContent.replace(/\\s+/g,' ').trim())} })()`);
console.log('热度弹层:', JSON.stringify(heat));
await shot('heat2');
ws.close();proc.kill();process.exit(0);
