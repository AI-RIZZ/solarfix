// Run against the local fixture server after building the frontend.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const cases = require('../tests/fixtures/planner-dialogue.json');
const host = process.env.PREVIEW || 'http://127.0.0.1:8765/';
assert.ok(['localhost','127.0.0.1'].includes(new URL(host).hostname));
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM, args:['--no-sandbox']});
  try {
    const page = await browser.newPage({serviceWorkers:'block'});
    page.setDefaultTimeout(5000);
    const find = selector => page.locator(selector);
    await page.goto(host + '#energy');
    await find('#ef-input').waitFor();
    await find('#plan-open').click();
    for (const [device,count,hours] of [['freezer','1','24'],['fan','2','6'],['tv','1','4']]) {
      await find('[data-appliance="'+device+'"]').click();
      await find('#plan-qty').fill(count);
      await find('#plan-hours').fill(hours);
      await find('.plan-submit').click();
    }
    await find('#plan-done').click();
    let household = true;
    for (const [id,question,expected] of cases) {
      if (household && !id.startsWith('H')) {
        await page.reload();
        household = false;
      }
      if (!/^C\d\.([2-9])/.test(id) && await find('#ef-clear').isVisible()) await find('#ef-clear').click();
      const before = await find('#plan-total').innerText();
      await find('#ef-input').fill(question);
      await find('#ef-send').click();
      let answer;
      if (id === 'I17') {
        assert.equal(await find('#ef-input').inputValue(),question);
        assert.equal(await find('.ef-answer').count(),0);
        answer = await find('#ef-length').innerText();
      } else {
        await page.waitForFunction(()=>!document.querySelector('#ef-send').disabled);
        const panel = find('.ef-answer').last();
        if (await panel.locator('summary').count()) await panel.locator('summary').click();
        answer = await panel.innerText();
      }
      const after = await find('#plan-total').innerText();
      const pass = expected.every(part => answer.includes(part)) && before === after &&
        (!['H2','H7','Ha','Hb','Hc'].includes(id) || !await find('.ef-controls .ef-primary').count());
      console.log(JSON.stringify({id,question,expected,answer,before,after,pass}));
      if (!pass) process.exitCode = 1;
    }
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
