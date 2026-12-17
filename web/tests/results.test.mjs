import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { matchForecastDistrict } from '../src/forecast-location.ts';
import { actionKeys, applyPhotoCheck, dangerResult, emptyResult, formatCaretakerReport, renderResult, reportSuggestions } from '../src/results.ts';

class Element {
  children = [];
  textContent = '';
  dataset = {};

  append(...nodes) { this.children.push(...nodes); }
  replaceChildren() { this.children = []; }
  setAttribute() {}
  addEventListener() {}
  querySelectorAll() { return []; }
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

const fakeDocument = { createElement: () => new Element(), createElementNS: () => new Element(),
  createTextNode: textContent => Object.assign(new Element(), { textContent }) };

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
  globalThis.document = fakeDocument;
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
  globalThis.document = fakeDocument;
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
  globalThis.document = fakeDocument;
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

test('fixed actions follow the outcome and keep safety instructions in order', () => {
  const base = emptyResult('en', 'complete');
  for (const [outcome, reason, expected] of [
    ['A', 'working_normally', ['action_a']],
    ['A', 'allowance_used_up', ['action_b_allowance']],
    ['B', 'low_sun', ['action_b_low_sun']],
    ['B', 'allowance_used_up', ['action_b_allowance']],
    ['C', 'uncertain', ['call_caretaker']],
  ]) {
    assert.deepEqual(actionKeys({ ...base, diagnosis: { outcome, reason, explanation: null } }), expected);
  }
  assert.deepEqual(actionKeys(dangerResult('en', ['sparks'], 'single_house')), ['safety_keep_away', 'call_caretaker']);
});

test('blank or unavailable component and tool suggestions are assessed on site', () => {
  const text = key => key === 'report_assess_on_site' ? 'Technician to assess on site' : key;
  assert.equal(reportSuggestions([], text), 'Technician to assess on site');
  assert.equal(reportSuggestions(['  ', ' UNAVAILABLE '], text), 'Technician to assess on site');
  assert.equal(reportSuggestions(['Unavailable', ' Inverter '], text), 'Inverter');
});

test('omitted photos show localized status notices and preserve urgent reports', () => {
  globalThis.document = fakeDocument;
  const catalogs = Object.fromEntries(['en', 'ms', 'iba'].map(locale => [locale,
    JSON.parse(readFileSync(new URL(`../content/i18n/${locale}.json`, import.meta.url), 'utf8'))]));
  for (const locale of ['en', 'ms', 'iba']) {
    const strings = catalogs[locale === 'iba' ? 'ms' : locale];
    const text = key => catalogs[locale][key] ?? (locale === 'iba' ? catalogs.ms[key] : undefined) ?? catalogs.en[key] ?? key;
    for (const notice of ['photo_unrelated_notice', 'photo_not_used']) {
      const section = new Element();
      const result = { ...emptyResult(locale, 'complete', [notice]),
        diagnosis: { outcome: 'B', reason: 'low_sun', explanation: null } };
      renderResult(section, result, locale, text);
      assert.deepEqual(section.children.filter(child => child.textContent === strings[notice])
        .map(child => child.className), ['status-message']);
      assert.doesNotMatch(contents(section), new RegExp(text('technician_view')));
    }
    for (const [findings, key] of [[{ observations: ['unrelated_photo'], components: ['Discard'] }, 'photo_unrelated'],
      [null, 'photo_not_used']]) {
      const section = new Element();
      const urgent = dangerResult(locale, ['sparks'], 'single_house');
      const technician = applyPhotoCheck(urgent.technician_report, findings, text);
      assert.deepEqual(technician, { ...urgent.technician_report,
        photo: { status: 'omitted', observations: strings[key] } });
      renderResult(section, { ...urgent, technician_report: technician }, locale, text);
      assert.equal(section.children[0].className, 'next-action urgent-action');
      assert.ok(contents(section).includes(strings[key]));
      assert.ok(!contents(section).includes(text('photo_review')));
    }
  }
});

test('caretaker share text uses localized facts and excludes case tokens and photos', () => {
  const strings = JSON.parse(readFileSync(new URL('../content/i18n/ms.json', import.meta.url), 'utf8'));
  const text = key => strings[key] ?? key;
  const result = dangerResult('en', ['sparks'], 'other');
  result.case_token = 'private-case-token';
  result.technician_report.photo.observations = 'private-photo-note';
  const report = formatCaretakerReport(result, {
    location: 'Rumah Bada', scope_detail: 'Dua rumah', symptoms: 'Percikan api',
  }, '7 Dis 2026, 19:30', text);
  assert.match(report, /Rumah Bada/);
  assert.match(report, /Dua rumah/);
  assert.match(report, /Percikan api/);
  assert.match(report, /Keputusan: Juruteknik diperlukan/);
  assert.doesNotMatch(report, /\bC ·/);
  assert.ok(report.includes(strings.call_caretaker));
  assert.ok(report.includes(strings.high));
  assert.match(report, /7 Dis 2026, 19:30/);
  assert.doesNotMatch(report, /private-case-token|private-photo-note|Foto/);
  const rainy = { ...emptyResult('en', 'complete'), no_visit: true, diagnosis: { outcome: 'B', reason: 'low_sun', explanation: null } };
  const shared = formatCaretakerReport(rainy, { symptoms: 'Lampu padam' }, '7 Dis 2026, 19:30', text);
  assert.ok(shared.includes(strings.low_sun));
  assert.ok(shared.includes(strings.none_reported));
});

test('past sun adds exactly one report row and stays hidden on safety responses', () => {
  globalThis.document = fakeDocument;
  const strings = JSON.parse(readFileSync(new URL('../content/i18n/en.json', import.meta.url), 'utf8'));
  const text = key => strings[key] ?? key;
  const result = dangerResult('en', [], 'whole_longhouse');
  result.status = 'complete';
  result.diagnosis.reason = 'fault_evidence';
  result.diagnosis.explanation = 'The batteries may be wearing out.';
  result.technician_report.symptoms = 'Lights  only LAST three hours.\nSunny week.';
  const history = { source: 'Open-Meteo', area_label: 'Lubok Antu', normal_sun_hours: 4.5, low_days: 2,
    days: [{ date: '2026-12-05', sun_hours: 1.1 }, { date: '2026-12-06', sun_hours: 0.9 }, { date: '2026-12-07', sun_hours: 4.7 }] };
  const before = new Element(), after = new Element(), safety = new Element();
  renderResult(before, result, 'en', text);
  renderResult(after, { ...result, past_sun: history }, 'en', text);
  renderResult(safety, { ...result, status: 'safety', past_sun: history }, 'en', text);
  const technician = parent => parent.children.find(child => child.className === 'assessment-section prepared-report')
    .children.find(child => child.dataset.disclosure === 'technician').children[1];
  const fields = technician(after).children[1].children;
  const added = fields.findIndex(field => field.textContent === 'Area weather data');
  assert.ok(added >= 0);
  assert.match(fields[added + 1].textContent, /Open-Meteo, Lubok Antu:/);
  assert.match(contents(technician(after)), /None reported/);
  fields.splice(added, 2);
  assert.equal(JSON.stringify(technician(after)), JSON.stringify(technician(before)));
  assert.equal(JSON.stringify(technician(safety)), JSON.stringify(technician(before)));
  assert.match(contents(after), /What's most likely happening/);
  assert.match(contents(after), /1\.1 · 0\.9 · 4\.7 hours \(Open-Meteo, Lubok Antu\)/);
  assert.doesNotMatch(contents(safety), /Open-Meteo/);
  assert.equal(safety.children[0].className, 'next-action urgent-action');
  assert.match(contents(technician(after)), /None reported/);
});

test('a working system shows the photo findings but no technician report', () => {
  globalThis.document = fakeDocument;
  const base = dangerResult('en', ['sparks'], 'single_house');
  const report = { ...base.technician_report, photo: { status: 'provided', observations: ['Solar panels on a roof.'] } };
  const show = outcome => {
    const section = new Element();
    renderResult(section, { ...emptyResult('en', 'complete'), technician_report: report,
      diagnosis: { outcome, reason: outcome === 'A' ? 'working_normally' : 'fault_evidence', explanation: null } }, 'en', key => key);
    return contents(section);
  };
  assert.match(show('A'), /Solar panels on a roof/);
  assert.doesNotMatch(show('A'), /report_components|technician_view|prepared_report/);
  assert.match(show('C'), /report_components/);
});

test('nonsense input shows only "Invalid input. Please try again." under Assessment', () => {
  globalThis.document = fakeDocument;
  const section = new Element();
  const result = { ...emptyResult('en', 'needs_input', ['input_not_understood']), missing_fields: ['symptoms'] };
  const text = key => key === 'input_not_understood' ? 'Invalid input. Please try again.' : key;
  renderResult(section, result, 'en', text, null);
  assert.equal(contents(section).trim(), 'Invalid input. Please try again.');
});
