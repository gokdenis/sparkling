await wait(()=>!!el('[data-a=connection]')&&!!el('h1'))
click('connection')
await wait(()=>!!el('#connectForm'))
el('#address').value='student@demo.invalid'
el('#endTime').value='95'
el('#interval').value='5'
el('#connectForm').requestSubmit()
await wait(()=>!!el('#replacement')||el('header').textContent.includes('Connected'))
if(el('#replacement')){el('#replacement').value='SHA256:'+'x'.repeat(43);el('#replacementForm').requestSubmit()}
await wait(()=>el('header').textContent.includes('Connected')&&!el('.progress'))
click('new')
el('#profile').value='science'
el('#profile').onchange()
el('#target').value='signal-lab'
click('create')
await wait(()=>!!el('[data-a=lab]'))
click('course')
click('example')
await wait(()=>el('.sheet')?.textContent.includes('Signal-lab.ipynb')&&!el('.progress'))
click('save')
await wait(()=>!!el('.sheet')&&!el('.progress')&&!el('dialog[open]'))
await settle()
return 'PASS'
