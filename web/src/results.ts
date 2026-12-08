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
  qty?: number;
  duty_cycle?: number;
}

export interface Energy {
  rows: EnergyRow[];
  total_wh: number | null;
  known_total_wh?: number;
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
  photo: { status: 'provided' | 'omitted' | 'none' | 'checking' | 'review' | 'weak_signal'; observations: string | string[] | null };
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
  diagnosis: { outcome: Outcome; reason: string; explanation: string | null; technician_check?: string | null } | null;
  energy_check: Energy | null;
  technician_report: Report | null;
  no_visit: boolean;
  chat_reply: string | null;
  message_keys: string[];
  missing_fields: string[];
  priority?: 'high' | 'normal';
  photo_delivery?: 'weak_signal';
  weather_disagreement?: boolean;
  weather_drier_than_reported?: boolean;
  reported_weather?: 'rain' | 'cloud' | 'rain_and_cloud' | 'sunny' | 'not_stated';
  tonight_limit_wh?: number;
  area_pending?: string;
  area_grant?: string;
  area_explanation?: string;
  questions?: { id: string; text: string; quick_replies?: string[] }[];
  past_sun?: { source: string; area_label: string; normal_sun_hours: number; low_days: number;
    days: { date: string; weekday: string; sun_hours: number }[] } | null;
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
  const fire = concerns.some(concern => ['smoke', 'fire', 'burning_smell'].includes(concern));
  return {
    ...emptyResult(language, 'safety', ['safety_keep_away', ...(fire ? ['fire_call_999'] : []), 'call_caretaker']),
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
  if (result.diagnosis?.reason === 'allowance_used_up') return ['action_b_allowance'];
  if (result.diagnosis?.outcome === 'A') return ['action_a'];
  if (result.diagnosis?.outcome === 'B') {
    return ['action_b_low_sun'];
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
  if (!concerns.length) return text('none_reported');
  return concerns.map(concern => {
    const key = `concerns_${concern}`;
    const label = text(key);
    return label === key ? text('concerns_other_risk') : label;
  }).join(', ');
}

export function diagnosisLabel(result: Result, text: Text): string {
  const diagnosis = result.diagnosis;
  if (!diagnosis) return '';
  if (diagnosis.reason === 'allowance_used_up') return text('allowance_used_up');
  if (diagnosis.outcome === 'B') return text('low_sun');
  return text(diagnosis.outcome === 'C' ? 'outcome_c' : 'outcome_a');
}

export function photoObservations(result: Result): string[] {
  const photo = result.technician_report?.photo;
  const value = photo?.status === 'provided' ? photo.observations : null;
  return Array.isArray(value) ? value : value ? [value] : [];
}

export function formatCaretakerReport(result: Result, facts: ReportFacts, timestamp: string, text: Text): string {
  const report = result.technician_report;
  const values: Record<string, string | null | undefined> = {
    report_location: report?.location || facts.location,
    report_scope: scopeLabel(report?.scope ?? facts.scope, report?.scope_detail ?? facts.scope_detail, text),
    report_symptoms: report?.symptoms || facts.symptoms,
    report_outcome: diagnosisLabel(result, text),
    next_action: actionKeys(result).map(text).join(' '),
    report_concerns: concernsLabel(report?.safety_concerns ?? [], text),
    report_priority: text(report?.priority ?? result.priority ?? 'normal'),
    report_date: timestamp,
  };
  const observations = photoObservations(result);
  if (observations.length) values.report_photo = observations.join(' · ');
  return Object.entries(values).map(([key, value]) => `${text(key)}: ${value || text('missing')}`).join('\n');
}

export function messageCopy(key: string, text: Text): string {
  if (key === 'photo_omitted') return text('photo_review');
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

export function renderEnergy(energy: Energy | null, text: Text, advice: ForecastAdvice | null, sectionTitle = true): HTMLElement {
  const section = element('section', 'result-section');
  if (sectionTitle) section.append(element('h3', '', text('energy_screen')));
  const forecastNote = [];
  if (advice) {
    if (advice.tonightLimitWh !== null && advice.tonightLimitWh < (energy?.allowance_wh ?? 3000)) {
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
    const label = name === key ? item.name : name;
    const appliance = row.insertCell();
    appliance.textContent = (item.qty ?? 1) > 1 ? `${label} (${item.qty})` : label;
    if (item.duty_cycle !== undefined && item.duty_cycle < 1) {
      appliance.append(element('p', 'table-caption', text('energy_duty').replace('{pct}', NUMBER.format(item.duty_cycle * 100))));
    }
    row.insertCell().textContent = item.watts === null ? '—' : NUMBER.format(item.watts);
    row.insertCell().textContent = item.hours === null ? '—' : NUMBER.format(item.hours);
    const wh = row.insertCell();
    wh.textContent = item.wh === null ? '—' : `${item.estimated ? '≈ ' : ''}${NUMBER.format(item.wh)}`;
    if (item.wh === null) wh.append(element('p', 'table-caption', text('energy_not_counted')));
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
  } else if (energy.known_total_wh !== undefined) {
    const total = table.createTFoot().insertRow();
    const title = element('th', '', `${text('energy_total')} ${text('energy_known_only')}`);
    title.scope = 'row';
    title.colSpan = 3;
    total.append(title);
    total.insertCell().textContent = `${NUMBER.format(energy.known_total_wh)} Wh`;
    section.append(table);
  } else {
    section.append(table, element('p', 'table-caption', text('energy_partial')));
  }
  section.append(...forecastNote);
  if (sectionTitle) section.append(element('p', 'table-caption', text('energy_midday')));
  return section;
}

function pastSunSection(sun: NonNullable<Result['past_sun']>, language: Language, text: Text, threshold: number): HTMLElement {
  const section = element('section', 'past-sun');
  const locale = language === 'ms' ? 'ms-MY' : 'en-MY';
  const weekday = new Intl.DateTimeFormat(locale, { weekday: 'short', timeZone: 'UTC' });
  const format = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const area = sun.area_label === 'your area' ? text('your_area') : sun.area_label;
  let summary = text('past_sun').replace('{area}', area).replace('{normal}', format.format(sun.normal_sun_hours));
  const bars = element('ul', 'past-sun-days');
  sun.days.forEach((day, i) => {
    const dayLabel = weekday.format(new Date(`${day.date}T00:00:00Z`));
    const value = format.format(day.sun_hours);
    summary = summary.replace(`{w${i + 1}}`, dayLabel).replace(`{d${i + 1}}`, value);
    const low = day.sun_hours < threshold;
    const item = element('li', low ? 'past-sun-low' : '', `${dayLabel} ${value} h${low ? ` · ${text('past_sun_low')}` : ''}`);
    bars.append(item);
  });
  section.append(element('p', '', summary), bars, element('p', 'table-caption', text('past_sun_note')));
  return section;
}

export function reportSuggestions(values: string[], text: Text): string {
  const suggestions = values.map(value => value.trim()).filter(value => value && !/^unavailable$/i.test(value));
  return suggestions.join(', ') || text('report_assess_on_site');
}

function reportSection(report: Report, text: Text, weather?: string): HTMLElement {
  const section = element('section', 'result-section');
  section.append(element('h3', '', text('report')));
  const description = element('dl', 'report-list');
  const photoText = report.photo.status === 'omitted'
    ? text('photo_review')
    : text({ provided: 'photo_present', none: 'photo_none', checking: 'photo_checking', review: 'photo_review', weak_signal: 'photo_weak_signal' }[report.photo.status]);
  const fields = {
    report_location: report.location,
    report_symptoms: report.symptoms,
    report_scope: scopeLabel(report.scope, report.scope_detail, text),
    report_weather: report.weather_usage,
    ...(weather ? { report_area_weather: weather } : {}),
    report_photo: (Array.isArray(report.photo.observations) ? report.photo.observations.join(' · ') : report.photo.observations) || photoText,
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
  forecast: ForecastAdvice | null = null, lowSunThreshold = 3): void {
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
  if (result.status === 'needs_info') {
    target.append(element('h3', '', text('a_few_questions')));
    return;
  }
  const actionLines = actionKeys(result);
  if (result.message_keys.includes('fire_call_999') && actionLines.includes('safety_keep_away')) {
    actionLines.splice(1, 0, 'fire_call_999');
  }
  if (result.diagnosis) {
    const { outcome } = result.diagnosis;
    const summary = element('div', `outcome outcome-${outcome.toLowerCase()}`);
    const copy = element('div');
    copy.append(element('h3', '', diagnosisLabel(result, text)));
    summary.append(copy);
    target.append(summary);
    const actions = element('section', outcome === 'C' ? 'next-action urgent-action' : 'next-action');
    actions.append(element('h3', '', text('next_action')));
    for (const key of actionLines) {
      const screenKey = key === 'action_b_low_sun' ? 'action_low_sun_screen' : key === 'action_b_allowance' ? 'action_allowance_screen' : key;
      actions.append(element('p', 'action-line', text(screenKey)));
    }
    target.append(actions);
    if (result.diagnosis.explanation && result.language === language) {
      target.append(element('h3', 'result-reason', text('likely_cause')));
      for (const line of result.diagnosis.explanation.split('\n')) target.append(element('p', 'result-description', line));
      if (result.area_explanation) target.append(element('p', 'result-description', result.area_explanation));
      if (result.diagnosis.technician_check) target.append(element('p', 'result-description', result.diagnosis.technician_check));
    }
  }
  if (result.status !== 'safety' && result.past_sun?.days.length === 3) {
    if (result.weather_disagreement) target.append(element('p', 'result-description', text('weather_disagreement')));
    if (result.weather_drier_than_reported) target.append(element('p', 'result-description', text('weather_drier_than_reported')));
    if (result.diagnosis?.reason !== 'battery_not_holding_charge') target.append(pastSunSection(result.past_sun, language, text, lowSunThreshold));
  }
  if (result.status === 'needs_input') {
    const missing = result.missing_fields.map(key => text(key)).filter((label, index) => label !== result.missing_fields[index]).join(', ');
    target.append(element('p', 'status-message', `${text('needs_input')} ${missing}`));
  }
  for (const key of result.message_keys) {
    if (result.diagnosis && actionLines.includes(key)) continue;
    if (key === 'cause_uncertain' && result.diagnosis?.explanation) continue;
    const alert = key === 'safety_keep_away' || key === 'call_caretaker';
    target.append(element('p', alert ? 'status-message safety-message' : 'status-message', messageCopy(key, text)));
  }
  const advice = result.diagnosis?.outcome === 'B'
    ? result.tonight_limit_wh !== undefined ? { tonightLimitWh: result.tonight_limit_wh, lowSunDays: 2 } : forecast : null;
  if (result.status !== 'safety' &&
      (result.diagnosis?.outcome !== 'C' || result.diagnosis.reason === 'battery_not_holding_charge') &&
      (result.energy_check || advice)) {
    target.append(renderEnergy(result.energy_check, text, advice));
  }
  if (result.no_visit && result.diagnosis?.outcome !== 'C') target.append(element('p', 'visit-note', text('no_visit')));
  if (result.photo_delivery === 'weak_signal') target.append(element('p', 'status-message', text('photo_weak_signal')));
  if (result.technician_report) {
    const sun = result.status === 'safety' ? undefined : result.past_sun;
    let weather: string | undefined;
    if (sun?.days.length === 3) {
      weather = text('report_area_weather_value').replace('{area}', sun.area_label)
        .replace('{normal}', sun.normal_sun_hours.toFixed(1))
        .replace('{weather}', text(`reported_weather_${result.reported_weather ?? 'not_stated'}`));
      sun.days.forEach((day, i) => { weather = weather!.replace(`{d${i + 1}}`, day.sun_hours.toFixed(1)); });
    }
    target.append(reportSection(result.technician_report, text, weather));
  }
}
