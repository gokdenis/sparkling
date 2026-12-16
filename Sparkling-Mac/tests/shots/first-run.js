await wait(()=>!!el('.intro'))
await settle()
return 'PASS'
