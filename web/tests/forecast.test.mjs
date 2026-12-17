import assert from 'node:assert/strict';
import test from 'node:test';

class Element {
  children = [];
  textContent = '';
  className = '';
  hidden = false;
  disabled = false;
  open = false;
  value = '';
  listeners = {};
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
  addEventListener(type, listener) { (this.listeners[type] ??= []).push(listener); }
  click() { for (const listener of this.listeners.click ?? []) listener(); }
}

globalThis.document = { createElement: () => new Element(), createElementNS: () => new Element(),
  documentElement: { lang: 'en' } };
Object.defineProperty(globalThis, 'navigator', { value: { onLine: true }, configurable: true });
globalThis.localStorage = { getItem: () => null, setItem() {} };
const { mountForecast } = await import('../dist/forecast.js');

const copy = { forecast_weather_for: 'Weather for: {district} district?', forecast_not_sure: 'Not sure' };
const text = key => copy[key] ?? key;
const settle = () => new Promise(resolve => setTimeout(resolve, 5));
const all = node => [node, ...node.children.flatMap(all)];
const buttons = results => all(results).filter(node => node.type === 'button').map(node => node);

function mount(replies) {
  const parts = { details: new Element(), input: new Element(), button: new Element(), '#forecast-result': new Element() };
  const panel = Object.assign(new Element(), { querySelector: selector => parts[selector] });
  const sent = [];
  globalThis.fetch = async (_url, options) => {
    const body = JSON.parse(options.body);
    sent.push(body);
    const reply = replies(body);
    if (reply instanceof Error) throw reply;
    if (reply === 'no reply') return new Promise(() => {});
    return { ok: true, json: async () => reply };
  };
  const forecast = mountForecast(panel, true, text, async () => ({}), () => {});
  return { forecast, results: parts['#forecast-result'], sent };
}

const kapit = { status: 'complete', district: 'Kapit', days: [], low_sun_days: 0, tonight_limit_wh: null, sources: ['solar'],
  weather_evidence: 'signed-kapit' };

test('no exact match on the phone asks the server once and shows the choice only for a confirm reply', async () => {
  const { forecast, results, sent } = mount(() => ({ status: 'confirm', districts: [{ district_id: 'Ds528', name: 'Kapit' }] }));
  forecast.fromVillage('Rh Pengarang, Sg Bena');
  await settle();
  forecast.fromVillage('Rh Pengarang, Sg Bena');
  await settle();
  assert.deepEqual(sent, [{ place: 'Rh Pengarang, Sg Bena' }]);
  assert.ok(all(results).some(node => node.textContent === 'Weather for: Kapit district?'));
  assert.deepEqual(buttons(results).map(node => node.textContent), ['Kapit', 'Not sure']);

  const other = mount(() => ({ status: 'no_match' }));
  other.forecast.fromVillage('my house');
  await settle();
  assert.deepEqual(buttons(other.results), []);
});

test('a tap fetches the district and its signed weather goes with the report', async () => {
  const { forecast, results, sent } = mount(body => 'place' in body
    ? { status: 'confirm', districts: [{ district_id: 'Ds528', name: 'Kapit' }] } : kapit);
  forecast.fromVillage('Rh Pengarang');
  await settle();
  buttons(results).find(node => node.textContent === 'Kapit').click();
  await settle();
  assert.deepEqual(sent.at(-1), { district_id: 'Ds528' });
  assert.equal(await forecast.evidenceFor('Rh Pengarang'), 'signed-kapit');
});

test('"Not sure", no reply or an error never holds the report back', async () => {
  const unsure = mount(() => ({ status: 'confirm', districts: [{ district_id: 'Ds528', name: 'Kapit' }] }));
  unsure.forecast.fromVillage('Rh Pengarang');
  await settle();
  buttons(unsure.results).find(node => node.textContent === 'Not sure').click();
  assert.deepEqual(buttons(unsure.results), []);
  assert.equal(await unsure.forecast.evidenceFor('Rh Pengarang'), undefined);

  for (const reply of [new Error('offline'), 'no reply']) {
    const failing = mount(() => reply);
    const started = Date.now();
    assert.equal(await failing.forecast.evidenceFor('Rh Pengarang'), undefined);
    assert.ok(Date.now() - started < 1000);
  }
});
