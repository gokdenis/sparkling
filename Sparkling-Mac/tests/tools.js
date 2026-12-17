const el=s=>document.querySelector(s)
const wait=async match=>{
 for(let i=0;i<200;i++){
  if(match())return
  await new Promise(resolve=>setTimeout(resolve,35))
 }
 throw Error('Timed out at '+document.body.innerText.slice(0,320))
}
const check=(value,name)=>{if(!value)throw Error(name)}
await wait(()=>el('h1')?.textContent==='Sparkling needs repair')
check(el('main').textContent.includes('Reinstall Sparkling'),'Offers repair')
check(!el('[data-a=connection],[data-a=new],[data-a=tools]'),'No unavailable controls')
el('[data-a=reload]').click()
await wait(()=>el('h1')?.textContent==='Sparkling needs repair')
return 'PASS'
