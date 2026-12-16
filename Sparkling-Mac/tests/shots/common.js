// Shared helpers for documentation captures. Each script ends in the state to photograph.
const el=s=>document.querySelector(s)
const wait=async match=>{
 for(let i=0;i<400;i++){
  if(match())return
  if(el('dialog[open] h2')?.textContent==='Action stopped')throw Error(el('dialog p').textContent)
  await new Promise(resolve=>setTimeout(resolve,50))
 }
 throw Error('Timed out at '+String(match))
}
const click=a=>{
 const node=(el('dialog[open]')||document).querySelector('[data-a="'+a+'"]')
 if(!node||node.disabled)throw Error('Missing button '+a)
 node.click()
}
const settle=()=>{document.activeElement?.blur();return new Promise(r=>setTimeout(r,400))}
