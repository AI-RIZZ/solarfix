// Operational browser regression suite. From the project root, after building with
// SOLARFIX_AROUND_ME=true SOLARFIX_PHOTO_ANALYSIS=true, run node qa/flows.cjs.
// Requires chromium, playwright, axe-core, and the original uv environment.
// No AWS, caretaker, or forecast service is contacted. Data are synthetic.
'use strict';
const {chromium} = require('playwright');
const axe = require('axe-core');
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {setTimeout:sleep} = require('node:timers/promises');
const base = process.argv.includes('--baseline');
const repo = process.env.SOLARFIX_ROOT || path.resolve(__dirname,"..");
const root = base ? (process.env.BASELINE_ROOT || path.resolve(__dirname,'baseline/site')) : repo;
const out = process.env.FLOW_OUT || path.join(repo,'qa','runs',base ? 'baseline' : 'candidate');
fs.mkdirSync(out,{recursive:true});
const port = +(process.env.FLOW_PORT || 18765);
const origin = 'http://127.0.0.1:' + port;
const domain = 'https://synthetic.cloudfront.net';
const results = {mode:base?'baseline':'candidate', browser:'', evidence: [], checks: [], issues: [], console: [], api: [], axe: []};
const logFile = path.join(out,'results.json');
function write() {fs.writeFileSync(logFile,JSON.stringify(results,null,2)+'\n');}
const strings = lang => JSON.parse(fs.readFileSync(path.join(root,'web/content/i18n',lang+'.json'),'utf8'));
const en = strings('en'), ms = {...en,...strings('ms')}, iba = {...ms,...strings('iba')};
const demo = JSON.parse(fs.readFileSync(path.join(root,'web/content/demos.json'),'utf8'));
const contacts = JSON.parse(fs.readFileSync(path.join(root,'config/contacts.json'),'utf8'));
const check = (ok, description) => { assert.ok(ok, description); results.checks.push(description); };
const fixed = {status:'below_threshold', danger_reported:false};
const areaReply = {longhouse:null,district:{last_24h:fixed,last_7d:fixed}};
const weatherReply = {status:'complete',district:'Lubok Antu',days:['rain','storm','sun'].map((condition,i)=>({condition,date:'2026-12-'+(15+i)})),low_sun_days:2,tonight_limit_wh:1400,sources:['met','solar'],weather_evidence:'mock-evidence',past_sun:{low_days:3}};
const mockFailure = {status:'unavailable',language:'en',message_keys:['temporarily_unavailable'],missing_fields:[]};
const mockWeather = post => post.district_id ? weatherReply : post.place==='Pengkalan' ? {status:'confirm', districts:[{district_id:'Ds514',name:'Lubok Antu'}]} : post.place==='Nowhere' ? {status:'no_match'} : {status:'unavailable'};
let child, browser;
async function server(){
  const python = process.env.PYTHON || path.join(repo,'src/.venv/bin/python');
  child = spawn(python,['-B','-m','solarfix.local','--port',String(port)],{cwd:repo,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1',PYTHONPATH:path.join(repo,'src'),...(base?{LAMBDA_TASK_ROOT:root}:{})}});
  const chunks = [];
  child.stderr.on('data',data=>chunks.push(data.toString()));
  for(let i=0;i<100;i++){
    if(child.exitCode!==null) throw Error(chunks.join(''));
    const started=await fetch(origin).then(r=>r.ok).catch(()=>false);
    if(started)return;
    await sleep(100);
  }
  throw Error('Local preview did not start');
}
async function exercise(label,width,run,{cloud=false,sw=false,hash='#report',reduced=width<=390}={}){
  if(process.env.FLOW_ONLY&&!new RegExp(process.env.FLOW_ONLY).test(label))return;
  const height=width<768?844:width===768?1024:900;
  const c=await browser.newContext({viewport:{width,height},hasTouch:width<=768,isMobile:width<=768,reducedMotion:reduced?'reduce':'no-preference',serviceWorkers:sw?'allow':'block',permissions:['clipboard-read','clipboard-write']});
  const p=await c.newPage();
  p.setDefaultTimeout(7000);
  const requests=[], unexpected=[];
  p.setDefaultNavigationTimeout(12000);
  const start=results.checks.length;
  const address=cloud ? domain : origin;
  const L=sel=>p.locator(sel);
  const click=async sel=>{const node=L(sel);if(width<=768) await node.tap(); else await node.click();};
  const visible=sel=>L(sel).waitFor({state:'visible'});
  const hidden=sel=>L(sel).waitFor({state:'hidden'});
  const contains=async(sel,txt)=>{await p.waitForFunction(([s,t])=>document.querySelector(s)?.textContent.includes(t),[sel,txt]);};
  const form=async (id,lang='en')=>{
    const d=demo[id];
    await L('#location').fill(d.location);
    await L('#scope').selectOption(d.scope);
    await L('#symptoms').fill(d[lang][0]);
    await L('#weather_usage').fill(d[lang][1]);
  };
  const response=async (api,trigger)=>{
    const [res]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/'+api),trigger()]);
    return res.json();
  };
  const submit=()=>response('diagnose',()=>click('#submit-report'));
  const snap=async (name,{full=false,scan=false}={})=>{
    await p.evaluate(()=>document.fonts.ready);
    await p.waitForTimeout(reduced?35:420);
    const file=label+'-'+name+'-'+width+'.png';
    // Chromium paints fixed headers at the current scroll offset in full-page
    // captures. Put the document at its origin and restore the prior reading position.
    let previous;
    if(full) previous=await p.evaluate(async()=>{
      const y=scrollY;scrollTo({top:0,behavior:'instant'});
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return y;
    });
    await p.screenshot({path:path.join(out,file),fullPage:full,animations:'disabled'});
    if(full) await p.evaluate(y=>scrollTo({top:y,behavior:'instant'}),previous);
    const overflow=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    if(overflow>1) throw Error(file+' horizontal overflow '+overflow+'px');
    results.evidence.push(file);
    if(scan&&process.env.FLOW_AXE!=='0'){
      if(!await p.evaluate(()=>!!window.axe)) await p.evaluate(axe.source);
      const audit=await p.evaluate(async ()=>{
        const r=await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}, resultTypes:['violations']});
        return {passes:r.passes.length,incomplete:r.incomplete.length,violations:r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))}))};
      });
      results.axe.push({file,...audit});
    }
    write();
  };
  const ready=async()=>{await visible('#report-form');await visible('#results .empty-result');};
  const data=key=>p.evaluate(k=>localStorage.getItem(k),key);
  const waitForStorage=async(key,value)=>p.waitForFunction(([k,v])=>localStorage.getItem(k)===v,[key,value]);
  const params={p,c,L,click,visible,hidden,contains,form,response,submit,snap,ready,data,waitForStorage,requests};
  p.on('pageerror',err=>unexpected.push(err.message));
  p.on('console',m=>{if(m.type()==='error'||m.type()==='warning')results.console.push({label,type:m.type(),message:m.text().slice(0,220)});});
  p.on('request',req=>{
    const u=new URL(req.url());
    if(!['http:','https:'].includes(u.protocol))return;
    if(u.origin!==address)unexpected.push('Unexpected origin '+u.origin);
    if(req.method()==='POST'||u.pathname==='/area'){
      const data=req.postDataJSON()||{};
      requests.push({path:u.pathname,query:u.search,body:data});
      results.api.push({label,path:u.pathname,method:req.method(),fields:Object.keys(data).sort(),mode:cloud||!['/chat','/diagnose'].includes(u.pathname)?'mock':'local or intentional failure'});
    }
  });
  p.on('response',res=>{const u=new URL(res.url());if(res.status()>=400&&!['/diagnose','/chat','/area','/forecast'].includes(u.pathname))unexpected.push('HTTP '+res.status()+' '+u.pathname);});
  if(sw) await c.route(url=>url.origin!==origin && ['http:','https:'].includes(url.protocol),route=>route.abort());
  if(!sw) await c.route('**/*',async route=>{
    const req=route.request(), u=new URL(req.url());
    if(!['http:','https:'].includes(u.protocol))return route.continue();
    if(u.origin!==address)return route.abort();
    if(u.pathname==='/forecast')return route.fulfill({json:mockWeather(req.postDataJSON())});
    if(u.pathname==='/longhouse-code')return route.fulfill({json:{status:'exact',code:'DEMO-LH1',name:'Demo Longhouse 1',district:'Ds514'}});
    if(u.pathname==='/area')return route.fulfill({json:areaReply});
    if(u.pathname==='/area/report')return route.fulfill({json:{status:'ok'}});
    if(u.pathname==='/photo-check')return route.fulfill({json:{observations:['Fixture photo detail'],components:['Fixture panel']}});
    if(cloud){
      if(req.method()==='POST')return route.fulfill({json:{...mockFailure,message_keys:['temporarily_unavailable']}});
      // Forward assets only to the local fixture, never to a cloud network.
      const asset=await c.request.get(origin+u.pathname);
      return route.fulfill({response:asset});
    }
    return route.continue();
  });
  try{
    await p.goto(address+'/'+hash,{waitUntil:'load'});
    if(hash==='#report')await ready();
    await run(params);
    assert.deepEqual(unexpected,[]);
    console.log('PASS',label,results.checks.length-start+' assertions');
  }catch(e){
    results.issues.push({label,error:e.stack.slice(0,1500),unexpected});
    console.log('FAIL',label,e.message.slice(0,480));
    await p.screenshot({path:path.join(out,'failed-'+label+'.png'),fullPage:true,animations:'disabled'}).catch(()=>{});
  }finally{await c.close();write();}
}
async function main(){
  await server();
  browser=await chromium.launch({executablePath:process.env.CHROMIUM||chromium.executablePath(),args:['--no-sandbox','--disable-dev-shm-usage']});
  results.browser=browser.version();
  await exercise('assessment',1440,async({p,L,click,visible,hidden,contains,response,submit,snap,requests})=>{
    check(await L('#message').isDisabled(),'Chat disabled before a case');
    const bad=await submit();
    await visible('#scope-error');
    check(bad.status==='needs_input'&&['scope','symptoms','weather_usage'].every(k=>bad.missing_fields.includes(k)),'Empty report rejects all three required fields');
    check(await p.evaluate(()=>document.activeElement.id)==='scope','Validation focuses first missing input');
    await L('#scope').selectOption('other');
    await visible('#scope_detail');
    await submit();
    await visible('#scope_detail-error');
    check(await L('#scope_detail').getAttribute('aria-invalid')==='true','Other scope requires detail and marks invalid');
    await snap('validation',{full:true,scan:true});
    await click('#reset');
    await hidden('#scope-detail-field');
    await click('[data-demo=rain]');
    check(await L('#symptoms').inputValue()===demo.rain.en[0],'Rain example populates localized text');
    const rain=await submit();
    await visible('#results .outcome-b');
    const req=requests.filter(r=>r.path==='/diagnose').at(-1).body;
    check(req.demo_id==='rainy_days'&&req.assessment_version===2&&req.language==='en'&&req.request_id.length===36&&!!req.device_nonce&&req.weather_usage===demo.rain.en[1],'Assessment v2 payload and demo identification');
    check(rain.diagnosis?.outcome==='B'&&rain.energy_check.total_wh===1630&&rain.energy_check.percentage===54.3,'Local fixture returns B, 1,630 Wh and 54.3%');
    check(await p.evaluate(()=>document.activeElement.id)==='assessment-title','Result receives keyboard focus');
    await click('[data-disclosure=energy] summary');
    await contains('#results .result-table','1,630 Wh');
    check((await L('#results .result-table tbody tr').count())===3,'Energy disclosure shows three rows from response');
    await snap('energy',{full:true,scan:true});
    const msg='How much energy was used?';
    await L('#message').fill(msg);
    const chat=await response('chat',()=>L('#message').press('Enter'));
    await visible('#chat-log .assistant');
    check(chat.chat_reply?.includes('1,630')&&requests.find(r=>r.path==='/chat').body.case_token===rain.case_token,'Local chat uses case token and returns the same energy total');
    await snap('chat');
    await click('#share-report');
    await contains('#share-status',en.share_copied);
    check((await p.evaluate(()=>navigator.clipboard.readText())).includes(demo.rain.location),'Clipboard action copies current report');
    await p.reload();
    await visible('#results .empty-result');
    check(await L('#message').isEnabled(),'Session token restores chat after reload');
    await click('#reset');
    check(await L('#message').isDisabled()&&await L('#symptoms').inputValue()==='','Reset clears report and session');
  });
  await exercise('languages',320,async({p,L,click,visible,contains,submit,snap,ready,waitForStorage,requests})=>{
    await click('[data-demo=rain]');
    for(const [lang,copy] of [['ms',ms],['iba',iba],['en',en]]){
      await L('#language').selectOption(lang);
      await waitForStorage('solarfix.language',lang);
      check(await L('html').getAttribute('lang')===lang&&await L('#report-panel [data-text=form_title]').textContent()===copy.form_title&&await L('#symptoms').inputValue()===demo.rain[lang][0],lang+' form and example translation');
      const rain=await submit();
      await contains('#results',copy.low_sun);
      check(rain.language===lang&&rain.energy_check?.total_wh===1630,lang+' rain assessment retained');
      await click('[data-disclosure=energy] summary');
      await snap(lang+'-rain',{full:true,scan:lang==='iba'});
      await click('[data-demo=sparks]');
      const sparks=await submit();
      await contains('#results .urgent-action',copy.safety_keep_away);
      check(sparks.status==='safety'&&requests.filter(r=>r.path==='/diagnose').at(-1).body.language===lang,lang+' sparks returns fixed local safety copy');
      await snap(lang+'-urgent',{full:true,scan:lang==='ms'});
      await p.reload();
      await ready();
      check(await L('#language').inputValue()===lang,lang+' preference persists on refresh');
      await click('[data-demo=rain]');
    }
  });
  await exercise('danger',390,async({p,L,click,visible,hidden,contains,submit,snap,waitForStorage})=>{
    await click('#caretaker-settings');
    await visible('#caretaker-dialog');
    await L('#caretaker-phone').fill('123');
    await click('#caretaker-form [type=submit]');
    await contains('#caretaker-phone-error',en.caretaker_invalid);
    check(await p.evaluate(()=>document.activeElement.id)==='caretaker-phone','Caretaker rejects invalid number and restores field focus');
    await snap('invalid-contact',{scan:true});
    await L('#caretaker-phone').fill('+1 (202) 555-0100');
    await click('#caretaker-form [type=submit]');
    await waitForStorage('solarfix.caretaker','+12025550100');
    await p.reload();await visible('#results .empty-result');
    if(!base){
      await click('.safety-link');
      await visible('#safety-phone');
      check(await L('#safety-phone').getAttribute('href')==='tel:+12025550100'&&await L('#safety a[href="tel:999"]').isVisible(),'Safety view reuses saved contact and offers fixed emergency link');
      await click('#safety-settings');
      await visible('#caretaker-dialog');
      await p.keyboard.press('Escape');
      await hidden('#caretaker-dialog');
      await snap('safety-contact',{scan:true});
      await click('#safety .safe-links a.pill[href="#report"]');
      await visible('#report-form');
    }
    await click('#caretaker-settings');
    check((await L('#caretaker-phone').inputValue())==='+12025550100','Synthetic caretaker number normalized and retained on device');
    await p.keyboard.press('Escape');
    await hidden('#caretaker-dialog');
    check(await p.evaluate(()=>document.activeElement.id)==='caretaker-settings','Dialog Escape restores opener focus');
    await click('[data-demo=sparks]');
    let release; const gate=new Promise(r=>release=r);
    await p.route('**/diagnose',async r=>{await gate;await r.continue();},{times:1});
    const report=submit();
    try{
      await visible('.urgent-action');
      check(await L('#submit-report').isDisabled()&&(await L('.urgent-action').innerText()).includes('999')&&await L('#results > :first-child').evaluate(n=>n.classList.contains('urgent-action')),'Sparks immediately renders fixed emergency copy before server reply');
      await snap('while-pending',{scan:true});
    }finally{release();}
    const value=await report;
    await p.waitForFunction(()=>!document.querySelector('#submit-report').disabled);
    check(value.status==='safety'&&value.technician_report?.priority==='high'&&value.diagnosis?.outcome==='C','Sparks response remains C and high priority');
    await click('[data-disclosure=technician] summary');
    check(await L('.high-priority').innerText()===en.high,'High priority visible in prepared report');
    const refs=await L('#caretaker-actions a').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));
    check(refs.some(v=>v.startsWith('sms:+12025550100?body='))&&refs.includes('tel:+12025550100')&&refs.some(v=>v.startsWith('https://wa.me/12025550100?text=')),'Caretaker SMS, telephone and WhatsApp links generated without opening them');
    check(await L('.prepared-official .seb-call').getAttribute('href')==='tel:'+contacts.seb_hotline_tel,'Official hotline comes from unchanged contacts');
    await snap('report',{full:true,scan:true});
    await click('#caretaker-actions button.text-button');
    await click('#remove-caretaker');
    await waitForStorage('solarfix.caretaker',null);
    check(await L('#caretaker-actions a').count()===0,'Removing caretaker clears links');
  });
  await exercise('retry',768,async({p,L,click,visible,hidden,contains,snap,response,requests})=>{
    await click('[data-demo=rain]');
    let release;const gate=new Promise(r=>release=r);
    await p.route('**/diagnose',async r=>{await gate;await r.fulfill({status:503,json:mockFailure});},{times:1});
    await click('#submit-report');
    try{
      await visible('.result-skeleton');
      await p.waitForFunction(()=>document.querySelector('#submit-report').disabled);
      await p.evaluate(()=>document.querySelector('#report-form').requestSubmit());
      await p.waitForTimeout(100);
      check(await L('#results').getAttribute('aria-busy')==='true'&&requests.filter(r=>r.path==='/diagnose').length===1,'Pending skeleton and request guard prevent duplicate submission');
      await snap('pending',{full:true,scan:true});
    }finally{release();}
    await visible('#retry-report');
    await hidden('.result-skeleton');
    check((await L('#results').innerText()).includes(en.server_error)&&await L('#symptoms').inputValue()===demo.rain.en[0],'503 shows error and retains report inputs');
    await snap('failure',{full:true,scan:true});
    const success=await response('diagnose',()=>click('#retry-report'));
    await visible('#results .outcome-b');
    const attempts=requests.filter(r=>r.path==='/diagnose');
    check(success.status==='complete'&&attempts.length===2&&attempts[0].body.request_id===attempts[1].body.request_id,'Retry preserves request identity and returns actual local success');
    await hidden('#retry-report');
    await snap('success',{full:true});
    await click('[data-demo=sparks]');
    await p.route('**/diagnose',r=>r.fulfill({status:200,contentType:'text/plain',body:'broken'}),{times:1});
    await click('#submit-report');
    await visible('#retry-report');
    check((await L('.urgent-action').innerText()).includes('999'),'Malformed backend response cannot hide immediate safety guidance');
  });
  await exercise('clarify',390,async({p,L,click,visible,contains,form,response,submit,snap,requests})=>{
    await form('unclear');
    let reply=await submit();
    check(reply.status==='needs_info'&&reply.questions.length>0,'Unclear fixture requests follow-up information');
    await L('#clarification input').first().waitFor({state:'visible'});
    check(await L('#message').isDisabled(),'Free-form chat disabled during clarification');
    await snap('questions',{full:true,scan:true});
    let steps=0;
    while(reply.status==='needs_info'&&steps++<3){
      const controls=L('#clarification .assessment-controls');
      const questions=reply.questions;
      for(let i=0;i<questions.length;i++){
        const chip=controls.nth(i).locator('button').first();
        if(await chip.count()) await chip.tap();
        else await L('#clarification input').nth(i).fill('TV and one fan');
      }
      reply=await response('chat',()=>click('#clarification form > button'));
      const answer=requests.filter(r=>r.path==='/chat').at(-1).body;
      check(answer.answers.length===questions.length&&answer.answers.every((a,i)=>a.id===questions[i].id&&a.text),'Clarification answers retain server IDs, round '+steps);
    }
    check(reply.status==='complete'&&reply.diagnosis?.outcome==='C','Clarification completes as uncertain case for technician');
    await visible('#results .outcome');
    await snap('technician',{full:true});
    await L('#message').fill('There is smoke');
    const hazard=await response('chat',()=>click('#send-chat'));
    await contains('.urgent-action','999');
    check(hazard.status==='safety'&&(await L('#results .urgent-action').innerText()).includes(en.safety_keep_away),'Chat hazard escalates to fixed safety guidance');
    const alertBox=await L('#results .urgent-action').boundingBox();
    results.chatHazardY=alertBox.y;
    if(!base)check(alertBox.y>=0&&alertBox.y+alertBox.height<p.viewportSize().height,'Chat safety guidance is in the phone viewport after escalation');
    await snap('chat-urgent-viewport');
    await snap('chat-urgent',{full:true,scan:true});
  });
  await exercise('photo',1024,async({p,L,click,hidden,visible,contains,form,response,submit,snap,requests})=>{
    await visible('#photo-field');
    await L('#photo').setInputFiles({name:'broken.png',mimeType:'image/png',buffer:Buffer.from('bad')});
    await contains('#photo-status',en.photo_error);
    check(await L('#submit-report').isEnabled(),'Invalid attachment reports error without disabling the form');
    const attach=async()=>{
      const url=await p.evaluate(()=>{const c=document.createElement('canvas');c.width=1500;c.height=900;const ctx=c.getContext('2d');ctx.fillStyle='#1b4538';ctx.fillRect(0,0,c.width,c.height);return c.toDataURL('image/png').split(',')[1];});
      await L('#photo').setInputFiles({name:'synthetic.png',mimeType:'image/png',buffer:Buffer.from(url,'base64')});
      await contains('#photo-status',en.photo_ready);
    };
    await attach();
    await click('#remove-photo');
    check(await L('#photo').inputValue()===''&&await L('#remove-photo').isHidden(),'Removing attachment clears input');
    await form('allowance');
    await attach();
    await p.route('**/diagnose',r=>r.fulfill({status:503,json:mockFailure}),{times:1});
    await submit();
    await visible('#retry-text-only');
    const photo=requests.filter(r=>r.path==='/diagnose').at(-1).body.photo;
    check(photo.mime_type==='image/jpeg'&&Buffer.from(photo.data,'base64').byteLength<200000,'Uploaded PNG resized and encoded as JPEG under 200 kB');
    await snap('failed-upload',{full:true,scan:true});
    const fallback=await response('diagnose',()=>click('#retry-text-only'));
    await contains('#results',en.photo_weak_signal);
    check(!requests.filter(r=>r.path==='/diagnose').at(-1).body.photo&&fallback.energy_check?.total_wh===3700&&fallback.energy_check?.over_allowance,'Text-only retry omits attachment and keeps 3,700 Wh over-budget result');
    await click('[data-disclosure=energy] summary');
    await visible('#results .over-allowance');
    await snap('allowance',{full:true});
    await click('#reset');
    await form('sparks');
    await attach();
    const hazard=await submit();
    await contains('#results','Fixture photo detail');
    const follow=requests.find(r=>r.path==='/photo-check');
    check(!requests.filter(r=>r.path==='/diagnose').at(-1).body.photo&&follow.body.case_token===hazard.case_token&&follow.body.photo.mime_type==='image/jpeg','Urgent assessment excludes image and separate mocked photo-check uses returned token');
    await click('[data-disclosure=technician] summary');
    check((await L('.report-list').innerText()).includes('Fixture photo detail'),'Mock photo finding appears in prepared report while safety remains first');
    await snap('urgent-review',{full:true,scan:true});
  });
  await exercise('area',390,async({p,c,L,click,visible,hidden,contains,form,submit,snap,data,waitForStorage,requests})=>{
    await visible('#app-tabs');
    await L('#report-tab').press('ArrowRight');
    await visible('#area-setup');
    check(p.url().endsWith('#around-me')&&await L('#around-tab').getAttribute('aria-selected')==='true','Keyboard arrows select Around me route');
    await snap('setup',{full:true,scan:true});
    await click('#area-demo');
    await visible('.area-danger');
    check(await L('.area-demo-banner').count()===3&&await L('#area-cards').textContent().then(t=>t.includes('7 homes')),'Around me flags all three simulated cards including danger');
    await click('#area-period label:last-of-type');
    await contains('#area-cards','14 homes');
    check((await L('#area-cards').innerText()).includes('7 days'),'Seven-day filter changes report period');
    await snap('week',{full:true,scan:true});
    await click('#area-demo');
    await L('#area-code').fill('12345678');
    await click('#area-code-form button');
    await contains('#area-setup-status',en.area_invalid_code);
    check(!requests.some(r=>r.path==='/longhouse-code'),'Invalid numeric code is rejected locally');
    await L('#area-code').fill('Ds514');
    await click('#area-code-form button');
    await contains('#area-setup-status','Lubok Antu');
    await contains('#area-cards',en.area_few);
    check(JSON.parse(await data('solarfix.area')).district==='Ds514','District code routes to district, suppresses sparse counts');
    await visible('#area-weather');
    await snap('sparse',{full:true});
    await click('#area-forget');
    await L('#area-district').selectOption('Ds504');
    await click('#area-district-form button');
    await contains('#area-selected','Kuching');
    check(JSON.parse(await data('solarfix.area')).district==='Ds504','District picker persists new selection');
    await click('#report-tab');
    await visible('#area-opt-in');
    check(!await L('#area-opt-in').isChecked(),'Area reporting remains opt-in');
    await click('#area-consent summary');
    await contains('#area-consent',en.area_privacy);
    await click('#area-opt-in');
    await waitForStorage('solarfix.area-opt-in','yes');
    await form('allowance');
    await submit();
    const selection=requests.find(r=>r.path==='/diagnose').body.area;
    check(selection.share===true&&selection.district==='Ds504'&&!selection.cell,'Opt-in report carries selected district without coordinates');
    await p.reload();
    await visible('#area-opt-in');
    check(await L('#area-opt-in').isChecked(),'Opt-in preference survives reload');
    await click('#area-opt-in');
    await waitForStorage('solarfix.area-opt-in','no');
    await click('#around-tab');
    await contains('#area-selected','Kuching');
    await click('#area-selected .text-button');
    await click('#area-forget');
    check(JSON.stringify(JSON.parse(await data('solarfix.area')))==='{}','Area reset clears saved selection');
    await c.grantPermissions(['geolocation'],{origin});
    await c.setGeolocation({latitude:1.274512,longitude:111.830419});
    await click('#area-gps');
    await contains('#area-selected',en.area_cell_saved);
    const stored=JSON.parse(await data('solarfix.area'));
    check(stored.cell.value==='1.27_111.83'&&!JSON.stringify(stored).includes('111.8304'),'GPS simulation persists only a coarse cell');
    await c.setOffline(true);
    await contains('#area-status',en.area_unavailable);
    await snap('offline',{full:true});
    await c.setOffline(false);
    await hidden('#area-status');
    await L('#around-tab').press('Home');
    await visible('#report-form');
    check(p.url().endsWith('#report'),'Home key restores report route');
  });
  await exercise('link',768,async({p,L,click,visible,hidden,contains,snap,requests,data})=>{
    await visible('#area-confirm');
    check(await data('solarfix.area')===null&&requests.find(r=>r.path==='/longhouse-code')?.body.code==='DEMO-LH1','Incoming link asks for confirmation before saving');
    await snap('confirm',{full:true,scan:true});
    await click('#area-confirm button:first-child');
    await contains('#area-selected','Demo Longhouse 1');
    check(p.url().endsWith('#around-me')&&JSON.parse(await data('solarfix.area')).house.code==='DEMO-LH1','Approval strips query and saves matched house');
    await click('#area-selected .demo-button');
    await visible('#area-share-qr svg');
    check(await L('#area-print').isEnabled()&&(await L('#area-share-url').inputValue()).endsWith('#around-me?lh=DEMO-LH1'),'QR is generated locally and share URL is correct');
    await snap('qr',{scan:true});
    await click('#area-copy');
    await contains('#area-copy-status',en.area_copied);
    check(await p.evaluate(()=>navigator.clipboard.readText())===await L('#area-share-url').inputValue(),'QR link copies to clipboard');
    await p.keyboard.press('Escape');
    await hidden('#area-share-dialog');
    await p.reload();
    await contains('#area-selected','Demo Longhouse 1');
    check(await L('#area-confirm').isHidden(),'Saved longhouse and direct route survive reload');
    await click('#report-tab');
    await p.goBack();
    await visible('#around-panel');
    check(await L('#report-panel').isHidden(),'Browser Back restores Around me');
  },{hash:'#around-me?lh=DEMO-LH1'});
  await exercise('forecast',390,async({p,c,L,click,visible,hidden,contains,snap,requests,form,submit,data})=>{
    await visible('#forecast');
    await click('#forecast summary');
    await L('#forecast-place').fill('Nowhere');
    await L('#forecast-place').press('Enter');
    await contains('#forecast-result',en.forecast_no_match);
    check(requests.at(-1).body.place==='Nowhere','Unknown place uses place payload, explains no match');
    await L('#forecast-place').fill('Unavailable');
    await click('#forecast-search');
    await contains('#forecast-result',en.forecast_unavailable);
    await snap('failure',{full:true});
    await L('#forecast-place').fill('Pengkalan');
    await click('#forecast-search');
    await visible('.forecast-options button');
    await click('.forecast-options button');
    await visible('.forecast-days');
    check(requests.at(-1).body.district_id==='Ds514'&&await L('.forecast-days li').count()===3&&(await L('#forecast-result').innerText()).includes('1,400 Wh'),'Confirmation selects district and displays three forecast days plus evening guidance');
    check(!JSON.parse(await data('solarfix.forecast-summary')).response.weather_evidence,'Cached forecast excludes weather evidence');
    await snap('district',{full:true,scan:true});
    await form('allowance');
    await submit();
    const payload=requests.filter(r=>r.path==='/diagnose').at(-1).body;
    check(payload.weather_evidence==='mock-evidence','Matching place carries forecast evidence into assessment');
    await click('[data-demo=rain]');await hidden('#forecast');
    await click('#reset');await visible('#forecast');
    await L('#location').fill('Batang Ai');await L('#location').blur();
    await visible('.forecast-days');
    check(requests.filter(r=>r.path==='/forecast'&&r.body.district_id==='Ds514').length===1,'District alias uses prior snapshot and demo hides forecast');
    await c.setOffline(true);
    await contains('#forecast-result','As of');
    await snap('offline',{full:true,scan:true});
    check((await L('#forecast-result').innerText()).includes(en.forecast_guide),'Offline weather retains dated snapshot and battery disclaimer');
    await c.setOffline(false);
  },{cloud:true});
  await exercise('recovery',1024,async({p,L,click,visible,hidden,contains,form,submit,snap,requests})=>{
    await form('allowance');
    await L('#symptoms').fill('My name is Test User');
    const denied=await submit();
    await contains('#results',en.remove_identifying_details);
    check(denied.status==='privacy_review'&&await L('#message').isDisabled(),'Protected privacy rules reject explicitly identifying reports');
    await click('[data-demo=rain]');
    await submit();await visible('#results .outcome-b');
    await p.route('**/chat',r=>r.fulfill({status:200,json:{...mockFailure,status:'expired',message_keys:['case_expired']}}),{times:1});
    await L('#message').fill('Can I see my case?');await click('#send-chat');
    await contains('#chat-log',en.case_expired);
    check(await L('#message').isDisabled()&&await p.evaluate(()=>sessionStorage.getItem('solarfix.case')==='null'),'Mock expired case clears token and disables additional chat');
    await click('#reset');
    await click('#around-tab');await visible('#area-setup');
    await p.route('**/area?*',r=>r.fulfill({status:503,json:{status:'unavailable'}}),{times:1});
    await L('#area-district').selectOption('Ds514');await click('#area-district-form button');
    await contains('#area-status',en.area_unavailable);
    check(await L('#area-selected').isVisible()&&await L('#area-cards .area-summary').count()===0,'Area service failure preserves selection without false counts');
    await snap('area-unavailable',{full:true,scan:true});
    await click('#report-tab');await click('#around-tab');
    await contains('#area-cards',en.area_few);
    check(await L('#area-status').isHidden(),'Reopening area after transient error refreshes the summary');
  });
  await exercise('sharing',1440,async({p,L,click,visible,contains,form,response,requests,snap})=>{
    await click('#around-tab');await visible('#area-setup');
    await L('#area-district').selectOption('Ds514');await click('#area-district-form button');
    await contains('#area-selected','Lubok Antu');
    await click('#report-tab');
    for(const share of [false,true]){
      if(share)await click('#area-opt-in');
      await form('allowance');
      await p.route('**/diagnose',async route=>{
        const fixture=await route.fetch();
        const result=await fixture.json();
        await route.fulfill({json:{...result,area_grant:'simulated-grant'}});
      },{times:1});
      const published=await response('area/report',()=>click('#submit-report'));
      const payload=requests.filter(r=>r.path==='/area/report').at(-1).body;
      check(published.status==='ok'&&payload.share===share&&payload.explain===true&&payload.grant==='simulated-grant'&&Object.keys(payload).sort().join(',')==='device_nonce,explain,grant,share','Mock area publication passes only scoped grant fields and honors share='+share);
      await click('#reset');
    }
    const sent=requests.filter(r=>r.path==='/area/report').length;
    await click('[data-demo=rain]');await click('#submit-report');await visible('#results .outcome-b');await p.waitForTimeout(150);
    check(requests.filter(r=>r.path==='/area/report').length===sent,'Explicit examples do not publish to area summaries');
  });
  await exercise('offline',390,async({p,c,L,click,visible,hidden,contains,form,snap,ready,requests})=>{
    await p.waitForFunction(()=>!!navigator.serviceWorker?.controller,null,{timeout:12000});
    const cached=await p.evaluate(async()=>{const names=await caches.keys(), shell=names.find(n=>n.startsWith('solarfix-shell-'));return(await (await caches.open(shell)).keys()).map(r=>new URL(r.url).pathname);});
    check(cached.some(x=>x.endsWith('/app.js'))&&cached.some(x=>x.endsWith('/content/safety.json'))&&!cached.some(x=>x.endsWith('/diagnose')||x.endsWith('/chat')),'Actual worker caches versioned shell and safety text without assessment endpoints');
    await c.setOffline(true);
    await visible('#offline-banner');
    await new Promise(done=>{child.once('exit',done);child.kill()});
    // Headless Chromium may reset navigator.onLine to true when a worker
    // serves a reload. Keep its network indicator offline while the fixture
    // process is physically stopped. Restore native online events before replay.
    await p.addInitScript(()=>{Object.defineProperty(navigator,'onLine',{configurable:true,value:false});});
    const res=await p.reload();
    await ready();
    check(res.fromServiceWorker()&&await L('#offline-banner').isVisible()&&await L('#message').isDisabled(),'Offline reload boots from actual service worker, shows offline state and blocks chat');
    if(!base){
      await click('.safety-link');await visible('#safety');
      check((await L('#safety').innerText()).includes(en.fire_call_999),'Direct safety view is available without a network');
      await click('#safety .safe-links a.pill[href="#report"]');await visible('#report-form');
    }
    await visible('#offline-estimate');
    const panel=L('#offline-estimate');
    const chooser=panel.locator('select').first();
    await chooser.selectOption('freezer');
    await panel.locator('button.demo-button').first().tap();
    await contains('#offline-estimate','960 Wh');
    check((await panel.innerText()).includes('32.0%'),'Offline freezer duty cycle produces 960 Wh, 32.0%');
    await chooser.selectOption('kettle');
    const numbers=panel.locator('input[type=number]');
    await numbers.last().fill('25');
    check(!await numbers.last().evaluate(i=>i.validity.valid),'Offline estimate rejects more than 24 hours of use');
    await numbers.last().fill('2');
    await panel.locator('button.demo-button').first().tap();
    await contains('#offline-estimate','3,960 Wh');
    check((await panel.innerText()).includes('132.0%')&&(await panel.innerText()).includes(en.over_allowance),'Over-allowance total and warning stay correct offline');
    await snap('estimate',{full:true,scan:true});
    await form('allowance');
    await click('#submit-report');
    await visible('#queue-notice');
    const readQueue=()=>p.evaluate(async()=>{
      const req=indexedDB.open('solarfix-offline');
      const db=await new Promise((resolve,reject)=>{req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);});
      const rows=db.transaction('reports').objectStore('reports').getAll();
      return new Promise((resolve,reject)=>{rows.onsuccess=()=>resolve(rows.result);rows.onerror=()=>reject(rows.error);});
    });
    const saved=await readQueue();
    check(saved.length===1&&saved[0].symptoms===demo.allowance.en[0]&&!('location' in saved[0])&&!('photo' in saved[0])&&!requests.some(r=>r.path==='/diagnose'),'Queued report stored without location or photo, no network diagnosis while offline');
    await snap('queued',{full:true});
    await p.reload();
    await ready();await visible('#queue-notice');
    check((await readQueue()).length===1,'IndexedDB queue survives offline reload');
    await click('[data-demo=sparks]');
    await click('#submit-report');
    await contains('.urgent-action','999');
    check(await L('#offline-estimate').isHidden()&&(await readQueue()).length===1,'Offline sparks shows safety first and does not enqueue demo');
    await snap('safety',{full:true,scan:true});
    await click('#reset');
    await server();await c.setOffline(false);await c.setOffline(true);await p.evaluate(()=>{delete navigator.onLine});
    const [reply]=await Promise.all([p.waitForResponse(r=>r.url().endsWith('/diagnose')),c.setOffline(false)]);
    await hidden('#queue-notice');
    await visible('#results .outcome-b');
    const replay=requests.find(r=>r.path==='/diagnose').body;
    check(replay.request_id===saved[0].id&&replay.offline_replay&&replay.slow_network&&!replay.location&&!replay.photo,'Reconnect replays original request ID once with slow-network flag and no village or image');
    check((await reply.json()).energy_check?.total_wh===3700&&(await readQueue()).length===0&&requests.filter(r=>r.path==='/diagnose').length===1,'Successful fixture reply drains queue exactly once');
    await snap('reconnected',{full:true,scan:true});
  },{sw:true});
}
main().catch(err=>{results.issues.push({label:'harness',error:err.stack});console.error(err);}).finally(async()=>{
  if(browser)await browser.close();
  if(child)child.kill();
  write();
  console.log('Checks:',results.checks.length,'screens:',results.evidence.length,'failures:',results.issues.length,'axe states:',results.axe.length,'axe violations:',results.axe.reduce((n,r)=>n+r.violations.length,0));
  if(results.issues.length)process.exitCode=1;
});
