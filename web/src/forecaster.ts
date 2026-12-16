import { element, noticeCopy, type CopyIn, type Language, type Notice, type Text } from './results.js';
import { offlineEnergy } from './energy-offline.js';

type Row = Parameters<typeof offlineEnergy>[0][number];
type Defaults = Parameters<typeof offlineEnergy>[1];
type Detail = Row & {action?: string; wh?: number};
type Answer = {
  requested?: number; excess?: number; alternative?: number; device?: string;
  fire_warning?: boolean; freed?: number; inverter_check?: boolean; nominal_watts?: number;
  code: string; name?: string; amount?: number; minutes?: number; theoretical?: number;
  delta?: number; reserve?: number; left?: number; combined?: boolean; details?: Detail[]; proposal?: Row[];
  options?: {qty: number; minutes: number; theoretical: number; code: string}[]; limited?: boolean;
};
type Turn = {
  message: string; version: number; before: number; context?: unknown; pendingQuestion?: string;
  answer?: Answer; status: string; language?: Language; notices?: Notice[];
};
// Answers that are not about a plan. They are shown as plain words, never as a result.
const CONTENT: Record<string, string> = {refused: 'content_refused', self_harm: 'support_self_harm', abuse: 'support_abuse'};
const URGENT = ['injury', 'self_harm', 'abuse'];

