import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { caretakerNumber, smsLink, smsReport } from '../dist/caretaker.js';
import { offlineEnergy } from '../dist/energy-offline.js';
import { dangerResult, formatCaretakerReport } from '../dist/results.js';

const load = file => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'));
const strings = load('../content/i18n/en.json');
const text = key => strings[key] ?? key;
const defaults = load('../../config/appliance_defaults.json');

for (const fixture of load('../../tests/fixtures/energy-parity.json')) {
  test(`offline energy matches Python for ${fixture.name}`, () => {
    const result = offlineEnergy(fixture.appliances, defaults, 3000);
    assert.deepEqual([result.total_wh, result.percentage, result.over_allowance], [fixture.total, fixture.percentage, fixture.over]);
  });
}

test('saved number and both SMS schemes preserve a bounded encoded report', () => {
  const number = caretakerNumber('+60 (12) 345-6789');
  assert.equal(number, '+60123456789');
  assert.equal(caretakerNumber('0123456789'), null);
  const result = dangerResult('en', ['sparks'], 'whole_longhouse');
  result.technician_report.photo = { status: 'provided', observations: ['Broken terminal cover.'] };
  const body = smsReport(result, { location: 'Rumah Bada' }, text);
  assert.ok(Array.from(body).length < 300);
  assert.match(body, /Rumah Bada.*Technician needed.*High.*Broken terminal cover/);
  for (const iphone of [false, true]) {
    const link = smsLink(number, body, iphone);
    assert.ok(link.startsWith(`sms:+60123456789${iphone ? '&' : '?'}body=`));
    assert.equal(decodeURIComponent(link.split('body=')[1]), body);
  }
});

test('past sun leaves the approved caretaker text byte-identical', () => {
  const result = dangerResult('en', [], 'whole_longhouse');
  const facts = { location: 'Rumah BÁDA', symptoms: 'Lights  only LAST 3 hours.\nNormal use.' };
  const timestamp = '8 Dec 2026, 12:30';
  const before = formatCaretakerReport(result, facts, timestamp, text);
  const after = formatCaretakerReport({ ...result, past_sun: { source: 'Open-Meteo', area_label: 'Your area',
    normal_sun_hours: 4.5, low_days: 2, days: [] } }, facts, timestamp, text);
  assert.equal(after, before);
  assert.ok(after.includes(facts.symptoms));
  assert.ok(after.includes('None reported'));
  assert.doesNotMatch(after, /C ·|Open-Meteo/);
});
