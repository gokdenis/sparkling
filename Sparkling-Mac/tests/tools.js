const el=s=>document.querySelector(s)
const wait=async match=>{
 for(let i=0;i<200;i++){
  if(match())return
  await new Promise(resolve=>setTimeout(resolve,35))
 }
 throw Error('Timed out at '+document.body.innerText.slice(0,320))
}
const check=(value,name)=>{if(!value)throw Error(name)}
// A new Mac without Apple's Command Line Tools: explain the step, no terminal.
await wait(()=>el('h1')?.textContent==='One more step on this Mac')
check(el('main').textContent.includes('Command Line Tools'),'Explains the tools')
check(!el('[data-a=connection],[data-a=new]'),'No connection before Python works')
el('[data-a=tools]').click()
await wait(()=>el('dialog[open]')?.textContent.includes('Apple installer opened'))
el('[data-a=close]').click()
el('[data-a=reload]').click()
await wait(()=>el('h1')?.textContent==='One more step on this Mac')
return 'PASS'
