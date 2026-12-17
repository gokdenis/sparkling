const el=s=>document.querySelector(s)
if(!el('.sampleMode img')?.naturalWidth)throw Error('Missing sample plot')
if(document.documentElement.scrollWidth>innerWidth)throw Error('Overflow')
if(el('nav').textContent!=='Wave-lab')throw Error('Private project visible')
// Three sample backups share notes.txt; the size counts it once.
if(!/^3 backups · [0-9.]+ KiB$/.test(el('.usage')?.textContent||'')||!el('.usage').title.includes('on this Mac'))throw Error('Backup size missing: '+el('.usage')?.textContent)
el('[data-a=sample]').click()
for(let i=0;i<100&&!el('[role=alert]');i++)await new Promise(r=>setTimeout(r,40))
if(el('nav')?.textContent.includes('Wave-lab')||!el('[role=alert]'))throw Error('Failed to return to personal library')
return 'PASS'
