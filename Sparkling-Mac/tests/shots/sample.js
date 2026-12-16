await wait(()=>!!el('.output svg, .output img'))
await settle()
return 'PASS'
