import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { detectDanger, detectReportDanger, redactDisplay } from '../src/safety.ts';
import { dangerResult, retainReportContext } from '../src/results.ts';

const lexicon = JSON.parse(readFileSync(new URL('../content/safety.json', import.meta.url))).danger;

test('offline danger gate catches danger in all three languages', () => {
  assert.deepEqual(detectDanger(lexicon, ['Sparks and a burning smell']), ['sparks', 'burning_smell']);
  assert.deepEqual(detectDanger(lexicon, ['Asap dari kotak bateri']), ['smoke']);
  assert.deepEqual(detectDanger(lexicon, ['Ai dalam peti bateri']), ['water_in_box']);
  assert.deepEqual(detectDanger(lexicon, ['Sｍｏｋｅ and fire']), ['smoke', 'fire']);
  assert.deepEqual(detectDanger(lexicon, ['Lights flicker in a fireplace']), []);
});

test('offline result is fixed C with high priority and no energy', () => {
  const result = dangerResult('iba', ['smoke'], 'single_house');
  assert.equal(result.diagnosis.outcome, 'C');
  assert.equal(result.technician_report.priority, 'high');
  assert.equal(result.energy_check, null);
  assert.deepEqual(result.message_keys, ['safety_keep_away', 'fire_call_999', 'call_caretaker']);
  for (const concern of ['sparks', 'water_in_box']) {
    assert.deepEqual(dangerResult('en', [concern], '').message_keys, ['safety_keep_away', 'call_caretaker']);
  }
});

test('report location cannot introduce danger or hide separately reported smoke', () => {
  const places = JSON.parse(readFileSync(new URL('../../config/place_names.json', import.meta.url)));
  const report = { location: 'Uma Daro, Sungai Asap, Belaga', symptoms: 'Di Sungai Asap, lampu padam pukul 8 malam' };
  assert.deepEqual(detectReportDanger(lexicon, report, places), []);
  assert.deepEqual(detectReportDanger(lexicon, {...report, symptoms: 'Asap keluar dari inverter di Sungai Asap'}, places), ['smoke']);
  assert.deepEqual(detectReportDanger(lexicon, { location: 'asap', symptoms: 'Ada asap dari bilik bateri' }, places), ['smoke']);
});

test('chat display masks common identifiers', () => {
  assert.equal(redactDisplay('900101-13-1234, +60 12-345 6789, 082-555123, test@example.test'),
    '[redacted], [redacted], [redacted], [redacted]');
});

test('a danger follow-up preserves safe context from the original technician report', () => {
  const original = {
    ...dangerResult('en', ['sparks'], 'other').technician_report,
    location: 'Rumah Bada, Batang Ai',
    scope_detail: 'The school and two houses',
    weather_usage: 'Sunny with normal use.',
    photo: { status: 'omitted', observations: null },
  };
  const followUp = dangerResult('en', ['sparks', 'smoke'], '');
  followUp.technician_report.symptoms = 'Smoke from the inverter.';
  const result = retainReportContext(followUp, original);
  assert.equal(result.technician_report.location, original.location);
  assert.equal(result.technician_report.scope, original.scope);
  assert.equal(result.technician_report.scope_detail, original.scope_detail);
  assert.equal(result.technician_report.weather_usage, original.weather_usage);
  assert.deepEqual(result.technician_report.photo, original.photo);
  assert.equal(result.technician_report.symptoms, 'Smoke from the inverter.');
  assert.deepEqual(result.technician_report.safety_concerns, ['sparks', 'smoke']);
  assert.equal(result.technician_report.priority, 'high');
});

test('chat display masks card numbers and their expiry', () => {
  assert.equal(redactDisplay('card 4111 1111 1111 1234, expiry 09/28, fan 50 W for 6 hours'),
    'card [redacted], [redacted], fan 50 W for 6 hours');
});
