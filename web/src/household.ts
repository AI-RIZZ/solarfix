import { element, type Energy } from './results.js';

// Positions use the interior's viewBox. Each model ends on a support surface.
// Label centres can move independently to reserve space for large quantities.
type Model = [symbol: string, x: number, y: number, width: number, height: number,
  badgeX: number, badgeY: number, color: string];
const models: Record<string, Model> = {
  'led light': ['light', 421, 24, 69, 86, 527, 65, '#ffcf64'],
  fridge: ['fridge', 65, 91, 108, 193, 124, 59, '#75c8b4'],
  'rice cooker': ['rice', 211, 148, 86, 71, 242, 109, '#f89d68'],
  kettle: ['kettle', 318, 144, 73, 75, 364, 106, '#93c9e8'],
  tv: ['tv', 597, 118, 145, 102, 657, 85, '#d9bded'],
  speaker: ['speaker', 759, 128, 58, 93, 789, 90, '#aaca72'],
  fan: ['fan', 433, 187, 112, 180, 492, 150, '#ffe8a9'],
  freezer: ['freezer', 18, 341, 150, 108, 94, 313, '#6cadd3'],
  iron: ['iron', 215, 319, 100, 57, 265, 284, '#ffa9a3'],
  'phone charger': ['phone', 673, 305, 94, 71, 709, 269, '#c5de91'],
};
const ns = 'http://www.w3.org/2000/svg';
export function applianceArt(id: string) {
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'plan-art');
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#bil-' + models[id][0]);
  svg.append(use);
  return svg;
}

export function allocationBar(id: string, percentage: number) {
  const track = element('div', 'plan-track');
  const fill = element('div');
  fill.style.backgroundColor = models[id][7];
  fill.style.width = Math.min(percentage, 100) + '%';
  track.append(fill);
  return track;
}

export function mountHousehold(room: HTMLElement, ring: Element, edit: (id: string) => void) {
  // Keep controls and arcs in place between changes for focus and transitions.
  const slots = Object.entries(models).map(([id, model]) => {
    const [, x, y, width, height, bx, by, color] = model;
    const button = element('button', 'room-object');
    button.type = 'button';
    button.dataset.device = id;
    button.setAttribute('aria-haspopup', 'dialog');
    button.style.left = (x + width / 2) / 9 + '%';
    button.style.top = (y + height / 2) / 460 * 100 + '%';
    button.style.width = width / 9 + '%';
    button.style.height = height / 460 * 100 + '%';
    const badge = element('span', 'room-quantity');
    // Enlarge small hit areas without changing the illustrated footprint.
    const art = applianceArt(id);
    art.style.width = width / 9 + 'cqw';
    art.style.height = height / 9 + 'cqw';
    badge.style.left = `calc(50% + ${(bx - x - width / 2) / 9}cqw)`;
    badge.style.top = `calc(50% + ${(by - y - height / 2) / 9}cqw)`;
    button.append(art, badge);
    button.addEventListener('click', () => edit(id));
    room.append(button);

    const arc = document.createElementNS(ns, 'circle');
    for (const [key, value] of Object.entries({
      cx: '110', cy: '110', r: '89', pathLength: '100', stroke: color, 'stroke-width': '17',
    })) arc.setAttribute(key, value);
    ring.append(arc);
    return { id, button, badge, arc };
  });

  // Pointing to a row or object links its colour to the segment, even when
  // several entries share the same appliance type.
  const view = room.closest('section')!;
  function highlight(target: EventTarget | null) {
    const node = target instanceof Element
      ? target.closest<HTMLElement>('[data-device],[data-row],[data-appliance]') : null;
    const id = node?.dataset.device ?? node?.dataset.row ?? node?.dataset.appliance;
    for (const slot of slots) {
      const active = slot.id === id && !slot.button.disabled;
      slot.button.classList.toggle('plan-highlight', active);
      slot.arc.classList.toggle('plan-highlight', active);
    }
  }
  for (const type of ['pointerover', 'focusin']) {
    view.addEventListener(type, event => highlight(event.target));
  }
  view.addEventListener('pointerleave', () => highlight(document.activeElement));
  view.addEventListener('focusout', () => highlight(null));

  return (energy: Energy, caption: (id: string) => string) => {
    let start = 0;
    // Above the allowance, divide a full circle by each type's share of the
    // actual estimate. The ledger always reports the share of the allowance.
    const scale = Math.max(energy.total_wh ?? 0, energy.allowance_wh);
    const nonzero = new Set(energy.rows.filter(row => row.wh).map(row => row.name));
    for (const {id, button, badge, arc} of slots) {
      const rows = energy.rows.filter(row => row.name === id);
      const count = rows.reduce((sum, row) => sum + (row.qty ?? 1), 0);
      const wh = rows.reduce((sum, row) => sum + (row.wh ?? 0), 0);
      button.disabled = count === 0;
      button.setAttribute('aria-label', caption(id) + ' ×' + count);
      button.title = caption(id);
      const next = count > 1 ? '×' + count : '';
      if (badge.textContent !== next) {
        badge.textContent = next;
        badge.classList.toggle('large-count', count >= 100);
        if (next && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
          badge.animate?.([{scale: '1.16'}, {scale: '1'}], {duration: 210});
        }
      }
      const share = 100 * wh / scale;
      const gap = nonzero.size > 1 ? Math.min(.48, share * .08) : 0;
      arc.setAttribute('stroke-dasharray', (share - gap) + ' 100');
      arc.setAttribute('stroke-dashoffset', String(-start));
      start += share;
    }
  };
}
