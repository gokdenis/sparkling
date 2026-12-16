const el=s=>document.querySelector(s)
const wait=async match=>{
 for(let i=0;i<320;i++){
  if(match())return
  if(el('dialog[open] h2')?.textContent==='Action stopped')throw Error(el('dialog p').textContent)
  await new Promise(resolve=>setTimeout(resolve,50))
 }
 throw Error('Timed out at '+String(match)+' · '+document.body.innerText.slice(-450))
}
const has=a=>!!el('[data-a="'+a+'"]')
const click=a=>{
 const node=(el('dialog[open]')||document).querySelector('[data-a="'+a+'"]')
 if(!node||node.disabled)throw Error('Missing button '+a)
 node.click()
}
const check=(condition,label)=>{if(!condition)throw Error(label)}
await wait(()=>has('connection')&&!!el('h1'))
const connect=async()=>{
 click('connection')
 await wait(()=>!!el('#connectForm'))
 el('#address').value='student@demo.invalid'
 el('#endTime').value='15'
 el('#interval').value='1'
 el('#connectForm').requestSubmit()
 await wait(()=>!!el('#replacement')||el('header').textContent.includes('Connected'))
 if(el('#replacement')){
  check(!el('dialog').textContent.includes('x'.repeat(43)),'do not supply own replacement')
  el('#replacement').value='SHA256:'+'x'.repeat(43)
  el('#replacementForm').requestSubmit()
 }
 await wait(()=>el('header').textContent.includes('Connected')&&!el('.progress'))
}
await connect()
click('new')
check(el('#profile').options.length===4,'profile choices')
el('#profile').value='pytorch'
el('#profile').onchange()
check(el('#description').textContent.includes('GPU'),'profile hint')
el('#target').value='physics'
click('create')
await wait(()=>has('lab')&&has('export'))
check(el('.sheet .notice')?.textContent.includes('no notebook'),'missing warning')
click('course')
click('remoteCourse')
await wait(()=>!!el('#course'))
click('copyCourse')
await wait(()=>!!el('.sheet')&&el('.sheet').textContent.includes('course.ipynb')&&!el('.progress'))
click('course')
click('upload')
await wait(()=>el('.sheet')?.textContent.includes('local-course.py')&&!el('.progress'))
click('course')
click('upload')
await wait(()=>el('dialog[open]')?.textContent.includes('already in the project'))
click('close')
click('save')
await wait(()=>has('lab')&&!!el('.sheet')&&!el('.progress'))
click('course')
click('example')
await wait(()=>el('.sheet')?.textContent.includes('Signal-lab.ipynb')&&!el('.progress'))
click('sizes')
await wait(()=>has('applyScope'))
check(el('#total').textContent.length>0&&!!el('input[value=b]'),'asset sizes')
el('input[value=m]').click()
click('applyScope')
await wait(()=>!el('.progress')&&has('packages'))
click('packages')
await wait(()=>has('applyPins'))
check(el('dialog').textContent.includes('Local build')&&el('dialog').textContent.includes('Installed from a local folder'),'package reasons')
el('input[value="scipy==1.15.3"]').click()
click('applyPins')
await wait(()=>!el('.progress')&&has('gpuTest')&&el('.sheet'))
click('gpuTest')
await wait(()=>el('dialog[open]')?.textContent.includes('256'))
click('close')
click('scope')
check(el('dialog').textContent.includes('scipy==')&&el('dialog').textContent.includes('model files'),'preferences saved')
click('close')
click('lab')
await wait(()=>!el('.progress')&&!el('dialog[open]'))
click('connection')
check(el('dialog').textContent.includes('running'),'tunnel status')
check(!document.body.innerText.includes('token='),'secret exposed')
click('end');click('disconnect')
await wait(()=>!el('.progress')&&el('header').textContent.includes('Offline'))
await connect()
click('version5')
await wait(()=>has('restore'))
click('restore')
check(el('#target').value.includes('-copy-'),'old backup defaults to separate copy')
el('#target').value='physics-copy'
click('confirmRestore')
await wait(()=>has('lab')&&el('h1').textContent==='physics-copy'&&!!el('.sheet'))
check(!el('.sheet').textContent.includes('course.ipynb'),'correct snapshot')
check(document.documentElement.scrollWidth<=innerWidth,'overflow')
click('end');click('disconnect')
await wait(()=>!el('.progress')&&el('header').textContent.includes('Offline'))
return 'PASS'