export function mountForecaster(items: Row[], defaults: Defaults, allowance: number, copyIn: CopyIn,
                                 commit: (rows: Row[]) => void) {
  const node = <T extends HTMLElement = HTMLElement>(k: string) => document.querySelector<T>('#ef-' + k)!;
  const text = copyIn(), t = (key: string) => text('ef_' + key);
  const log = node('log'), input = node<HTMLInputElement>('input'), send = node<HTMLButtonElement>('send');
  const clear = node<HTMLButtonElement>('clear');
  const turns: Turn[] = [];
  const history: unknown[] = [];
  let version = 0, allocated = 0, context: unknown, pending: AbortController | undefined;
  let mode = '';
  let pendingQuestion: string | undefined;
  const fmt = (n: number) => n.toLocaleString('en-MY', {maximumFractionDigits: 3});
  const wh = (n: number) => (n > 0 && n < 0.001 ? '<0.001' : fmt(n)) + ' Wh';
  const timeIn = (t: Text) => (minutes: number) => {
    const h = Math.floor(minutes / 60), m = minutes % 60;
    return [h && h + ' ' + t(h === 1 ? 'hour' : 'hours'), m && m + ' ' + t(m === 1 ? 'minute' : 'minutes')].filter(Boolean).join(' ');
  };

  function showMode() {
    node('mode').textContent = !navigator.onLine ? t('offline') : mode ? t(mode) : '';
  }
  async function loadMode() {
    if (location.hostname.endsWith('.cloudfront.net')) { mode = 'live'; showMode(); return; }
    if (location.hash !== '#energy' || !navigator.onLine || !['localhost','127.0.0.1'].includes(location.hostname)) return;
    try {
      const res = await fetch('/planner-mode', {cache:'no-store', signal: AbortSignal.timeout(4000)});
      const data = await res.json();
      if (['live','fixture','offline'].includes(data.mode)) mode = data.mode;
    } catch { mode = ''; }
    showMode();
  }
  window.addEventListener('online', () => { showMode(); void loadMode(); });
  window.addEventListener('offline', showMode);
  window.addEventListener('hashchange', loadMode);
  void loadMode();

  function button(key: string, action: () => void) {
    const b = element('button', key === 'apply' ? 'ef-primary' : 'plan-link', t(key));
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  }

  function apply(turn: Turn) {
    if (turn !== turns.at(-1) || turn.version !== version || turn.status !== 'ready' || pending) return;
    const a = turn.answer!, rows = a.proposal;
    if (!rows || rows.length > 32 || !rows.every(r => Object.hasOwn(defaults,r.name)
        && Number.isInteger(r.qty) && r.qty! > 0 && r.qty! <= 1000
        && Number.isFinite(r.hours) && r.hours! >= 0 && r.hours! <= 24
        && (r.power_basis === undefined || ['rated','average'].includes(r.power_basis))
        && Number.isFinite(r.watts) && r.watts! >= 0 && r.watts! <= 100000)) return;
    const estimate = offlineEnergy(rows,defaults,allowance,true);
    const next = estimate.total_wh ?? 0;
    if (Math.abs(allocated + a.delta! - next) > 1e-6 || estimate.over_allowance || a.left! < 0 ||
        Math.abs(allowance - next - a.reserve! - a.left!) > 1e-6) {
      turn.status = 'stale';
      render();
      return;
    }
    turn.status = 'applied';
    context = pendingQuestion = undefined;
    commit(rows.map(({name,qty,hours,watts,power_basis}) => ({name,qty,hours,watts,power_basis})));
    input.focus({preventScroll:true});
  }

  // Every word and unit comes from this turn's own language, which may differ from the page's.
  function describe(parent: HTMLElement, turn: Turn, text: Text) {
    const a = turn.answer!;
    const t = (key: string) => text('ef_' + key), time = timeIn(t);
    const label = (id: string) => {
      const key = 'appliance_' + id.replaceAll(' ', '_');
      return text(key) === key ? id : text(key);
    };
    if (CONTENT[a.code]) {
      parent.append(element('p','ef-support',text(CONTENT[a.code])));
      return;
    }
    if (a.code.startsWith('scenario_')) {
      parent.append(element('strong','ef-message',t(a.code)));
      if (a.name) parent.append(element('p','',label(a.name)));
      if (a.amount !== undefined) {
        const value = a.code.endsWith('_watts') ? fmt(a.amount) + ' W' :
          a.code === 'scenario_quantity' ? fmt(a.amount) : wh(a.amount);
        parent.append(element('strong','ef-projection',value));
      }
      if (a.minutes !== undefined) {
        const value = a.minutes === 0 ? '0 ' + t('minutes') :
          Number.isInteger(a.minutes) ? time(a.minutes) :
          (a.minutes < 0.001 ? '<0.001' : fmt(a.minutes)) + ' ' + t('minutes');
        parent.append(element('strong','ef-projection',value));
      }
      if (a.inverter_check) parent.append(element('p','ef-note',t('inverter')));
      if (a.code === 'scenario_runtime') {
        if (a.combined) parent.append(element('p','ef-warning',t('combined')));
        parent.append(element('p','ef-note',t('ordinary')));
      }
      parent.append(element('p','ef-note',t('scenario_read_only')));
      return;
    }
    const runtime = a.code === 'runtime';
    if (a.inverter_check) {
      parent.append(element('strong','ef-message',t('inverter')));
      if (a.nominal_watts !== undefined)
        parent.append(element('p','',t('nominal_load') + ' · ' + fmt(a.nominal_watts) + ' W'));
      if (a.delta !== undefined && a.delta > 0)
        parent.append(element('p','',t('estimated_use') + ' · ' + wh(a.delta)));
    }
    const title = a.inverter_check && a.code === 'fits' ? t('energy_only') : runtime ? time(a.minutes!) : a.code === 'full' ? text('plan_limit') : t(a.code);
    if (a.code === 'options' && a.options && a.name) {
      parent.append(element('strong','ef-message',t('options')));
      for (const option of a.options) {
        const line = element('div','ef-option');
        line.append(element('span','',option.qty + ' × ' + label(a.name)),
          element('strong','',option.minutes > 0 ? time(option.minutes) : t(option.code === 'short' ? 'short' : 'none')));
        parent.append(line);
      }
      if (a.limited) parent.append(element('p','ef-note',t('limited')));
      parent.append(element('p','ef-note',t('ordinary')),element('p','ef-note',t('combined')));
      return;
    }
    if (a.code === 'duration' && a.name) {
      const question = a.name === 'rice cooker' ? t('cook_duration') : t('duration_named').replace('{name}', label(a.name));
      parent.append(element('strong','ef-message',question));
      return;
    }
    const numerical = runtime || a.code === 'short';
    if (runtime) parent.append(element('p','ef-note',t('runtime_estimate')));
    parent.append(element('strong',numerical?'ef-result':'ef-message',title));
    if (a.code === 'horizon' && a.requested !== undefined) {
      parent.append(element('p','',t('time_over').replace('{energy}',wh(a.requested)).replace('{time}',time(Math.round(a.excess!*60)))));
      if (a.alternative !== undefined && a.device)
        parent.append(element('p','',t('alternative') + ' · ' + label(a.device) + ' · ' + (a.alternative ? time(Math.floor(a.alternative*60)) : '0 h')));
    }
    if (a.amount !== undefined && !a.name && ['balance','allocated'].includes(a.code))
      parent.append(element('strong','ef-projection',wh(a.amount)));
    if (a.fire_warning) parent.append(element('p','',text('fire_call_999')));
    if (a.code === 'saving_shortfall' && a.amount !== undefined)
      parent.append(element('p','',t('shortfall') + ' · ' + wh(a.amount)));
    if (a.name) parent.append(element('p','',label(a.name) + (a.amount !== undefined ? ' · ' + wh(a.amount) : '')));
    if (!a.details) return;
    if (a.code === 'none' && a.theoretical) parent.append(element('p','',t('limited')));
    const details = element('details');
    details.append(element('summary','',t('details')));
    let shownReserve = false;
    let shownRuntime = false;
    const ordered = runtime ? [...a.details].sort((x,y) => (x.action === 'reserve' ? 2 : x.hours === null ? 1 : 0) - (y.action === 'reserve' ? 2 : y.hours === null ? 1 : 0)) : a.details;
    for (const r of ordered) {
      const action = !r.action ? '' : r.action === 'use' && r.hours === null ? t('runtime') : t(r.action);
      const span = r.hours ? (r.hours*60 < 1 ? t('short') : time(Math.round(r.hours*60))) : '';
      const duration = span ? ' · ' + span : r.hours === 0 ? ' · ' + t('tiny') : '';
      const desc = [action, (r.qty ?? 1) + ' × ' + label(r.name) + duration, r.wh === undefined ? '' : wh(r.wh)].filter(Boolean);
      if (runtime && r.hours === null && r.action === 'use' && !shownRuntime) {
        parent.append(element('p','ef-group',t('together')));
        shownRuntime = true;
      }
      if (r.action === 'reserve' && a.code !== 'over' && !shownReserve) {
        parent.append(element('p','ef-group',t('ready_for_later')));
        shownReserve = true;
      }
      const line = r.action === 'reserve' && a.code !== 'over' && r.name === 'rice cooker' && r.qty === 1
        ? t('rice') + ' ' + span + (r.wh === undefined ? '' : ' · ' + wh(r.wh)) : runtime && r.action === 'use' && r.hours === null
          ? (r.qty ?? 1) + ' × ' + label(r.name) : desc.join('  ·  ');
      parent.append(element('p','ef-line',line));
      if (r.watts) {
        const cycle = defaults[r.name].duty_cycle;
        details.append(element('p','',label(r.name) + ' · ' + fmt(r.watts) + ' W' +
          (r.power_basis === 'average' ? ' · ' + text('energy_average') : cycle ? ' · ' + text('energy_duty').replace('{pct}',fmt(cycle*100)) : '')));
      }
    }
    if (runtime && a.theoretical! > a.minutes!) {
      parent.append(element('p','',t('limited')));
      details.append(element('p','',t('max') + ' · ' + time(a.theoretical!)));
    }
    if (a.left !== undefined) {
      const bar = element('div','ef-bar');
      bar.setAttribute('aria-hidden','true');
      const amounts: [string,number][] = [['current',turn.before + Math.min(a.delta!,0)],
        ['extra',Math.max(0,a.delta!)],['reserve',a.reserve!],['left',Math.max(0,a.left)]];
      for (const [key,n] of amounts) {
        const part = element('span','ef-' + key);
        part.style.flexGrow = String(n);
        bar.append(part);
        if (n > 0) {
          const entry = element('p','ef-key',t(runtime && key === 'left' ? 'before_runtime' : key) + ' · ' + wh(n));
          entry.prepend(element('span','ef-' + key));
          details.append(entry);
        }
      }
      const released = a.freed ?? -a.delta!;
      if (released > 0) parent.append(element('p','',t('released') + ' · ' + wh(released)));
      if (a.details.some(d=>d.action==='reserve') && !a.reserve) parent.append(element('p','',t('hold')));
      if (a.reserve && a.code !== 'over' && !a.details.some(d=>d.action==='reserve'))
        parent.append(element('p','',t('saved') + ' · ' + wh(a.reserve)));
      if (a.proposal && a.reserve) parent.append(element('p','',t('only')));
      if (!runtime && a.code !== 'short' && a.code !== 'none') {
        if (a.left >= 0) {
          const key = a.left === 0 ? 'depleted' : a.left > allowance/2 ? 'yes' : a.left < allowance/2 ? 'low' : 'half';
          if (key === 'depleted') parent.append(element('p','',t(key)));
          details.append(bar);
        } else parent.append(element('p','',t('revise')));
        const pct = Math.round(Math.abs(a.left) / allowance * 100);
        parent.append(element('strong','ef-projection',t(a.left < 0 ? 'shortfall' : 'left') +
          ' · ' + wh(Math.abs(a.left))));
        details.append(element('p','',t(a.left < 0 ? 'shortfall' : 'left') + ' · ' + (pct === 0 && a.left ? '<1' : pct) + '%'));
      }
    }
    if (a.combined) parent.append(element('p','ef-warning',t('combined')));
    parent.append(element('p','ef-note',t('ordinary')),details);
  }

  function render() {
    log.replaceChildren();
    log.hidden = clear.hidden = !turns.length;
    send.disabled = !!pending;
    showMode();
    for (const turn of turns) {
      const latest = turn === turns.at(-1);
      const panel = element('div','ef-answer');
      log.append(element('p','ef-question',turn.message),panel);
      if (turn.status === 'ready') {
        const language = turn.language ?? document.documentElement.lang as Language;
        let borrowed = false;
        const copy = copyIn(language,() => { borrowed = true; });
        const notice = (item: Notice) => {
          const words = noticeCopy(item,language,copy);
          if (words) panel.append(element('p',URGENT.includes(item.code) ? 'ef-notice ef-urgent' : 'ef-notice',words));
        };
        panel.lang = language;
        turn.notices?.filter(item => !URGENT.includes(item.code)).forEach(notice);
        if (turn.answer?.proposal) panel.append(element('span','ef-caption',copy('ef_preview')));
        describe(panel,turn,copy);
        turn.notices?.filter(item => URGENT.includes(item.code)).forEach(notice);
        if (borrowed) notice({code:'iban_partial'});
      } else panel.append(element('p','ef-status',t(turn.status)));
      if (!latest) continue;
      const actions = element('div','ef-controls');
      if (turn.status === 'ready' && turn.answer?.proposal) actions.append(button('apply',() => apply(turn)));
      if (['stale','error','offline'].includes(turn.status)) actions.append(button('retry',() => {
        turns.pop();
        void ask(turn.message,turn.context,turn.pendingQuestion);
      }));
      if (['pending','ready'].includes(turn.status)) actions.append(button('cancel',() => {
        pending?.abort();
        pending = undefined;
        turn.status = 'cancelled';
        history.length = 0;
        context = pendingQuestion = undefined;
        render();
        input.focus();
      }));
      if (actions.childElementCount) panel.append(actions);
    }
    log.scrollTop = log.scrollHeight;
  }

  async function ask(message: string, previous?: unknown, clarification?: string) {
    if (pending || !message) return;
    const id = crypto.randomUUID();
    const turn: Turn = {message,version,before:allocated,context:previous,pendingQuestion:clarification,status:'pending'};
    const controller = new AbortController();
    pending = controller;
    turns.push(turn);
    if (turns.length > 6) turns.shift();
    render();
    const timer = setTimeout(() => controller.abort(),24000);
    try {
      if (!navigator.onLine) throw Error();
      const response = await fetch('/energy-plan',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
        signal:controller.signal,body:JSON.stringify({id,version,language:document.documentElement.lang,
          rows:items,history,context:previous,pending_question:clarification,message})});
      if (response.status === 400) {
        // Give the words back for editing instead of losing them.
        const problem = await response.json().catch(() => null);
        if (pending === controller && problem?.notices?.some((item: Notice) => item.code === 'input_too_long')) {
          turns.pop();
          if (!input.value) input.value = message;
          node('length').textContent = t('overlength');
          return;
        }
      }
      if (!response.ok) throw Error();
      const data = await response.json();
      if (pending !== controller || turn.version !== version) return;
      if (data.id !== id || data.version !== version || data.status !== 'complete' ||
          !['fixture','live'].includes(data.mode) || !data.result?.code) throw Error();
      mode = data.mode;
      turn.answer = data.result;
      turn.notices = Array.isArray(data.notices) ? data.notices : [];
      if (['en','ms','iba'].includes(data.response_language)) turn.language = data.response_language;
      turn.status = data.result.code === 'cancel' ? 'cancelled' : 'ready';
      context = data.context ?? undefined;
      if (data.result.code === 'cancel') history.length = 0;
      if (context && ['fits','budget','runtime','none','short','over'].includes(data.result.code)) {
        if (JSON.stringify(history.at(-1)) !== JSON.stringify(context)) history.push(context);
        if (history.length > 4) history.splice(1, 1);
      }
      pendingQuestion = typeof data.pending_question === "string" ? data.pending_question : undefined;
    } catch {
      if (pending === controller) turn.status = navigator.onLine ? 'error' : 'offline';
    } finally {
      clearTimeout(timer);
      if (pending === controller) {
        pending = undefined;
        render();
        if (log.lastElementChild) {
          const last = log.lastElementChild as HTMLElement;
          if (last.offsetHeight > log.clientHeight) log.scrollTop -= last.offsetHeight - log.clientHeight;
          log.scrollIntoView({block:'nearest'});
        }
      }
    }
  }

  function validInput() {
    const tooLong = Array.from(input.value).length > 500;
    const blank = input.value.length > 0 && !input.value.trim();
    node('length').textContent = t(tooLong ? 'overlength' : blank ? 'blank' : 'limit');
    input.setCustomValidity(tooLong ? t('overlength') : blank ? t('blank') : '');
    return !tooLong && !blank;
  }
  input.addEventListener('input', validInput);
  node('form').addEventListener('submit',event => {
    event.preventDefault();
    if (pending || !validInput() || !input.value.trim()) return;
    const question = input.value.trim();
    input.value = '';
    input.blur();
    void ask(question,context,pendingQuestion);
  });
  clear.addEventListener('click',() => {
    pending?.abort();
    pending = context = pendingQuestion = undefined;
    history.length = 0;
    turns.length = 0;
    render();
    input.focus();
  });
  return (total: number, changed: boolean) => {
    allocated = total;
    if (changed) {
      version++;
      history.length = 0;
      pending?.abort();
      pending = context = pendingQuestion = undefined;
      for (const turn of turns) {
        turn.context = turn.pendingQuestion = undefined;
        if (!['cancelled','applied'].includes(turn.status)) turn.status = 'stale';
      }
    }
    const display = node('balance');
    display.classList.toggle('plan-over',total > allowance);
    display.querySelector('strong')!.textContent = wh(Math.abs(allowance - total));
    display.querySelector('span')!.textContent = t(total > allowance ? 'excess' : 'available');
    render();
  };
}
