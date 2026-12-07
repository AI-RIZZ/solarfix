import assert from 'node:assert/strict';
import test from 'node:test';
import { matchForecastDistrict } from '../src/forecast-location.ts';
import { dangerResult, emptyResult, renderResult } from '../src/results.ts';

class Element {
  children = [];
  textContent = '';

  append(...nodes) { this.children.push(...nodes); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
  createTHead() { return this.insertRow(); }
  createTBody() { return this.insertRow(); }
  createTFoot() { return this.insertRow(); }
  insertCell() { return this.insertRow(); }
  insertRow() {
    const node = new Element();
    this.append(node);
    return node;
  }
}

function contents(node) {
  return [node.textContent, ...node.children.map(contents)].join(' ');
}

test('village input resolves only one verified district or comma-separated alias', () => {
  const names = { Ds514: ['Lubok Antu', 'Batang Ai'], Ds504: ['Kuching'] };
  assert.equal(matchForecastDistrict('Rumah Bada, BATANG AI', names), 'Ds514');
  assert.equal(matchForecastDistrict('  Lubok Antu ', names), 'Ds514');
  assert.equal(matchForecastDistrict('Rumah Bada', names), null);
  assert.equal(matchForecastDistrict('Kuching, Batang Ai', names), null);
});

test('outcome B shows the forecast limit even before an energy total is available', () => {
  globalThis.document = { createElement: () => new Element() };
  const section = new Element();
  const result = {
    ...emptyResult('en', 'complete'),
    diagnosis: { outcome: 'B', reason: 'low_sun', explanation: null },
  };
  const text = key => key === 'forecast_tonight' ? 'Suggested limit {wh} Wh' : key;
  renderResult(section, result, 'en', text, { tonightLimitWh: 1900, lowSunDays: 2 });
  assert.match(contents(section), /Suggested limit 1,900 Wh/);
});

test('outcome B shows practical low-sun advice when MET has only weather descriptions', () => {
  globalThis.document = { createElement: () => new Element() };
  const section = new Element();
  const result = {
    ...emptyResult('en', 'complete'),
    diagnosis: { outcome: 'B', reason: 'low_sun', explanation: null },
    energy_check: {
      rows: [{ name: 'Fan', watts: null, hours: 2, wh: null, estimated: false }],
      total_wh: null, allowance_wh: 3000, percentage: null, over_allowance: null,
    },
  };
  renderResult(section, result, 'en', key => key, { tonightLimitWh: null, lowSunDays: 2 });
  assert.match(contents(section), /forecast_use_evening/);
  assert.doesNotMatch(contents(section), /forecast_tonight/);
});

test('safety status and outcome C suppress both forecast and energy', () => {
  globalThis.document = { createElement: () => new Element() };
  const section = new Element();
  const energy = { rows: [], total_wh: null, allowance_wh: 3000, percentage: null, over_allowance: null };
  for (const result of [
    { ...dangerResult('en', ['sparks'], 'single_house'), energy_check: energy },
    {
      ...emptyResult('en', 'safety', ['safety_keep_away']),
      diagnosis: { outcome: 'B', reason: 'low_sun', explanation: null }, energy_check: energy,
    },
  ]) {
    renderResult(section, result, 'en', key => key, { tonightLimitWh: 1900, lowSunDays: 2 });
    assert.doesNotMatch(contents(section), /\b(?:energy|forecast_tonight|forecast_use_evening)\b/);
    assert.match(contents(section), /safety_keep_away/);
  }
});
