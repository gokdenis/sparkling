const wait=async selector=>{
 for(let i=0;i<200;i++){
  if(document.querySelector(selector))return
  await new Promise(resolve=>setTimeout(resolve,35))
 }
 throw Error('Timeout waiting for '+selector)
}
const expect=(condition,message)=>{if(!condition)throw Error(message)}
const click=a=>document.querySelector('[data-a="'+a+'"]').click()
await wait('[role=alert]')
expect(!document.querySelector('[data-a=export],[data-a=reveal],.positive,.output'),'fail closed')
click('version1');await wait('.sheet .positive')
expect(document.querySelector('pre').textContent.startsWith('<img')&&!document.querySelector('img'),'inert text')
expect(document.documentElement.scrollWidth<=innerWidth,'overflow')
click('project1');await wait('.notice')
expect(document.querySelector('.notice').textContent.includes('no notebook'),'missing notebook')
click('project0');await wait('[role=alert]')
expect(!document.querySelector('.sheet'),'old data after error')
return 'PASS'
