const pw=require(process.env.PW||'playwright');(async()=>{const eng=process.env.ENGINE||'chromium';const b=await pw[eng].launch(eng=='chromium'?{args:['--autoplay-policy=no-user-gesture-required']}:{});const base=process.env.BASE||'http://127.0.0.1:8001';
for(const mode of ['half','back-and-forth','late-progress']){const p=await b.newPage({viewport:{width:375,height:667}});p.on('pageerror',e=>console.log('ERR',e.message));
if(mode=='late-progress')await p.addInitScript(()=>{const o=EventTarget.prototype.addEventListener;EventTarget.prototype.addEventListener=function(t,f,x){if(t=='timeupdate'){let last=0;return o.call(this,t,e=>{const n=Date.now();if(n-last>5000){last=n;f(e)}},x)}return o.call(this,t,f,x)}});
await p.goto(base+'/study/?check');await p.waitForTimeout(900);await p.click('#start');await p.waitForSelector('#round:not([hidden])');
const st=()=>p.evaluate(()=>[document.querySelector('#ask').textContent,[...document.querySelectorAll('.pick')].filter(n=>!n.classList.contains('waiting')&&!n.disabled).length]);
const w=n=>p.waitForTimeout(n);
if(mode=='back-and-forth'){await w(2000);await p.click('[data-side=b] .play');await w(2000);await p.click('[data-side=a] .play');await w(2000);await p.click('[data-side=b] .play');await w(2000);console.log(mode,'4 listens of 2 s',JSON.stringify(await st()));await p.click('[data-side=a] .pick');console.log('  after tapping pick',JSON.stringify(await st()))}
else{await w(7500);await p.click('[data-side=b] .play');await w(mode=='half'?7500:4000);if(mode!='half'){console.log('  before tap',JSON.stringify(await st()));await p.click('[data-side=a] .pick');await w(1200);console.log('  now at',await p.textContent('#count'))}console.log(mode,JSON.stringify(await st()))}
await p.close()}await b.close()})()
