import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { demoAreas, exactPin, findPin, metres, searchKey, summarise } from '../src/area-map.ts';

const places = JSON.parse(await readFile(new URL('../content/area-places.json', import.meta.url), 'utf8'));
const list = JSON.parse(await readFile(new URL('../../config/sares-villages.json', import.meta.url), 'utf8'));

test('pins are SARES villages only, inside Sarawak, each listed once', () => {
  assert.equal(list.villages.length, 546);
  assert.equal(list.villages.reduce((sum, row) => sum + row.households, 0), 14947);
  const listed = new Set(list.villages.map(row => row.name));
  assert.ok(places.sares.length > 100);
  assert.match(places.source, /Sarawak Energy/);
  const seen = new Set();
  for (const [name, lat, lon, households, kind, near] of places.sares) {
    assert.ok(listed.has(name), `${name} is on the SARES list`);
    assert.ok(lat > 0.8 && lat < 5.1 && lon > 109.5 && lon < 115.8, `${name} is in Sarawak`);
    assert.ok(Number.isInteger(households) && households > 0);
    assert.ok(kind === 0 || kind === 1);
    assert.equal(typeof near, 'string');
    assert.ok(!seen.has(name), `${name} listed once`);
    seen.add(name);
  }
});

test('search ignores case, dots and the usual short forms', () => {
  assert.equal(searchKey('RH. Enjat'), searchKey('rumah enjat'));
  assert.equal(searchKey('Ng Setapang'), searchKey('nanga setapang'));
  const pins = [['Long Napir (Kelabit)', 4.17, 115.14, 49, 0, ''], ['Rh Kupa (Rh Khancin), Ng Setapang, Sg Gaat', 1.8, 113.3, 20, 1, '']];
  assert.equal(findPin(pins, 'long napir')[0], 'Long Napir (Kelabit)');
  assert.equal(findPin(pins, 'rumah kupa')[0], pins[1][0]);
  assert.equal(findPin(pins, 'khancin')[0], pins[1][0]);
  assert.equal(findPin(pins, 'nowhere'), undefined);
});

test('a tap adds up every report circle that covers it, danger first', () => {
  const week = (categories, homes, danger = false) => ({ status: 'complete', homes, categories, danger_reported: danger });
  const areas = [
    { lat: 2.0, lon: 113.0, radius_m: 800, last_7d: week({ low_sun: 3, no_power: 1 }, 4), last_24h: null },
    { lat: 2.01, lon: 113.0, radius_m: 800, last_7d: week({ low_sun: 2, danger: 1 }, 3, true), last_24h: week({ low_sun: 3 }, 3) },
    { lat: 2.1, lon: 113.0, radius_m: 800, last_7d: week({ no_power: 9 }, 9), last_24h: null },
  ];
  // Halfway between the first two cell centres (about 555 m from each), both circles cover the spot.
  const both = summarise(areas, 'last_7d', 2.005, 113.0);
  assert.deepEqual(both, { areas: 2, homes: 7, danger: true, categories: [['danger', 1], ['low_sun', 5], ['no_power', 1]] });
  assert.deepEqual(summarise(areas, 'last_24h', 2.005, 113.0), { areas: 1, homes: 3, danger: false, categories: [['low_sun', 3]] });
  assert.equal(summarise(areas, 'last_7d', 2.05, 113.0).areas, 0);
  assert.ok(Math.abs(metres(2.0, 113.0, 2.01, 113.0) - 1112) < 5);
});

test('demo reports sit on SARES villages and meet the three-home threshold', () => {
  const demo = demoAreas(places.sares);
  assert.ok(demo.length >= 6);
  for (const area of demo) assert.ok(area.last_7d.homes >= 3 && area.radius_m === 800);
});

test('a report is placed only by the full name of a SARES place, so near misses stay off the map', () => {
  const umbang = exactPin(places.sares, 'Rh Umbang (Rh Rumpang), Ng Sekeroh, Sg Oyan');
  assert.deepEqual(umbang?.slice(1, 3), [2.0833, 113.2333]);
  assert.equal(exactPin(places.sares, 'rumah umbang (rh rumpang) ng sekeroh sg oyan'), umbang);
  assert.equal(exactPin(places.sares, 'Rh Umbang, Ng Sekeroh, Sg Oyan'), umbang);
  assert.equal(exactPin(places.sares, 'Rh Umbang'), undefined);
  assert.equal(exactPin(places.sares, 'Kampung Not On The List'), undefined);
  assert.equal(exactPin(places.sares, '   '), undefined);
});
test('a tap opens a closable card on the map, and the box under the key keeps only the hint and a spoken copy', async () => {
  const source = (await readFile(new URL('../src/area-map.ts', import.meta.url), 'utf8')).replace(/\r\n/g, '\n');
  assert.match(source, /const width = Math\.min\(380, size\.x - 80\);\n    Object\.assign\(popup\.options, \{ maxWidth: width, minWidth: width/);
  assert.match(source, /maxHeight: Math\.max\(160, size\.y - 190\)/);
  const css = await readFile(new URL('../workspace.css', import.meta.url), 'utf8');
  assert.match(css, /\.area-map-card\.is-loading \.area-map-frame/);
  assert.match(source, /spot\.replaceChildren\(hint, said\)/);
  // A tap zooms in before the card opens; closing it by hand goes back to the whole of Sarawak.
  assert.match(source, /map\.setView\(\[lat, lon\], Math\.max\(map\.getZoom\(\), TAP_ZOOM\)\)/);
  assert.match(source, /if \(cardOpen\) closeCard\(true\); else inspect/);
  assert.match(source, /event\.key === 'Escape' && cardOpen\) closeCard\(true\)/);
  assert.match(source, /if \(cardOpen\) map\?\.fitBounds\(SARAWAK\)/);
  for (const closer of ["closeCard();\n      paintReports();", "closeCard(); paintReports();", "closeCard();\n      if (toggles"]) {
    assert.ok(source.includes(closer), closer);
  }
});
