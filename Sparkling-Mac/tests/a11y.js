// Screen reader and contrast checks on the first-run, connection and sample screens.
const el=s=>document.querySelector(s)
const wait=async match=>{
 for(let i=0;i<200;i++){
  if(match())return
  await new Promise(resolve=>setTimeout(resolve,35))
 }
 throw Error('Timed out at '+document.body.innerText.slice(0,200))
}
const problems=[]
const rgb=c=>{const m=c.match(/[\d.]+/g).map(Number);return {r:m[0],g:m[1],b:m[2],a:m.length>3?m[3]:1}}
const luminance=({r,g,b})=>{
 const f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4}
 return .2126*f(r)+.7152*f(g)+.0722*f(b)
}
const background=node=>{
 // On macOS the sidebar is transparent over the system glass. Use its measured color.
 const glass=getComputedStyle(document.documentElement).getPropertyValue('--glass').trim()
 if(glass&&node.closest('aside')){
  const v=parseInt(glass.slice(1),16)
  let c={r:v>>16&255,g:v>>8&255,b:v&255,a:1}
  const layers=[]
  for(let n=node;n&&n.tagName!=='ASIDE';n=n.parentElement)layers.unshift(rgb(getComputedStyle(n).backgroundColor))
  // Translucent highlights (the selected project) lie on top of the glass.
  for(const l of layers)if(l.a>0)c={r:l.r*l.a+c.r*(1-l.a),g:l.g*l.a+c.g*(1-l.a),b:l.b*l.a+c.b*(1-l.a),a:1}
  return c
 }
 for(let n=node;n;n=n.parentElement){
  const c=rgb(getComputedStyle(n).backgroundColor)
  if(c.a>.9)return c
 }
 return rgb(getComputedStyle(document.body).backgroundColor)
}
const visible=n=>n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden'
const audit=screen=>{
 const scope=el('dialog[open]')||document
 // Every control needs a name a screen reader can say.
 for(const b of scope.querySelectorAll('button,a'))
  if(visible(b)&&!b.textContent.trim()&&!b.getAttribute('aria-label'))problems.push(screen+': unnamed '+(b.dataset.a||b.tagName))
 for(const i of scope.querySelectorAll('input,select,textarea')){
  if(i.type==='hidden'||!visible(i))continue
  if(!i.closest('label')&&!i.getAttribute('aria-label')&&!(i.id&&scope.querySelector('label[for="'+i.id+'"]')))
   problems.push(screen+': unlabeled field '+(i.id||i.name||i.type))
 }
 const ids=[...document.querySelectorAll('[id]')].map(n=>n.id)
 const twice=ids.filter((id,k)=>ids.indexOf(id)!==k)
 if(twice.length)problems.push(screen+': duplicate id '+twice.join(','))
 if(!el('main'))problems.push(screen+': no main landmark')
 if(!el('dialog[open]')&&document.querySelectorAll('main h1').length!==1)problems.push(screen+': expected one h1')
 // WCAG AA: 4.5:1 for normal text, 3:1 for large text.
 const walker=document.createTreeWalker(scope===document?document.body:scope,NodeFilter.SHOW_TEXT)
 const seen=new Set()
 while(walker.nextNode()){
  const node=walker.currentNode.parentElement
  if(!walker.currentNode.textContent.trim()||seen.has(node)||!visible(node)||node.closest('svg,[aria-hidden=true]'))continue
  if(node.closest('button:disabled'))continue
  seen.add(node)
  const style=getComputedStyle(node)
  const fg=rgb(style.color),bg=background(node)
  const [hi,lo]=[luminance(fg),luminance(bg)].sort((a,b)=>b-a)
  const ratio=(hi+.05)/(lo+.05)
  const large=parseFloat(style.fontSize)>=24||(parseFloat(style.fontSize)>=18.66&&+style.fontWeight>=700)
  if(ratio<(large?3:4.5))problems.push(screen+': contrast '+ratio.toFixed(2)+' "'+walker.currentNode.textContent.trim().slice(0,40)+'"')
 }
}
await wait(()=>el('.intro'))
audit('first run')
el('[data-a=connection]').click()
await wait(()=>el('#connectForm'))
audit('connection form')
el('[data-a=close]').click()
el('[data-a=help]').click()
audit('quick guide')
el('[data-a=close]').click()
el('[data-a=sample]').click()
await wait(()=>el('.sheet img'))
audit('sample backup')
// Counts read as words, never "file(s)".
if(count(1,'file')!=='1 file'||count(3,'file')!=='3 files'||count(0,'course file')!=='0 course files')problems.push('plural wording')
// "Time (s)" on a plot axis is a unit; "file(s)" is not.
if(/[a-z]\(s\)/i.test(document.body.innerText))problems.push('unfinished plural on screen')
// The sidebar width matches the system material placed behind it on macOS (main.swift railWidth).
if(Math.round(el('aside').getBoundingClientRect().width)!==(innerWidth<980?212:252))problems.push('sidebar width '+el('aside').getBoundingClientRect().width)
if(!document.documentElement.classList.contains('material'))problems.push('macOS material class missing')
if(!getComputedStyle(document.documentElement).getPropertyValue('--glass').trim())problems.push('glass color missing')
// main.swift places window drag regions over the top 52 pt of the sidebar and the top 14 pt of the main area.
for(const b of document.querySelectorAll('button,a,input,select,summary')){
 const r=b.getBoundingClientRect()
 if(!r.width)continue
 if(r.top<(r.left<(innerWidth<980?212:252)?52:14))problems.push('control under window drag region: '+(b.dataset.a||b.textContent.trim().slice(0,20)))
}
// Transfer progress wording.
const M=1048576
for(const [t,expected] of [
 [{kind:'backup',done:M,total:4*M,started:0,updated:6},'Backing up · 1 MiB of 4 MiB · less than a minute left'],
 [{kind:'restore',done:M,total:21*M,started:0,updated:6},'Restoring · 1 MiB of 21 MiB · about 2 min left'],
 [{kind:'backup',done:M,total:4*M,started:0,updated:1},'Backing up · 1 MiB of 4 MiB'],
 [{kind:'backup',done:10,total:M-1,started:0,updated:9},''],
 [undefined,'']])if(transferText(t)!==expected)problems.push('progress text: '+transferText(t))
if(problems.length)throw Error(problems.join(' | '))
return 'PASS'
