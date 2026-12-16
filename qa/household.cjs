// Use the same isolated Playwright and axe-core installation as journeys.cjs.
// Start the fixture preview, then run node qa/household.cjs.
const { chromium } = require('playwright');
const axe = require('axe-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const defaults = require('../config/appliance_defaults.json');
const ids = Object.keys(defaults);
const out = process.env.FLOW_OUT || __dirname + '/runs/household';
const url = (process.env.PREVIEW || 'http://127.0.0.1:8765/') + '#energy';
assert.ok(['127.0.0.1','localhost'].includes(new URL(url).hostname));
fs.mkdirSync(out, {recursive:true});
const errors = [], audits = [];
const pick = id => '[data-appliance="'+id+'"]';
const slot = id => '[data-device="'+id+'"]';
const fmt = n => n.toLocaleString('en-MY');

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM || chromium.executablePath(),args:['--no-sandbox']});
  try {
    const p = await browser.newPage({viewport:{width:320,height:844},hasTouch:true,reducedMotion:'reduce'});
    p.setDefaultTimeout(5000);
    p.on('requestfailed',r=>console.log('request failed',r.url(),r.failure()));
    p.on('pageerror',e=>errors.push(e.message));
    p.on('console',m=>{ if(m.type()==='error') errors.push(m.text()); });
    p.on('dialog',d=>d.accept());
    const tap = async selector => {
      if ((selector.startsWith('[data-appliance') || selector.startsWith('.plan-add')) && !await p.isVisible('#plan-catalogue')) await p.tap('#plan-open');
      await p.tap(selector);
    };
    const total = async (wh) => {
      assert.equal(await p.innerText('#plan-total'),fmt(wh)+' Wh of 3,000 Wh');
      assert.equal(await p.innerText('#plan-value'),fmt(Math.round(wh / 3) / 10)+'%');
      assert.equal(await p.innerText('#plan-balance'),wh===3000?'At the daily allowance':
        fmt(Math.abs(wh-3000))+' Wh '+(wh>3000?'over':'left'));
      assert.equal(await p.locator('.plan-above').count(),Number(wh>3000));
    };
    const save = async (qty,watts,hours) => {
      for (const [field,val] of Object.entries({qty,watts,hours})) {
        if (val!==undefined) await p.fill('#plan-'+field,String(val));
      }
      await tap('.plan-submit');
      assert.equal(await p.isVisible('#plan-editor'),false);
      if(await p.isVisible('#plan-catalogue')) await tap('#plan-done');
    };
    const audit = async name => {
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,name);
      const issues = await p.evaluate(async source=>{
        if (!window.axe) window.eval(source);
        return (await axe.run()).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]);
      },axe.source);
      audits.push({name,issues});
      fs.writeFileSync(out+'/audits.json',JSON.stringify(audits,null,2));
      if(issues.length) console.log(name,JSON.stringify(issues));
    };
    const shot = async name => {
      await p.evaluate(()=>scrollTo(0,0));
      await p.screenshot({path:out+'/'+name+'.png'});
      await audit(name);
    };
    await p.goto(url);
    await p.waitForSelector('.plan-pick',{state:'attached'});
    assert.equal(ids.length,10);
    await total(0);
    await audit('empty');
    for (const id of ids) {
      await tap(pick(id));
      await save(1,100,2);
      const duty = defaults[id].duty_cycle || 1;
      await total(200*duty);
      assert.equal(await p.locator('.room-object:enabled').count(),1);
      assert.equal(await p.innerText(slot(id)+' .room-quantity'),'');
      await tap(slot(id));
      assert.equal(await p.inputValue('#plan-watts'),'100');
      await save(3,125,4);
      const used = 1500*duty;
      await total(used);
      assert.equal(await p.innerText(slot(id)+' .room-quantity'),'×3');
      assert.equal(await p.innerText(pick(id)+' b'),'×3');
      assert.equal(await p.innerText(pick(id)+' small'),'125 W');
      assert.equal(await p.innerText('.plan-amount strong'),fmt(used)+' Wh');
      assert.equal(await p.innerText('.plan-amount span'),used/30+'%');
      const arc = await p.evaluate(()=>[...document.querySelectorAll('#plan-segments circle')].filter(a=>parseFloat(a.getAttribute('stroke-dasharray'))>0).map(a=>[a.getAttribute('stroke'),parseFloat(a.getAttribute('stroke-dasharray'))]));
      assert.equal(arc.length,1);
      assert.equal(arc[0][1],used/30);
      assert.equal(await p.evaluate(c=>{const el=document.querySelector('.plan-track div');const probe=document.createElement('i');probe.style.color=c;return probe.style.color===el.style.backgroundColor;},arc[0][0]),true);
      await tap(pick(id));
      await save(1);
      assert.equal(await p.innerText(slot(id)+' .room-quantity'),'');
      await tap('#plan-rows li .plan-tool:last-of-type');
      await total(0);
      assert.equal(await p.locator('.room-object:enabled').count(),0);
      console.log('PASS individual',id);
    }
    await tap(pick('fan'));
    for (const [field,value] of [['qty','0'],['qty','1.5'],['qty','1001'],['watts','100001'],['hours','25']]) {
      const s='#plan-'+field;
      await p.fill(s,value);
      await tap('.plan-submit');
      assert.ok(await p.isVisible(s+'-error'));
      await p.fill(s,'1');
    }
    await save(1,0,0);
    await total(0);
    await tap(slot('fan'));
    await save(2,750,2);
    await total(3000);
    await shot('exact');
    await tap(pick('fan')+' + .plan-add');
    await save(3,5,1);
    await total(3015);
    assert.equal(await p.innerText(slot('fan')+' span'),'×5');
    assert.equal(await p.innerText(pick('fan')+' small'),'5–750 W');
    await tap(slot('fan'));
    await p.selectOption('#plan-entry','1');
    assert.equal(await p.inputValue('#plan-watts'),'5');
    await audit('choose-duplicate');
    await save(1,40,.5);
    await total(3020);
    await tap('#plan-rows li:last-child .plan-tool:last-of-type');
    await total(3000);
    await tap('#plan-reset');
    console.log('PASS invalid inputs, zero, exact, excess, duplicate edits');
    for (const id of ids) { await tap(pick(id)); await save(1000,100,24); }
    await total(21120000);
    for (const width of [320,360,390,480,768,800,1024,1440]) {
      await p.setViewportSize({width,height:width<600?844:900});
      await shot('dense-'+width);
      const issues = await p.evaluate(()=>{
        const objects = [...document.querySelectorAll('.room-object:enabled')];
        const bounds = e=>e.getBoundingClientRect();
        const room = bounds(document.getElementById('plan-room'));
        const problems=[];
        for (const obj of objects) {
          for (const el of obj.children) {
            const r=bounds(el);
            if (r.left<room.left-1 || r.right>room.right+1 || r.bottom>room.bottom+1 || r.top<room.top-1) problems.push(['outside',obj.dataset.device]);
            if (document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')!==obj) problems.push(['hit',obj.dataset.device]);
            for (const other of objects) if(other!==obj) for(const e of other.children) {
              const b=bounds(e);
              if (Math.min(b.right,r.right)-Math.max(b.left,r.left)>.5 && Math.min(b.bottom,r.bottom)-Math.max(b.top,r.top)>.5) problems.push(['collision',obj.dataset.device,other.dataset.device]);
            }
          }
        }
        return problems;
      });
      assert.deepEqual(issues,[],width+' '+JSON.stringify(issues));
    }
    await p.setViewportSize({width:320,height:844});
    for (const id of ids) {
      await tap(slot(id)+' span');
      assert.equal(await p.inputValue('#plan-qty'),'1000');
      await p.keyboard.press('Escape');
    }
    for (const lang of ['ms','iba','en']) {
      await p.selectOption('#language',lang);
      await shot('language-'+lang);
      assert.equal(await p.locator('.room-object:enabled').count(),10);
    }
    assert.equal(await p.evaluate(()=>document.getAnimations().length),0);
    await tap('#plan-reset');
    console.log('PASS all ten at ×1000, 8 widths, label hit tests, languages, reduced motion');
    for (let i=0;i<32;i++) {
      await tap(i?'.plan-add:visible':pick('fan'));
      await save(1000,100000,24);
    }
    await total(76800000000);
    await tap('#plan-open');
    assert.ok(await p.isVisible('#plan-limit'));
    assert.ok(await p.isDisabled('.plan-add:visible'));
    assert.equal(await p.innerText(slot('fan')+' span'),'×32000');
    await tap('#plan-done');
    await shot('limit');
    await tap(slot('fan'));
    assert.equal(await p.locator('#plan-entry option').count(),32);
    await p.keyboard.press('Escape');
    await tap('#plan-reset');
    await tap('#plan-open');
    await p.focus(pick('led light'));
    await p.keyboard.press('Enter');
    await save(1,10,5);
    await p.focus(slot('led light'));
    await p.keyboard.press('Space');
    await p.fill('#plan-qty','7');
    await p.keyboard.press('Escape');
    assert.ok(await p.isVisible(slot('led light')+':focus'));
    await total(50);
    console.log('PASS 32 entries, quantity 32000, keyboard, cancel and focus');
    await p.evaluate(()=>navigator.serviceWorker.ready);
    await p.waitForFunction(()=>!!navigator.serviceWorker.controller);
    await p.context().setOffline(true);
    await p.reload();
    await p.waitForSelector('.plan-pick',{state:'attached'});
    await total(0);
    await tap(pick('freezer'));
    await save();
    await total(960);
    await shot('offline');
    console.log('PASS offline reload, ephemeral state and compressor calculation');
    assert.deepEqual(errors,[]);
    assert.deepEqual(audits.filter(a=>a.issues.length),[]);
    console.log('PASS',audits.length,'axe scans, no browser errors');
  } finally { await browser.close(); }
})().catch(e=>{ console.error(e); process.exit(1); });
