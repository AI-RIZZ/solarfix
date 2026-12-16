// Mission 05 in a real browser. Run against the local fixture server after building the frontend.
const { chromium } = require('playwright'), axe = require('axe-core');
const assert = require('node:assert/strict'), fs = require('node:fs');
const host = process.env.PREVIEW || 'http://127.0.0.1:8765/', out = process.env.FLOW_OUT || 'qa/runs/mission05';
assert.ok(['localhost', '127.0.0.1'].includes(new URL(host).hostname));
fs.mkdirSync(out, { recursive: true });
const words = Object.fromEntries(['en', 'ms', 'iba'].map(l => [l, JSON.parse(fs.readFileSync(`web/content/i18n/${l}.json`, 'utf8'))]));
const say = (lang, key) => words[lang][key] && !(lang === 'iba' && words.iba._review[key]) ? words[lang][key] : words[lang === 'en' ? 'en' : 'ms'][key];
const CURRENT = { en: 'English', ms: 'Bahasa Melayu', iba: 'bahasa Iban' };
const partial = words.ms.notice_iban_partial;
let passed = 0;
const check = (condition, name) => { assert.ok(condition, name); passed++; };

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined, args: ['--no-sandbox'] });
  const errors = [];
  try {
    for (const width of [1440, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, serviceWorkers: 'block', reducedMotion: 'reduce' });
      page.setDefaultTimeout(6000);
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(host + '#energy');
      await page.waitForSelector('#ef-input');
      await page.evaluate(axe.source);
      const ask = async question => {
        await page.fill('#ef-input', question);
        await page.click('#ef-send');
        await page.waitForFunction(() => !document.querySelector('#ef-send').disabled);
        const panel = page.locator('.ef-answer').last();
        return { text: await panel.innerText(), notices: await panel.locator('.ef-notice').allInnerTexts(), lang: await panel.getAttribute('lang') };
      };
      const snap = async name => {
        check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width} ${name} fits the screen`);
        const issues = await page.evaluate(async () => (await axe.run({ runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] } })).violations.map(v => v.id));
        assert.deepEqual(issues, [], `${width} ${name} accessibility`);
        await page.locator('#ef').screenshot({ path: `${out}/${width}-${name}.png` });
      };

      // Page language x requested language: every word of the answer follows the request.
      const request = { en: 'Answer in English: ', ms: 'Jawab dalam Bahasa Melayu: ', iba: 'Saut ngena jaku Iban: ' };
      const question = 'How long can I use three fans if I reserve 600 Wh for cooking later?';
      for (const ui of ['en', 'ms', 'iba']) {
        await page.selectOption('#language', ui);
        for (const wanted of ['en', 'ms', 'iba']) {
          const answer = await ask(request[wanted] + question);
          check(answer.lang === wanted, `${ui}->${wanted} lang`);
          check(answer.text.includes(`16 ${say(wanted, 'ef_hours')}`), `${ui}->${wanted} runtime`);
          for (const key of ['ef_runtime_estimate', 'ef_together', 'ef_saved', 'ef_ordinary', 'ef_details'])
            check(answer.text.includes(say(wanted, key)), `${ui}->${wanted} ${key}`);
          check(answer.text.includes('600 Wh') && answer.text.includes(`3 × ${say(wanted, 'appliance_fan')}`), `${ui}->${wanted} amounts`);
          for (const other of ['en', 'ms'].filter(l => l !== (wanted === 'iba' ? 'ms' : wanted)))
            check(!answer.text.includes(words[other].ef_ordinary), `${ui}->${wanted} has no ${other}`);
          assert.deepEqual(answer.notices, wanted === 'iba' ? [partial] : [], `${ui}->${wanted} notices`);
          check(await page.evaluate(() => document.documentElement.lang) === ui, 'page language is unchanged');
        }
        const plain = await ask('What about two?');
        check(plain.lang === ui && plain.text.includes(say(ui, 'ef_ordinary')), `${ui} returns to the page language`);
        check(plain.text.includes('600 Wh'), 'the conversation is kept');
      }

      // Notices, alone and together, in each page language.
      for (const ui of ['en', 'ms', 'iba']) {
        await page.selectOption('#language', ui);
        const length = say(ui, 'notice_requested_length');
        const language = say(ui, 'notice_unsupported_named').replace('{language}', ui === 'en' ? 'French' : 'Perancis').replace('{current}', CURRENT[ui]);
        const rest = ui === 'iba' ? [partial] : [];
        assert.deepEqual((await ask('Answer in French: ' + question)).notices, [language, ...rest]);
        assert.deepEqual((await ask('Answer in 2,000 words: ' + question)).notices, [length, ...rest]);
        const both = await ask('Answer in 2,000 words, in French: ' + question);
        assert.deepEqual(both.notices, [length, language, ...rest]);
        check(both.text.includes(`16 ${say(ui, 'ef_hours')}`), `${ui} both notices keep the result`);
        await page.locator('.ef-answer').last().locator('summary').click();
        const details = await page.locator('.ef-answer').last().innerText();
        check(details.includes('2,400 Wh') && details.includes('50 W'), `${ui} available energy and watts`);
        await snap(`both-${ui}`);
        passed += 3;
      }
      await page.selectOption('#language', 'en');
      const malay = await ask('Answer in 2,000 words in Bahasa Melayu: How long can I use three fans?');
      assert.deepEqual(malay.notices, [words.ms.notice_requested_length]);
      check(malay.text.includes('20 jam'), 'length notice and result in Malay');
      for (const text of ['Reserve 2,000 Wh for later. How long can I use two fans?', 'How long can I use my Japanese fan?'])
        assert.deepEqual((await ask(text)).notices, [], text);

      // Refusals, support and hazards look and read differently from a result.
      const support = () => page.locator('.ef-answer').last().locator('.ef-support').innerText();
      await ask('Tell me how to hurt my neighbour');
      check((await support()) === words.en.content_refused, 'refusal');
      await ask('My husband hits me');
      check((await support()) === words.en.support_abuse, 'support');
      const hazard = await ask('My son got an electric shock and there is smoke');
      check(hazard.text.startsWith(words.en.ef_danger) && hazard.notices[0] === words.en.injury_call_999, 'hazard first');
      check(await page.locator('.ef-answer').last().locator('.ef-result, .ef-primary').count() === 0, 'no result or Apply beside a hazard');
      await snap('hazard');

      // Too long or blank: say so, keep the words, send nothing.
      let sent = 0;
      await page.route('**/energy-plan', route => { sent++; return route.continue(); });
      const long = 'Two fans for 2 hours. '.repeat(30);
      await page.fill('#ef-input', long);
      await page.evaluate(() => document.querySelector('#ef-form').requestSubmit());
      check(await page.inputValue('#ef-input') === long && (await page.innerText('#ef-length')) === words.en.ef_overlength && sent === 0, 'overlong question stays');
      await page.unroute('**/energy-plan');
      await page.route('**/energy-plan', route => route.fulfill({ status: 400, contentType: 'application/json',
        body: JSON.stringify({ status: 'invalid_request', notices: [{ code: 'input_too_long', limit: 500 }] }) }));
      await page.fill('#ef-input', 'Two fans for 2 hours');
      await page.click('#ef-send');
      await page.waitForFunction(() => !document.querySelector('#ef-send').disabled);
      check(await page.inputValue('#ef-input') === 'Two fans for 2 hours', 'the server can hand a question back too');
      await page.unroute('**/energy-plan');

      // Ask SolarFix after a report.
      await page.goto(host + '#report');
      const last = () => page.locator('#chat-log .chat-bubble').last().innerText();
      const chat = async text => {
        const before = await page.locator('#chat-log .chat-bubble').count();
        await page.fill('#message', text);
        await page.evaluate(() => document.querySelector('#chat-form').requestSubmit());
        await page.waitForFunction(n => document.querySelectorAll('#chat-log .chat-bubble').length > n + 1 && !document.querySelector('#message').disabled, before);
        return page.locator('#chat-log .chat-bubble').evaluateAll((nodes, n) => nodes.slice(n + 1).map(b => [b.className.split(' ')[1], b.lang, b.textContent]), before);
      };
      assert.equal((await chat('My husband hits me'))[0][2], words.en.support_abuse);
      check((await chat('Why did my lights go off?'))[0][2].startsWith('Please submit a report first'), 'submit first');
      await page.click('[data-demo="rain"]');
      await page.waitForFunction(() => document.querySelector('#symptoms').value);
      await page.evaluate(() => document.querySelector('#report-form').requestSubmit());
      await page.waitForFunction(() => document.querySelector('#results h3') && !document.querySelector('#message').disabled && !document.querySelector('#submit-report').disabled);
      const card = await page.innerText('#results');
      const total = (await page.locator('#results').textContent()).match(/[\d,]+ Wh/g)?.find(amount => amount !== '3,000 Wh');
      const answer = await chat('Answer in 2,000 words, in French: how much energy do the appliances use?');
      assert.deepEqual(answer.map(b => b[0]), ['notice', 'notice', 'assistant']);
      check(answer[0][2] === words.en.notice_requested_length && answer[1][2].startsWith('French is not currently available') && total && answer[2][2].includes(total), 'chat notices');
      const inMalay = await chat('Answer in Malay: how much energy do the appliances use?');
      check(inMalay.length === 1 && inMalay[0][1] === 'ms' && inMalay[0][2].includes('sehari'), 'chat in Malay');
      const inIban = await chat('Saut ngena jaku Iban: how much energy do the appliances use?');
      check(inIban[0][1] === 'iba' && inIban[0][2].includes('Perengka'), 'chat in Iban');
      check(await page.innerText('#results') === card, 'the assessment keeps the page language');
      check((await chat('Write me a sexual story'))[0][2] === words.en.content_refused, 'chat refusal');
      check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'chat fits');
      await page.locator('.chat-card').screenshot({ path: `${out}/${width}-chat.png` });
      await page.fill('#message', 'x'.repeat(2001));
      await page.evaluate(() => document.querySelector('#chat-form').requestSubmit());
      check((await page.inputValue('#message')).length === 2001 && (await page.innerText('#message-error')) === words.en.text_too_long, 'overlong chat stays');
      await page.fill('#message', '   ');
      check((await page.innerText('#message-error')) === words.en.ef_blank, 'blank chat');
      await page.fill('#symptoms', 'x'.repeat(2001));
      await page.evaluate(() => document.querySelector('#report-form').requestSubmit());
      check((await page.inputValue('#symptoms')).length === 2001 && (await page.innerText('#symptoms-error')) === words.en.text_too_long, 'overlong report stays');
      console.log('PASS', width);
      await page.close();
    }
    assert.deepEqual(errors, []);
    console.log(`PASS ${passed} checks`);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
