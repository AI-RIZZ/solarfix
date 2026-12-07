export type Language = 'en' | 'ms' | 'iba';
export type Outcome = 'A' | 'B' | 'C';
export type Text = (key: string) => string;
export type ForecastAdvice = { tonightLimitWh: number | null; lowSunDays: number };

interface EnergyRow {
  name: string;
  watts: number | null;
  hours: number | null;
  wh: number | null;
  estimated: boolean;
}

interface Energy {
  rows: EnergyRow[];
  total_wh: number | null;
  allowance_wh: number;
  percentage: number | null;
  over_allowance: boolean | null;
}

export interface Report {
  location: string | null;
  symptoms: string | null;
  scope: string | null;
  scope_detail?: string | null;
  weather_usage: string | null;
  photo: { status: 'provided' | 'omitted' | 'none'; observations: string | null };
  components: string[];
  safety_concerns: string[];
  parts_or_tools: string[];
  priority: 'high' | 'normal';
}

export interface Result {
  status: string;
  language: Language;
  case_token: string | null;
  expires_at: number | null;
  diagnosis: { outcome: Outcome; reason: string; explanation: string | null } | null;
  energy_check: Energy | null;
  technician_report: Report | null;
  no_visit: boolean;
  chat_reply: string | null;
  message_keys: string[];
  missing_fields: string[];
}

export type ReportFacts = Partial<Pick<Report, 'location' | 'symptoms' | 'scope' | 'scope_detail'>>;

