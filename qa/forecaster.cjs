// Run with Playwright and axe-core against the localhost fixture server.
const { chromium }=require('playwright'), axe=require('axe-core'), fs=require('fs'), assert=require('node:assert/strict');
const out=process.env.FLOW_OUT||'qa/runs/forecaster', host=process.env.PREVIEW||'http://127.0.0.1:8765/';
assert.ok(['127.0.0.1','localhost'].includes(new URL(host).hostname));
fs.mkdirSync(out,{recursive:true});
(async()=>{
const b=await chromium.launch({executablePath:process.env.CHROMIUM||chromium.executablePath(),args:['--no-sandbox']});
const errors=[], audits=[];
try {
for(const width of [1440,390,768,320]){
 const height=width===1440?900:width===768?1024:844;
 const p=await b.newPage({viewport:{width,height},hasTouch:width<=390,reducedMotion:width===320?'reduce':'no-preference',serviceWorkers:'block'});
 p.setDefaultTimeout(4500);
 p.on('pageerror',e=>errors.push(e.message));
 const tap=s=>width<=390?p.tap(s):p.click(s);
 const snap=async(name,audit=false)=>{
  await p.waitForTimeout(310);
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await p.screenshot({path:out+'/'+width+'-'+name+'.png'});
  if (audit) {
   const issues=await p.evaluate(async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]));
   audits.push({width,name,issues});
   if(issues.length) console.log(JSON.stringify(audits.at(-1)).slice(0,600));
  }
 };
 const ask=async(q,part)=>{
  await p.fill('#ef-input',q); await tap('#ef-send');
  await p.waitForFunction(()=>!document.querySelector('#ef-send').disabled);
  const answer=await p.locator('.ef-answer').last().innerText();
  assert.ok(answer.includes(part),q+' => '+answer);
 };
 const balance=async n=>{
  assert.equal(await p.innerText('#ef-balance strong'),n+' Wh');
  assert.ok((await p.innerText('#plan-balance')).includes(n+' Wh'));
 };
 await p.goto(host+'#energy');
 await p.waitForSelector('#plan-open');
 await p.evaluate(axe.source);
 await p.waitForFunction(()=>document.querySelector('#ef-mode').textContent.includes('Test'));
 await snap('start',true);
 await p.focus('#plan-open'); await p.keyboard.press('Enter');
 await p.waitForSelector('#plan-catalogue[open]');
 assert.equal(await p.locator('.plan-pick').count(),10);
 assert.equal(await p.evaluate(()=>getComputedStyle(document.documentElement).overflow),'hidden');
 await p.keyboard.press('Escape');
 assert.equal(await p.evaluate(()=>document.activeElement.id),'plan-open');
 await tap('#plan-open'); await snap('catalogue',true);
 const add=async id=>{ await tap('[data-appliance="'+id+'"]'); await tap('.plan-submit'); };
 if(width<=390){
   await p.setViewportSize({width,height:480});
   await p.locator('[data-appliance=speaker]').scrollIntoViewIfNeeded();
   assert.ok(await p.evaluate(()=>document.querySelector('#plan-options').scrollTop>0));
   assert.ok(await p.isVisible('#plan-done'));
   await p.setViewportSize({width,height});
 }
 await add('freezer'); await balance('2,040');
 await add('tv'); await balance('1,720');
 await snap('selected');
 await tap('#plan-done');
 await tap('[data-device=tv]'); await p.fill('#plan-hours','6'); await tap('.plan-submit');
 await balance('1,560');
 await tap('[data-row=tv] .plan-tool:last-of-type'); await balance('2,040');
 await p.evaluate(()=>scrollTo(0,0)); await snap('room');
 await p.screenshot({path:out+'/'+width+'-full.png',fullPage:true});
 await ask('Two fans how long?','20 hours 24 minutes');
 await ask('Actually three.','13 hours 36 minutes');
 await ask('Need to cook rice also.','how long');
 await ask('Half hour.','11 hours 16 minutes');
 await balance('2,040');
 const center=()=>p.locator('#ef').evaluate(el=>el.scrollIntoView({block:'center'}));
 await center(); await snap('conversation',true);
 await tap('#ef-clear');
 await ask('Watch TV for six hours','1,560');
 await balance('2,040');
 await center(); await snap('preview',true);
 await tap('.ef-answer summary');
 await snap('details');
 const apply='.ef-controls .ef-primary';
 await p.locator(apply).evaluate(e=>{e.click();e.click()});
 await balance('1,560');
 assert.equal(await p.locator('[data-row=tv]').count(),1);
 await ask('Change TV usage to four hours','1,720');
 await tap('.ef-controls .plan-link'); await balance('1,560');
 await ask('Remove TV','2,040');
 await tap('[data-device=tv]'); await p.fill('#plan-hours','5'); await tap('.plan-submit');
 assert.equal(await p.locator(apply).count(),0);
 await tap('.ef-controls .plan-link');
 await tap(apply); await balance('2,040');
 await p.selectOption('#language','ms'); await ask('tiga kipas berapa lama boleh guna','13 jam 36 minit');
 await p.selectOption('#language','iba'); await balance('2,040');
 await p.selectOption('#language','en');
 await p.context().setOffline(true);
 await ask('TV for two hours','Offline');
 await tap('#plan-open'); await add('fan'); await tap('#plan-done'); await balance('1,740');
 await p.context().setOffline(false);
 await tap('#ef-clear');
 let release;
 const wait=new Promise(r=>release=r);
 await p.route('**/energy-plan',async route=>{const response=await route.fetch();await wait;await route.fulfill({response}).catch(()=>{});});
 await p.fill('#ef-input','TV for six hours'); await tap('#ef-send');
 assert.ok(await p.isDisabled('#ef-send'));
 await center(); await snap('loading');
 p.once('dialog',d=>d.accept()); await tap('#plan-reset');
 await balance('3,000'); release();
 await p.waitForTimeout(150); assert.equal(await p.locator(apply).count(),0);
 await p.unroute('**/energy-plan');
 await p.route('**/energy-plan',r=>r.abort()); await ask('TV for six hours','couldn’t');
 await center(); await snap('error');
 await p.unroute('**/energy-plan');
 if (width===1440) {
   await tap('#ef-clear');
   await ask('<script>alert(1)</script>','plan electricity');
   assert.equal(await p.locator('#ef-log script').count(),0);
   await tap('#plan-open'); await add('fan'); await tap('#plan-dismiss');
   await balance('2,700');
   for (const act of ['edit','delete','cancel']) {
     let finish, received;
     const held=new Promise(r=>finish=r);
     const arrived=new Promise(r=>received=r);
     let hits=0;
     await p.route('**/energy-plan',async route=>{
       hits++;
       const res=await route.fetch();
       if(hits===1){received(); await held}
       await route.fulfill({response:res}).catch(()=>{});
     });
     await p.fill('#ef-input','TV for six hours');
     await p.evaluate(()=>{const f=document.querySelector('#ef-form');f.requestSubmit();f.requestSubmit()});
     await arrived;
     assert.equal(hits,1);
     if (act==='edit'){
       await tap('[data-device=fan]');await p.fill('#plan-hours','2');await tap('.plan-submit');
       await balance('2,900');
     } else if(act==='delete'){
       await tap('[data-row=fan] .plan-tool:last-of-type');await balance('3,000');
     } else await tap('.ef-controls .plan-link');
     await ask('Fan for 2 hours',act==='edit'?'2,800':'2,900');
     finish(); await p.waitForTimeout(150);
     assert.match(await p.locator('.ef-answer').last().innerText(),/2,[89]00/);
     await tap('#ef-clear');
     await p.unroute('**/energy-plan');
   }
   await ask('20 lights for 20 hours','Not quite enough for that');
   assert.match(await p.locator('.ef-answer').last().innerText(), /Short by · 1,000 Wh/);
   assert.equal(await p.locator(apply).count(),0);
   await balance('3,000');
   await tap('#ef-clear');
   console.log('PASS delayed replies, duplicate submission, manual edits/deletion, cancellation, injection and over-budget');
 }
 await p.setViewportSize({width,height:430}); await p.focus('#ef-input'); await p.fill('#ef-input','fan');
 await p.keyboard.press('Enter'); await p.waitForFunction(()=>!document.querySelector('#ef-send').disabled);
 await balance('3,000'); console.log('PASS',width);
 await p.close();
}
assert.deepEqual(errors,[]);
assert.ok(audits.every(a=>a.issues.length===0));
}finally{fs.writeFileSync(out+'/audit.json',JSON.stringify({errors,audits},null,2));await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
