import { element, renderEnergy, type Energy, type Text } from './results.js';

type Defaults = Record<string, { watts?: number; hours?: number; duty_cycle?: number; estimated?: boolean }>;
type Appliance = { name: string; watts: number | null; hours: number | null; estimated?: boolean; qty?: number; power_basis?: 'rated' | 'average' };
type Aliases = Record<string, string[] | Record<string, boolean>>;
type Fixed = { value: bigint; places: number };

function fixed(value: number): Fixed {
  const [digits, exponent = '0'] = String(value).split('e');
  const [whole, fraction = ''] = digits.split('.');
  const coefficient = BigInt(whole + fraction);
  const places = fraction.length - Number(exponent);
  return places < 0 ? { value: coefficient * 10n ** BigInt(-places), places: 0 } : { value: coefficient, places };
}

function asNumber({ value, places }: Fixed): number {
  return Number(`${value}e-${places}`);
}

export function offlineEnergy(appliances: Appliance[], defaults: Defaults, allowance: number, precise = false): Energy {
  const exact: Fixed[] = [];
  const rows = appliances.map(appliance => {
    const name = appliance.name.trim().toLowerCase().replace(/\s+/g, ' ');
    const standard = defaults[name];
    const watts = appliance.watts ?? standard?.watts ?? null;
    const hours = appliance.hours ?? standard?.hours ?? null;
    const duty = appliance.power_basis === 'average' ? 1 : standard?.duty_cycle ?? 1;
    const qty = appliance.qty ?? 1;
    const usesDefault = appliance.watts === null && watts !== null || appliance.hours === null && hours !== null || duty !== 1;
    const estimated = Boolean(appliance.estimated || (usesDefault && standard?.estimated));
    let wh = null;
    if (standard && watts !== null && hours !== null) {
      const a = fixed(watts), b = fixed(hours), c = fixed(duty);
      const places = a.places + b.places + c.places;
      const value = BigInt(qty) * a.value * b.value * c.value;
      const divisor = 10n ** BigInt(places);
      const precision = precise ? 6 : 0;
      const rounded = (2n * value * 10n ** BigInt(precision) + divisor) / (2n * divisor);
      const cost = { value: precise && value > 0n && rounded === 0n ? 1n : rounded, places: precision };
      exact.push(cost);
      wh = asNumber(cost);
    }
    return { name: standard ? name : appliance.name.trim(), watts, hours, wh, estimated,
      ...(qty !== 1 ? { qty } : {}), ...(appliance.power_basis === 'average' ? { power_basis: appliance.power_basis } : {}), ...(duty !== 1 ? { duty_cycle: duty } : {}) };
  });
  if (!rows.length || exact.length !== rows.length) {
    return { rows, allowance_wh: allowance, total_wh: null, percentage: null, over_allowance: null,
      ...(exact.length ? { known_total_wh: exact.reduce((sum, row) => sum + asNumber(row), 0) } : {}) };
  }
  const places = Math.max(...exact.map(row => row.places));
  const value = exact.reduce((sum, row) => sum + row.value * 10n ** BigInt(places - row.places), 0n);
  const denominator = BigInt(allowance) * 10n ** BigInt(places);
  const roundedTenths = (value * 2000n + denominator) / (2n * denominator);
  return { rows, allowance_wh: allowance, total_wh: asNumber({ value, places }),
    percentage: Number(roundedTenths) / 10, over_allowance: value > denominator };
}

export function mountOfflineEstimate(target: HTMLElement, defaults: Defaults, allowance: number, text: Text, aliases: Aliases = {}): () => void {
  const selected: Appliance[] = [];
  const heading = element('h3', '', text('energy_screen'));
  const label = element('p', 'table-caption', text('offline_estimate'));
  const table = element('div');
  const form = element('form', 'offline-energy-form');
  const chooser = element('select');
  const aliasLookup = new Map(Object.entries(aliases).flatMap(([name, values]) => Array.isArray(values)
    ? values.map(alias => [alias, name] as const) : []));
  for (const name of Object.keys(defaults)) {
    const key = `appliance_${name.replaceAll(' ', '_')}`;
    const copy = text(key);
    const option = element('option', '', copy === key ? name : copy);
    option.value = name;
    chooser.append(option);
  }
  const appliance = element('label', 'field', text('offline_appliance'));
  appliance.append(chooser);
  const wattsInput = element('input');
  const hoursInput = element('input');
  const qtyInput = element('input');
  chooser.name = 'offline_appliance'; wattsInput.name = 'offline_watts'; hoursInput.name = 'offline_hours'; qtyInput.name = 'offline_quantity';
  qtyInput.type = 'number'; qtyInput.min = '1'; qtyInput.max = '1000'; qtyInput.step = '1'; qtyInput.inputMode = 'numeric';
  qtyInput.defaultValue = '1';
  for (const [input, max] of [[wattsInput, '100000'], [hoursInput, '24']] as const) {
    input.type = 'number'; input.min = '0'; input.max = max; input.step = 'any'; input.inputMode = 'decimal';
  }
  const watts = element('label', 'field', text('offline_watts')); watts.append(wattsInput);
  const hours = element('label', 'field', text('offline_hours')); hours.append(hoursInput);
  const quantity = element('label', 'field', text('offline_quantity')); quantity.append(qtyInput);
  const add = element('button', 'demo-button', text('offline_add_appliance'));
  const clear = element('button', 'text-button', text('reset'));
  clear.type = 'button';
  function render(): void {
    heading.textContent = text('energy_screen');
    label.textContent = text('offline_estimate');
    add.textContent = text('offline_add_appliance');
    clear.textContent = text('reset');
    appliance.firstChild!.textContent = text('offline_appliance');
    watts.firstChild!.textContent = text('offline_watts');
    hours.firstChild!.textContent = text('offline_hours');
    quantity.firstChild!.textContent = text('offline_quantity');
    for (const option of chooser.options) {
      const key = `appliance_${option.value.replaceAll(' ', '_')}`;
      const copy = text(key);
      option.textContent = copy === key ? option.value : copy;
    }
    table.replaceChildren();
    if (selected.length) table.append(renderEnergy(offlineEnergy(selected, defaults, allowance), text, null));
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (selected.length >= 32) return;
    selected.push({ name: aliasLookup.get(chooser.value) ?? chooser.value, qty: qtyInput.valueAsNumber || 1,
      watts: wattsInput.value ? wattsInput.valueAsNumber : null,
      hours: hoursInput.value ? hoursInput.valueAsNumber : null });
    form.reset();
    render();
  });
  clear.addEventListener('click', () => { selected.length = 0; form.reset(); render(); });
  form.append(appliance, quantity, watts, hours, add, clear);
  target.append(heading, label, form, table);
  return render;
}
