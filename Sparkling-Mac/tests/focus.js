const action=a=>document.querySelector('[data-a="'+a+'"]')
const check=(value,name)=>{if(!value)throw Error(name)}
const wait=async match=>{
 for(let i=0;i<120;i++){
  if(match())return
  await new Promise(resolve=>setTimeout(resolve,35))
 }
 throw Error('Timed out '+match)
}
const inspect=()=>{
 const unlabeled=Array.from(document.querySelectorAll('button')).filter(b=>b.getClientRects().length&&!b.textContent.trim()&&!b.getAttribute('aria-label'))
 check(!unlabeled.length,'No label for '+unlabeled.map(b=>b.dataset.a))
 check(!document.querySelector('img:not([alt]),img[alt=""]'),'Missing image text')
 check(document.documentElement.scrollWidth<=innerWidth,'Overflow')
}
const activate=a=>{
 const el=action(a)
 el.focus()
 check(el===document.activeElement,'Cannot focus '+a)
 el.click()
}
await wait(()=>action('prev'))
inspect()
activate('help')
const dlg=document.querySelector('dialog[open]')
check(dlg.contains(document.activeElement),'Dialog lost focus')
check(document.getElementById(dlg.getAttribute('aria-labelledby')),'Dialog title missing')
inspect()
dlg.close()
check(document.activeElement===action('help'),'Return from guide')
activate('version1')
await wait(()=>document.querySelector('.sheet img'))
check(action('version1')===document.activeElement,'Version focus')
check(action('version1').getAttribute('aria-current')==='true','Selected version')
inspect()
activate('version0')
await wait(()=>action('prev'))
activate('prev')
check(action('next')===document.activeElement,'Lost focus at first output')
activate('next')
check(action('prev')===document.activeElement,'Lost focus at last output')
activate('sample')
await wait(()=>document.querySelector('.intro'))
inspect()
check(document.activeElement===document.querySelector('h1'),'Focus after leaving sample')
return 'PASS'
