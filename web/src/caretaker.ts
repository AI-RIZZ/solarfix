import { actionKeys, diagnosisLabel, element, formatCaretakerReport, photoObservations, type ReportFacts, type Result, type Text } from './results.js';

export function caretakerNumber(input: string): string | null {
  const number = input.trim().replace(/[ .()\-]/g, '');
  return /^\+[1-9]\d{6,14}$/.test(number) ? number : null;
}

function limit(text: string, length: number): string {
  const codepoints = Array.from(text);
  return codepoints.length <= length ? text : `${codepoints.slice(0, length - 1).join('')}…`;
}

export function smsReport(result: Result, facts: ReportFacts, text: Text): string {
  const title = diagnosisLabel(result, text);
  const action = actionKeys(result).map(text).join(' ');
  const priority = text(result.technician_report?.priority ?? result.priority ?? 'normal');
  const fixed = `${title}. ${action} ${text('report_priority')}: ${priority}.`;
  const location = limit(result.technician_report?.location || facts.location || text('missing'), 48);
  const observation = photoObservations(result)[0];
  const available = 299 - Array.from(`${location}: ${fixed} `).length;
  const ending = observation && available > 8 ? ` ${limit(observation, available)}` : '';
  return limit(`${location}: ${fixed}${ending}`, 299);
}

export function smsLink(number: string, body: string, iphone: boolean): string {
  return `sms:${number}${iphone ? '&' : '?'}body=${encodeURIComponent(body)}`;
}

export function mountCaretaker(text: Text, changed: () => void) {
  const dialog = document.querySelector<HTMLDialogElement>('#caretaker-dialog')!;
  const form = dialog.querySelector('form')!;
  const input = dialog.querySelector('input')!;
  const error = dialog.querySelector<HTMLElement>('#caretaker-phone-error')!;
  let number: string | null = null;
  try { number = caretakerNumber(localStorage.getItem('solarfix.caretaker') ?? ''); }
  catch { /* External link options remain available without saving a contact. */ }

  const open = () => {
    input.value = number ?? '';
    error.hidden = true;
    dialog.showModal();
  };
  function save(value: string | null): void {
    try {
      if (value) localStorage.setItem('solarfix.caretaker', value);
      else localStorage.removeItem('solarfix.caretaker');
      number = value;
      dialog.close();
      changed();
    } catch {
      error.textContent = text('caretaker_storage_error');
      error.hidden = false;
    }
  }
  document.getElementById('caretaker-settings')!.addEventListener('click', open);
  document.getElementById('close-caretaker')!.addEventListener('click', () => dialog.close());
  document.getElementById('remove-caretaker')!.addEventListener('click', () => save(null));
  form.addEventListener('submit', event => {
    event.preventDefault();
    const value = caretakerNumber(input.value);
    if (value) save(value);
    else {
      error.textContent = text('caretaker_invalid');
      error.hidden = false;
      input.focus();
    }
  });

  function controls(target: HTMLElement, result: Result, facts: ReportFacts, timestamp: string, offline: boolean): void {
    target.replaceChildren();
    const setting = element('button', 'text-button', text(number ? 'my_caretaker' : 'caretaker_add_hint'));
    setting.type = 'button';
    setting.addEventListener('click', open);
    if (!number) { target.append(setting); return; }
    const body = smsReport(result, facts, text);
    const iphone = /iPhone|iPad|iPod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    const link = (key: string, href: string) => {
      const button = element('a', 'demo-button', text(key));
      button.href = href;
      button.rel = 'noreferrer';
      return button;
    };
    const whatsapp = link('caretaker_whatsapp', `https://wa.me/${number.slice(1)}?text=${encodeURIComponent(formatCaretakerReport(result, facts, timestamp, text))}`);
    const sms = link('caretaker_sms', smsLink(number, body, iphone));
    const call = result.diagnosis?.outcome === 'C' ? [link('caretaker_call', `tel:${number}`)] : [];
    if (offline && call.length) target.append(sms, ...call, whatsapp);
    else target.append(whatsapp, sms, ...call);
    if (iphone) {
      const copy = element('button', 'text-button', text('caretaker_sms_copy'));
      copy.type = 'button';
      const status = element('span', 'share-status');
      status.setAttribute('role', 'status');
      copy.addEventListener('click', async () => {
        try { await navigator.clipboard.writeText(body); status.textContent = text('share_copied'); }
        catch { status.textContent = text('share_error'); }
      });
      target.append(copy, link('caretaker_sms', `sms:${number}`), status);
    }
    target.append(setting);
  }
  return { controls, getNumber: () => number, open };
}
