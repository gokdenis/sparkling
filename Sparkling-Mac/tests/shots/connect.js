await wait(()=>!!el('.intro'))
click('connection')
await wait(()=>!!el('#connectForm'))
el('#address').value='s12345@dgx-spark-07'
el('#endTime').value='18:30'
await settle()
return 'PASS'