export function element<K extends keyof HTMLElementTagNameMap>(tag: K, className = '', content?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

export function emptyResult(language: Language, status: string, messages: string[] = []): Result {
  return { status, language, case_token: null, expires_at: null, diagnosis: null, energy_check: null,
    technician_report: null, no_visit: false, chat_reply: null, message_keys: messages, missing_fields: [] };
}

export function dangerResult(language: Language, concerns: string[], scope: string): Result {
  return {
    ...emptyResult(language, 'safety', ['safety_keep_away', 'call_caretaker']),
    diagnosis: { outcome: 'C', reason: 'danger_match', explanation: null },
    technician_report: {
      location: null, symptoms: null, scope: scope || null, weather_usage: null,
      photo: { status: 'none', observations: null }, components: [], safety_concerns: concerns,
      parts_or_tools: [], priority: 'high',
    },
  };
}

export function retainReportContext(result: Result, previous: Report | null): Result {
  const report = result.technician_report;
  if (!report || !previous) return result;
  const scope = report.scope ?? previous.scope;
  return {
    ...result,
    technician_report: {
      ...report,
      location: report.location ?? previous.location,
      symptoms: report.symptoms ?? previous.symptoms,
      scope,
      scope_detail: scope === 'other' ? report.scope_detail ?? previous.scope_detail : null,
      weather_usage: report.weather_usage ?? previous.weather_usage,
      photo: report.photo.status === 'none' ? previous.photo : report.photo,
    },
  };
}

const NUMBER = new Intl.NumberFormat('en-MY', { maximumFractionDigits: 3 });

export function actionKeys(result: Result): string[] {
  if (result.status === 'safety' || result.diagnosis?.outcome === 'C') {
    return result.message_keys.includes('safety_keep_away')
      ? ['safety_keep_away', 'call_caretaker'] : ['call_caretaker'];
  }
  if (result.diagnosis?.outcome === 'A') return ['action_a'];
  if (result.diagnosis?.outcome === 'B') {
    return [result.diagnosis.reason === 'allowance_used_up' ? 'action_b_allowance' : 'action_b_low_sun'];
  }
  return [];
}

function scopeLabel(scope: Report['scope'] | undefined, detail: Report['scope_detail'], text: Text): string {
  if (!scope) return '';
  const key = `scope_${scope}`;
  const label = text(key);
  if (label === key) return '';
  return scope === 'other' && detail ? `${label} · ${detail}` : label;
}

function concernsLabel(concerns: string[], text: Text): string {
  return concerns.map(concern => {
    const key = `concerns_${concern}`;
    const label = text(key);
    return label === key ? text('concerns_other_risk') : label;
  }).join(', ');
}

export function formatCaretakerReport(result: Result, facts: ReportFacts, timestamp: string, text: Text): string {
  const report = result.technician_report;
  const outcome = result.diagnosis?.outcome;
  const values = {
    report_location: report?.location || facts.location,
    report_scope: scopeLabel(report?.scope ?? facts.scope, report?.scope_detail ?? facts.scope_detail, text),
    report_symptoms: report?.symptoms || facts.symptoms,
    report_outcome: outcome && `${outcome} · ${text(`outcome_${outcome.toLowerCase()}`)}`,
    next_action: actionKeys(result).map(text).join(' '),
    report_concerns: concernsLabel(report?.safety_concerns ?? [], text),
    report_priority: text(report?.priority ?? (result.no_visit ? 'no_visit' : 'normal')),
    report_date: timestamp,
  };
  return Object.entries(values).map(([key, value]) => `${text(key)}: ${value || text('missing')}`).join('\n');
}

export function messageCopy(key: string, text: Text): string {
  const label = text(key);
  return label === key ? text('invalid_request') : label;
}

export function renderPending(target: HTMLElement, slow: boolean, text: Text): void {
  const skeleton = element('div', 'result-skeleton');
  skeleton.setAttribute('aria-hidden', 'true');
  skeleton.append(element('span', 'skeleton-outcome'), element('span', 'skeleton-action'),
    element('span', 'skeleton-row'), element('span', 'skeleton-row'), element('span', 'skeleton-row'));
  target.replaceChildren(element('p', 'status-message', text('working')), skeleton);
  if (slow) target.append(element('p', 'status-message', text('working_slow')));
}

function energySection(energy: Energy | null, text: Text, advice: ForecastAdvice | null): HTMLElement {
  const section = element('section', 'result-section');
  section.append(element('h3', '', text('energy')));
  const forecastNote = [];
  if (advice) {
    if (advice.tonightLimitWh !== null) {
      forecastNote.push(element('p', 'status-message', text('forecast_tonight')
        .replace('{wh}', NUMBER.format(advice.tonightLimitWh))));
    }
    forecastNote.push(element('p', 'table-caption', text(advice.lowSunDays ? 'forecast_use_evening' : 'forecast_use_midday')));
  }
  if (!energy?.rows.length) {
    section.append(...forecastNote);
    return section;
  }
  if (energy.over_allowance) section.append(element('p', 'over-allowance', text('over_allowance')));
  if (energy.rows.some(row => row.estimated)) section.append(element('p', 'table-caption', text('estimated')));
  const table = element('table', 'result-table');
  const headings = element('tr');
  for (const label of ['appliance', 'watts', 'hours', 'wh']) {
    const cell = element('th', '', text(label));
    cell.scope = 'col';
    headings.append(cell);
  }
  table.createTHead().append(headings);
  const rows = table.createTBody();
  for (const item of energy.rows) {
    const row = rows.insertRow();
    const key = `appliance_${item.name.toLowerCase().replaceAll(' ', '_')}`;
    const name = text(key);
    row.insertCell().textContent = name === key ? item.name : name;
    row.insertCell().textContent = item.watts === null ? '—' : NUMBER.format(item.watts);
    row.insertCell().textContent = item.hours === null ? '—' : NUMBER.format(item.hours);
    row.insertCell().textContent = item.wh === null ? '—' : `${item.estimated ? '≈ ' : ''}${NUMBER.format(item.wh)}`;
  }
  if (energy.total_wh !== null && energy.percentage !== null) {
    const total = table.createTFoot().insertRow();
    const label = element('th', '', text('energy_total'));
    label.scope = 'row';
    label.colSpan = 3;
    total.append(label);
    const estimate = energy.rows.some(row => row.estimated) ? '≈ ' : '';
    total.insertCell().textContent = `${estimate}${NUMBER.format(energy.total_wh)} Wh`;
    section.append(table, element('p', 'table-caption',
      `${energy.percentage.toFixed(1)}% ${text('energy_used')}`));
  } else {
    section.append(table, element('p', 'table-caption', text('energy_partial')));
  }
  section.append(...forecastNote);
  return section;
}

export function reportSuggestions(values: string[], text: Text): string {
  const suggestions = values.map(value => value.trim()).filter(value => value && !/^unavailable$/i.test(value));
  return suggestions.join(', ') || text('report_assess_on_site');
}

function reportSection(report: Report, text: Text): HTMLElement {
  const section = element('section', 'result-section');
  section.append(element('h3', '', text('report')));
  const description = element('dl', 'report-list');
  const photoText = report.photo.status === 'omitted'
    ? `${text('photo_present')} · ${text('photo_omitted')}`
    : text(report.photo.status === 'provided' ? 'photo_present' : 'photo_none');
  const fields = {
    report_location: report.location,
    report_symptoms: report.symptoms,
    report_scope: scopeLabel(report.scope, report.scope_detail, text),
    report_weather: report.weather_usage,
    report_photo: report.photo.observations || photoText,
    report_components: reportSuggestions(report.components, text),
    report_concerns: concernsLabel(report.safety_concerns, text),
    report_tools: reportSuggestions(report.parts_or_tools, text),
    report_priority: text(report.priority),
  };
  for (const [label, value] of Object.entries(fields)) {
    description.append(element('dt', '', text(label)),
      element('dd', label === 'report_priority' && report.priority === 'high' ? 'high-priority' : '', value || text('missing')));
  }
  section.append(description);
  return section;
}

export function renderResult(target: HTMLElement, result: Result | null, language: Language, text: Text,
  forecast: ForecastAdvice | null = null): void {
  target.replaceChildren();
  if (!result) {
    const empty = element('div', 'empty-result');
    const icon = element('span', 'empty-icon');
    const sun = document.getElementById('empty-sun-icon') as HTMLTemplateElement;
    icon.append(sun.content.cloneNode(true));
    empty.append(icon, element('h3', '', text('empty_title')), element('p', '', text('empty_description')));
    target.append(empty);
    return;
  }
  const actionLines = actionKeys(result);
  if (result.diagnosis) {
    const { outcome, reason } = result.diagnosis;
    const summary = element('div', `outcome outcome-${outcome.toLowerCase()}`);
    const copy = element('div');
    copy.append(element('h3', '', text(`outcome_${outcome.toLowerCase()}`)));
    summary.append(element('span', 'outcome-code', outcome), copy);
    target.append(summary);
    const actions = element('section', outcome === 'C' ? 'next-action urgent-action' : 'next-action');
    actions.append(element('h3', '', text('next_action')));
    for (const key of actionLines) actions.append(element('p', 'action-line', text(key)));
    target.append(actions);
    const reasonText = text(reason);
    if (reasonText !== reason) target.append(element('p', 'result-reason', reasonText));
    if (result.diagnosis.explanation && result.language === language) {
      target.append(element('p', 'result-description', result.diagnosis.explanation));
    }
  }
  if (result.status === 'needs_input') {
    const missing = result.missing_fields.map(key => text(key)).filter((label, index) => label !== result.missing_fields[index]).join(', ');
    target.append(element('p', 'status-message', `${text('needs_input')} ${missing}`));
  }
  for (const key of result.message_keys) {
    if (result.diagnosis && actionLines.includes(key)) continue;
    const alert = key === 'safety_keep_away' || key === 'call_caretaker';
    target.append(element('p', alert ? 'status-message safety-message' : 'status-message', messageCopy(key, text)));
  }
  const advice = result.diagnosis?.outcome === 'B' ? forecast : null;
  if (result.status !== 'safety' && result.diagnosis?.outcome !== 'C' && (result.energy_check || advice)) {
    target.append(energySection(result.energy_check, text, advice));
  }
  if (result.no_visit && result.diagnosis?.outcome !== 'C') target.append(element('p', 'visit-note', text('no_visit')));
  if (result.technician_report) target.append(reportSection(result.technician_report, text));
}
