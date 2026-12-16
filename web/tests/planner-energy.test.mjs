import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { offlineEnergy } from '../dist/energy-offline.js';

const defaults = JSON.parse(readFileSync(new URL('../../config/appliance_defaults.json', import.meta.url)));

test('household energy distinguishes rated from already averaged refrigerator power', () => {
  for (const [name, rated, average, wh] of [['fridge', 80, 32, 768], ['freezer', 100, 40, 960]]) {
    const standard = offlineEnergy([{ name, watts: rated, hours: 24 }], defaults, 3000, true);
    const measured = offlineEnergy([{ name, watts: average, hours: 24, power_basis: 'average' }], defaults, 3000, true);
    assert.equal(standard.total_wh, wh);
    assert.equal(measured.total_wh, wh);
    assert.equal(standard.rows[0].duty_cycle, 0.4);
    assert.equal(measured.rows[0].duty_cycle, undefined);
    assert.equal(measured.rows[0].power_basis, 'average');
  }
});

test('sub-Wh rows count toward the exact planning allowance', () => {
  const led = { name: 'led light', watts: 10, hours: .001 };
  const iron = { name: 'iron', watts: 1000, hours: 3 };
  assert.equal(offlineEnergy([led], defaults, 3000, true).total_wh, .01);
  const result = offlineEnergy([iron, led], defaults, 3000, true);
  assert.equal(result.total_wh, 3000.01);
  assert.equal(result.over_allowance, true);
});
