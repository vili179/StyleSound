const pw=require(process.env.PW||'playwright');(async()=>{const eng=process.env.ENGINE||'chromium';const b=await pw[eng].launch(eng=='chromium'?{args:['--autoplay-policy=no-user-gesture-required']}:{});const base=process.env.BASE||'http://127.0.0.1:8001';
for(const mode of ['normal','no-duration','replay-a','pick-early','save-fails']){const p=await b.newPage({viewport:{width:375,height:667},deviceScaleFactor:1});let puts=0,failing=mode=='save-fails';p.on('pageerror',e=>console.log('ERR',e.message));
if(mode=='no-duration')await p.addInitScript(()=>Object.defineProperty(HTMLMediaElement.prototype,'duration',{get:()=>NaN}));
await p.route('**/api/study/0*/*',r=>{puts++;return failing?r.abort():r.continue()});
await p.goto(base+'/study/?check');await p.waitForTimeout(900);await p.click('#start');await p.waitForSelector('#round:not([hidden])');const ask=()=>p.textContent('#ask');
await p.waitForTimeout(1000);
if(mode=='replay-a'){for(let i=0;i<4;i++){await p.click('[data-side=a] .play');await p.waitForTimeout(1500)}console.log(' replaying A:',await ask());await p.waitForTimeout(2500)}
if(mode=='pick-early'){await p.click('[data-side=b] .pick');console.log(' early pick:',await ask(),'votes',puts)}
if(mode!='pick-early')await p.waitForTimeout(3000);else await p.waitForTimeout(3500);
await p.click('[data-side=a] .pick');console.log(' pick A before B heard:',await ask(),'votes',puts,'playing',await p.evaluate(()=>document.querySelector('.playing')?.dataset.side));
await p.waitForFunction(()=>document.querySelector('#ask').textContent=='Which one fits better?',null,{timeout:9000});
await p.click('[data-side=a] .pick');
if(failing){await p.waitForSelector('#problem:not([hidden])',{timeout:40000});console.log(' failed:',await p.textContent('#problem'));failing=false;await p.click('[data-side=a] .pick',{position:{x:20,y:5}})}
await p.waitForFunction(()=>document.querySelector('#count').textContent.startsWith('Outfit 2'),null,{timeout:9000});console.log(eng,mode,'ok, votes sent',puts,'problem hidden',await p.isHidden('#problem'));await p.close()}await b.close()})().catch(e=>{console.log('FAIL',e.message.split('\n')[0]);process.exit(1)})
