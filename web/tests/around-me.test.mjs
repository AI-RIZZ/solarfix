import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { areaQuery, coarseCell, districtCode, GPS_OPTIONS, normalizeHouseCode } from '../src/around-me-location.ts';

test('longhouse codes normalize exactly without changing transposed letters', () => {
  for (const code of ['la-ugat ', 'LA UGAT', 'LA-UGAT']) assert.equal(normalizeHouseCode(code), 'LA-UGAT');
  assert.equal(normalizeHouseCode('LA-UAGT'), 'LA-UAGT');
  assert.equal(normalizeHouseCode('LA/UGAT'), undefined);
  assert.equal(normalizeHouseCode('012-345-6789'), undefined);
  assert.equal(normalizeHouseCode('世界'), undefined);
});

test('coarse location uses only two decimals and lookup prefers the code', () => {
  assert.deepEqual(GPS_OPTIONS, { timeout: 20000, enableHighAccuracy: false, maximumAge: 2592000000 });
  assert.equal(coarseCell(1.2745, 111.8304), '1.27_111.83');
  assert.equal(coarseCell(-0.002, 114.2), '0.00_114.20');
  assert.equal(areaQuery({ lh: 'LA-UGAT', cell: '1.27_111.83', district: 'Ds514' }), 'lh=LA-UGAT&district=Ds514');
  assert.equal(areaQuery({ cell: '1.27_111.83' }), 'cell=1.27_111.83');
});

test('district identifiers cannot be used as longhouse codes', () => {
  for (const code of ['ds528', 'DS 528', 'Ds528', 'DS-528']) {
    assert.equal(districtCode(code), 'Ds528');
    assert.equal(normalizeHouseCode(code), undefined);
  }
  assert.equal(districtCode('DS999'), 'Ds999');
  assert.equal(districtCode('BUJANG'), undefined);
});

test('area selector URLs use the same order regardless of object insertion order', () => {
  const expected = '/area?lh=BUJANG&district=Ds528';
  assert.equal(`/area?${areaQuery({ district: 'Ds528', lh: 'BUJANG' })}`, expected);
  assert.equal(`/area?${areaQuery({ lh: 'BUJANG', district: 'Ds528' })}`, expected);
  assert.equal(areaQuery({ district: 'Ds528', cell: '2.01_112.91', lh: '' }), 'cell=2.01_112.91&district=Ds528');
});

test('Around me strings are complete in Bahasa Malaysia and flagged for Iban review', async () => {
  const load = async lang => JSON.parse(await readFile(new URL(`../content/i18n/${lang}.json`, import.meta.url), 'utf8'));
  const [en, ms, iba] = await Promise.all(['en', 'ms', 'iba'].map(load));
  for (const key of Object.keys(en).filter(key => key.startsWith('area_'))) {
    assert.equal(typeof ms[key], 'string', key);
    assert.equal(iba[key], en[key], key);
    assert.equal(iba._review[key], true, key);
  }
});
