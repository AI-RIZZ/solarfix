import { mountForecaster } from './forecaster.js';
import { allocationBar, applianceArt, mountHousehold } from './household.js';
import { offlineEnergy } from './energy-offline.js';
import { element, type CopyIn, type Text } from './results.js';

type Device = Parameters<typeof offlineEnergy>[0][number];

const paths: Record<string, string> = {
  edit: 'M6 26l2-7L22 5l5 5-14 14zM18 9l5 5M18 26h9',
  remove: 'M5 9h22m-18 0 1 18h12l1-18m-10 0V5h6v4m-5 5v8m4-8v8',
};

function glyph(name: string) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'plan-icon');
  svg.setAttribute('viewBox', '0 0 32 32');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', paths[name] ?? '');
  svg.append(path);
  return svg;
}

/** A separate, in-memory view over the original offline calculation. */
export function mountPlanner(defaults: Parameters<typeof offlineEnergy>[1], allowance: number, text: Text, copyIn: CopyIn) {
  const get = <T extends Element = HTMLElement>(id: string) => document.querySelector<T>(`#plan-${id}`)!;
  const editor = get<HTMLDialogElement>('editor');
  const form = editor.querySelector('form')!;
  const qty = get<HTMLInputElement>('qty'), watts = get<HTMLInputElement>('watts');
  const hours = get<HTMLInputElement>('hours'), slider = get<HTMLInputElement>('slider');
  const fields = [qty, watts, hours];
  const items: Device[] = [];
  const limit = 32;
  const entry = get<HTMLSelectElement>('entry');
  const renderHousehold = mountHousehold(get('room'), get('segments'), editGroup);
  const picks = new Map<string, { main: HTMLButtonElement; add: HTMLButtonElement; rating: HTMLElement; badge: HTMLElement; operation: HTMLElement }>();
  let name = '';
  let editing = -1;
  const label = (id: string) => {
    const key = 'appliance_' + id.replaceAll(' ', '_');
    return text(key) === key ? id : text(key);
  };
  const fmt = (value: number) => value.toLocaleString('en-MY', { maximumFractionDigits: 10 });
  const duty = () => text('energy_cycles');
  const basis = get<HTMLSelectElement>('basis');
  basis.addEventListener('change', () => {
    get('duty').textContent = basis.value === 'average' ? text('energy_average') : duty();
    preview();
  });
  const draft = (): Device => ({ name, qty: qty.valueAsNumber, watts: watts.valueAsNumber, hours: hours.valueAsNumber,
    ...(basis.value === 'average' ? { power_basis: 'average' as const } : {}) });
  const balance = (total: number) => total === allowance ? text('plan_at_limit')
    : text(total > allowance ? 'plan_over' : 'plan_left').replace('{amount}', fmt(Math.abs(allowance - total)));

  const catalogue = get<HTMLDialogElement>('catalogue');
  const forecast = mountForecaster(items,defaults,allowance,copyIn, rows => {
    items.splice(0,items.length,...rows);
    renderPlan(true);
  });
  get('open').addEventListener('click', () => {
    if (!catalogue.open) catalogue.showModal();
  });
  for (const key of ['dismiss','done']) get(key).addEventListener('click', () => catalogue.close());
  window.addEventListener('hashchange', () => {
    if (editor.open) editor.close();
    if (catalogue.open) catalogue.close();
  });

  function validate(input: HTMLInputElement) {
    const error = document.getElementById(input.id + '-error')!;
    error.hidden = input.validity.valid;
    input.setAttribute('aria-invalid', String(!error.hidden));
    error.textContent = error.hidden ? '' : input === qty ? text('plan_invalid_qty')
      : text('plan_invalid').replace('{min}', input.min).replace('{max}', input.max);
  }

  function preview() {
    slider.value = hours.value || '0';
    const summary = get('preview');
    summary.replaceChildren();
    if (fields.some(field => !field.validity.valid)) {
      if (hours.validity.valueMissing) summary.textContent = text('plan_enter_hours');
      return;
    }
    const projected = items.slice();
    const index = editing >= 0 ? editing : items.length;
    projected[index] = draft();
    const estimate = offlineEnergy(projected, defaults, allowance, true);
    if (estimate.total_wh === null) return;
    summary.append(element('span', '', text('plan_preview')), element('strong', '', fmt(estimate.rows[index].wh!) + ' Wh'));
    const remaining = element('span', 'plan-remaining', balance(estimate.total_wh));
    remaining.classList.toggle('plan-over', !!estimate.over_allowance);
    summary.append(remaining);
  }

  function editGroup(id: string) {
    open(id, items.findIndex(item => item.name === id), true);
  }

  // Duplicate entries may have different hours or power. Never merge their inputs.
  function open(id: string, index = -1, fromGroup = false) {
    if (editor.open) return;
    entry.replaceChildren();
    if (fromGroup) items.forEach((row, i) => {
      if (row.name !== id) return;
      entry.add(new Option(`#${i + 1} · ${row.qty ?? 1} × ${fmt(row.watts!)} W × ${fmt(row.hours!)} h`, String(i)));
    });
    get('entries').hidden = entry.length < 2;
    loadEntry(id, index);
    editor.showModal();
  }
  entry.addEventListener('change', () => loadEntry(name, Number(entry.value)));

  function loadEntry(id: string, index: number) {
    name = id;
    editing = index;
    const initial = items[index] ?? defaults[name];
    qty.value = String(items[index]?.qty ?? 1);
    watts.value = String(initial.watts ?? '');
    hours.value = String(initial.hours ?? '');
    for (const field of fields) {
      field.removeAttribute('aria-invalid');
      document.getElementById(field.id + '-error')!.hidden = true;
    }
    get('name').replaceChildren(applianceArt(name), label(name));
    const average = items[index]?.power_basis === 'average';
    const cycle = defaults[name].duty_cycle;
    basis.value = average ? 'average' : 'rated';
    get('basis-label').hidden = !cycle && !average;
    get('duty').hidden = !cycle && !average;
    get('duty').textContent = average ? text('energy_average') : cycle ? duty() : '';
    form.querySelector('button[type=submit]')!.textContent = text(index < 0 ? 'offline_add_appliance' : 'save');
    preview();
  }

  function action(icon: string, caption: string, handler: () => void) {
    const button = element('button', 'plan-tool');
    button.type = 'button';
    button.title = caption;
    button.setAttribute('aria-label', caption);
    button.append(glyph(icon));
    button.addEventListener('click', handler);
    return button;
  }

  function focusRow(index: number) {
    const row = get('rows').children[Math.min(index, items.length - 1)];
    if (row) row.querySelector('button')?.focus();
    else get('open').focus();
  }

  function renderPlan(changed = false) {
    const result = offlineEnergy(items, defaults, allowance, true);
    const total = result.total_wh;
    forecast(total ?? 0,changed);
    get('guide').hidden = !items.length;
    get('selection').textContent = balance(total ?? 0);
    const gauge = get('value');
    const value = fmt(result.percentage ?? 0) + '%';
    gauge.textContent = value;
    gauge.classList.toggle('plan-small', value.length >= 6);
    gauge.classList.toggle('plan-long', value.length >= 9);
    gauge.style.setProperty('--digits', String(value.length));
    get('total').textContent = text('plan_used').replace('{used}', fmt(total ?? 0)).replace('{allowance}', fmt(allowance));
    get('balance').textContent = balance(total ?? 0);
    gauge.closest('.plan-gauge')!.classList.toggle('plan-above', !!result.over_allowance);
    renderHousehold(result, id => text('plan_edit') + ' ' + label(id));
    get('rows').replaceChildren();
    result.rows.forEach((row, i) => {
      const item = element('li');
      item.dataset.row = row.name;
      const info = element('div');
      const title = label(row.name);
      info.append(element('strong', '', title), element('span', '', `${row.qty ?? 1} × ${fmt(row.watts!)} W × ${fmt(row.hours!)} h`));
      if (row.power_basis === 'average') info.append(element('span', '', text('energy_average')));
      else if (row.duty_cycle) info.append(element('span', '', duty()));
      const percentage = 100 * row.wh! / allowance;
      const amount = element('div', 'plan-amount');
      const share = percentage > 0 && percentage < .05 ? '<0.1' : fmt(Math.round(percentage * 10) / 10);
      amount.append(element('strong', '', fmt(row.wh!) + ' Wh'), element('span', '', share + '%'));
      item.append(applianceArt(row.name), info, amount,
        action('edit', text('plan_edit') + ' ' + title, () => open(row.name, i)),
        action('remove', text('remove') + ' ' + title, () => {
          items.splice(i, 1);
          renderPlan(true);
          focusRow(i);
        }));
      item.append(allocationBar(row.name, percentage));
      get('rows').append(item);
    });
    get('empty').hidden = !!items.length;
    const subtotal = get('subtotal');
    subtotal.hidden = total === null;
    if (total !== null) {
      subtotal.replaceChildren(element('strong', '', text('energy_total')), element('strong', '', fmt(total) + ' Wh'),
        element('span', 'plan-remaining', balance(total)));
      subtotal.classList.toggle('plan-over', !!result.over_allowance);
    }
    for (const key of ['reset', 'note']) get(key).hidden = !items.length;
    get('limit').hidden = items.length < limit;
    for (const [id, { main, add, rating, badge, operation }] of picks) {
      const group = items.filter(item => item.name === id);
      const count = group.reduce((sum, item) => sum + (item.qty ?? 1), 0);
      const powers = group.map(row => row.watts!);
      const low = count ? Math.min(...powers) : defaults[id].watts!;
      const high = count ? Math.max(...powers) : low;
      rating.textContent = (low === high ? fmt(low) : fmt(low) + '–' + fmt(high)) + ' W';
      main.disabled = !count && items.length >= limit;
      add.disabled = items.length >= limit;
      add.hidden = !count;
      badge.hidden = !count;
      badge.textContent = '×' + count;
      badge.classList.toggle('wide-count', count >= 100);
      operation.textContent = text(count ? 'plan_edit' : 'offline_add_appliance');
      main.parentElement!.classList.toggle('picked', !!count);
    }
  }

  function render() {
    get('options').replaceChildren();
    picks.clear();
    for (const id of Object.keys(defaults)) {
      const tile = element('div', 'plan-tile');
      const main = element('button', 'plan-pick');
      main.type = 'button';
      main.dataset.appliance = id;
      main.setAttribute('aria-haspopup', 'dialog');
      const rating = element('small');
      const badge = element('b', 'plan-count');
      const operation = element('span', 'sr-only');
      main.append(operation, applianceArt(id), element('span', '', label(id)), rating, badge);
      main.addEventListener('click', () => items.some(row => row.name === id) ? editGroup(id) : open(id));
      const add = element('button', 'plan-add', '+');
      add.type = 'button';
      add.setAttribute('aria-haspopup', 'dialog');
      add.title = text('offline_add_appliance') + ' · ' + label(id);
      add.setAttribute('aria-label', add.title);
      add.addEventListener('click', () => open(id));
      picks.set(id, { main, add, rating, badge, operation });
      tile.append(main, add);
      get('options').append(tile);
    }
    renderPlan();
  }

  for (const input of fields) {
    input.addEventListener('input', () => {
      if (input.hasAttribute('aria-invalid')) validate(input);
      preview();
    });
    input.addEventListener('blur', () => validate(input));
  }
  slider.addEventListener('input', () => {
    hours.value = slider.value;
    validate(hours);
    preview();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (!editor.open) return;
    fields.forEach(validate);
    const invalid = fields.find(input => !input.validity.valid);
    if (invalid) return invalid.focus();
    if (editing >= 0) items[editing] = draft();
    else if (items.length < limit) items.push(draft());
    editor.close();
    renderPlan(true);
    if (catalogue.open) return;
    if (editing >= 0 && entry.length === 0) focusRow(editing);
    else if (editing < 0 && items.length === limit) get('list').focus();
  });
  get('close').addEventListener('click', () => editor.close());

  get('reset').addEventListener('click', () => {
    if (!window.confirm(text('ef_reset'))) return;
    items.length = 0;
    renderPlan(true);
    focusRow(0);
  });
  render();
  return render;
}
