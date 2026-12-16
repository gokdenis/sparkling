const el=s=>document.querySelector(s)
const wait=async match=>{
 for(let i=0;i<200;i++){
  if(match())return
  await new Promise(resolve=>setTimeout(resolve,35))
 }
 throw Error('Timed out at '+document.body.innerText.slice(0,320))
}
const check=(value,name)=>{if(!value)throw Error(name)}
const click=a=>el('[data-a="'+a+'"]').click()
const ready=()=>el('.sheet .positive')
await wait(()=>el('.intro'))
check(!el('.positive,nav button'),'Empty library')
check(!el('[data-a=export]'),'Nothing to copy')
click('help')
check(el('dialog[open] .steps'),'Help')
click('close')
click('sample')
await wait(ready)
check(el('h1').textContent==='Wave-lab'&&el('.sampleMode'),'Wrong library')
check(!el('[data-a=connection],[data-a=new],[data-a=reveal]'),'Sample isolation')
check(document.querySelectorAll('.history button').length===3,'Versions')
await wait(()=>el('img')?.naturalWidth>0)
check(el('.figureLabel').textContent.includes('3'),'Comparison plot')
click('prev')
check(el('.figureLabel').textContent.includes('2'),'First plot')
click('version2')
await wait(ready)
check(el('.notice')?.textContent.includes('no notebook'),'Incomplete version')
click('version1')
await wait(ready)
check(el('img')&&!el('[data-a=prev]'),'One plot')
click('export')
await wait(()=>el('#message').textContent.includes('Verified copy'))
check(document.documentElement.scrollWidth<=innerWidth,'Overflow')
click('sample')
await wait(()=>el('.intro'))
check(!el('nav button,.sampleMode'),'Sample leaked')
return 'PASS'
