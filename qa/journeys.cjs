// Run with the local fixture server already started. No cloud traffic.
const {chromium}=require('playwright');
const axe=require('axe-core');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const base=process.env.PREVIEW || 'http://127.0.0.1:8765/';
const out=process.env.FLOW_OUT || __dirname+'/runs/journeys';
fs.mkdirSync(out,{recursive:true});
const logs=[];
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM || chromium.executablePath(),args:['--no-sandbox']});
  try{
    for(const width of [390,1440,320,768,1024]){
      const p=await browser.newPage({viewport:{width,height:width<480?844:width===768?1024:900},hasTouch:width<900,serviceWorkers:'block',reducedMotion:width<400?'reduce':'no-preference'});
      p.setDefaultTimeout(6000);
      const errors=[];
      p.on('pageerror',e=>errors.push(String(e)));
      p.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
      const tap=async s=>width<900?p.tap(s):p.click(s);
      const capture=async(name)=>{
        await p.evaluate(()=>Promise.all(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity && a.playState==="running" && a.timeline===document.timeline).map(a=>a.finished.catch(()=>{}))));
        const size=await p.evaluate(()=>document.documentElement.scrollWidth);
        assert.ok(size<=width,name+' overflow '+width);
        await p.screenshot({path:out+'/'+width+'-'+name+'.png'});
        const issues=await p.evaluate(async src=>{
          if(!window.axe)window.eval(src);
          return (await axe.run()).violations.map(v=>[v.id,v.impact,v.nodes.map(n=>n.target)]);
        },axe.source);
        logs.push({width,name,size,issues});
        fs.writeFileSync(out+'/journeys.json',JSON.stringify(logs,null,2));
        if(issues.length)console.log(name,width,issues);
      };
      await p.goto(base);
      await p.waitForSelector('[data-view=cover]');
      if(width<900){
        await tap('.menu-trigger');await p.keyboard.press('Escape');
        assert.equal(await p.locator('#menu').isVisible(),false);
      }
      await p.selectOption('#language',width===768?'iba':'ms');
      await capture('translated');
      await p.selectOption('#language','en');
      await tap('.explore');await p.waitForURL('**/#tools');
      if(width===1440){
        await p.hover('.tool-list a:first-child');
        await p.waitForTimeout(380);
        await capture('hover');
      }
      await p.locator('#system').scrollIntoViewIfNeeded();
      await p.focus('[data-flow-time=night]');await p.keyboard.press('Space');
      await tap('[data-flow-part=battery]');
      assert.match(await p.innerText('.flow-explanation'),/stored energy/);
      if(width<400)assert.equal(await p.evaluate(()=>document.getAnimations().filter(a=>a.playState==='running').length),0);
      await tap('#system a[href="#energy"]');
      await p.waitForSelector('#plan-title');
      await tap('[data-appliance="freezer"]');
      await capture('editor');
      await p.keyboard.press('Escape');
      assert.ok(await p.locator('[data-appliance=freezer]:focus').count());
      const confirm='#plan-editor button[type=submit]';
      await tap('[data-appliance="freezer"]');await tap(confirm);
      assert.match(await p.innerText('#plan-total'),/960/);
      await tap('[data-appliance=kettle]');
      await p.fill('#plan-hours','25');await tap(confirm);
      assert.ok(await p.locator('#plan-hours-error').isVisible());
      await p.fill('#plan-hours','1.5');await tap(confirm);
      assert.match(await p.innerText('#plan-total'),/3,210/);
      await p.evaluate(()=>scrollTo(0,0));await p.waitForTimeout(350);await capture('over');
      await tap('#plan-rows li:last-child .plan-tool:first-of-type');
      await p.focus('#plan-slider');await p.keyboard.press('ArrowLeft');await p.keyboard.press('ArrowLeft');
      assert.equal(await p.inputValue('#plan-hours'),'1');
      await tap(confirm);assert.equal(await p.innerText('#plan-value'),'82%');
      await tap('#plan-rows li:last-child .plan-tool:last-of-type');
      assert.equal(await p.innerText('#plan-value'),'32%');
      await tap('.safety-link');await p.waitForSelector('#safety');
      await tap('#back-safe');await p.waitForSelector('#plan-title');
      assert.equal(await p.innerText('#plan-value'),'32%');
      await tap('#plan-reset');assert.equal(await p.isVisible('#plan-empty'),true);
      await tap('.mast-open');await p.waitForSelector('#report-form');
      await p.reload();await p.waitForSelector('#report-form');
      assert.equal(await p.evaluate(()=>performance.getEntriesByType('resource').filter(e=>/(river|valley|evening)\.webp/.test(e.name)).length),0);
      await tap('.planner-link');await p.waitForSelector('#plan-title');await p.goBack();await p.waitForSelector('#report-form');
      assert.deepEqual(errors,[]);
      console.log('passed',width);
      await p.close();
    }
    const p=await browser.newPage({javaScriptEnabled:false});
    await p.goto(base+'#safety');
    assert.ok(await p.isVisible('#safe-heading'));
    assert.ok(await p.isVisible('[href="tel:999"]'));
    console.log('no JS safety passed',logs.length,'axe scans');
    assert.equal(logs.filter(x=>x.issues.length).length,0);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
