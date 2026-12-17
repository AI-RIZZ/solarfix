export type Language = 'en' | 'ms' | 'iba';
export type Outcome = 'A' | 'B' | 'C';
export type Text = (key: string) => string;
/** Wording for one answer. Without a language it follows the page; `borrowed` runs when Iban falls back to Malay. */
export type CopyIn = (language?: Language, borrowed?: () => void) => Text;
export type Notice = { code: string; language?: string; limit?: number };
export type ForecastAdvice = { tonightLimitWh: number | null; lowSunDays: number };
export type AreaSignal = { count: number | null; demo: boolean; name: string; saved: boolean; category: string };

interface EnergyRow {
  name: string;
  watts: number | null;
  hours: number | null;
  wh: number | null;
  estimated: boolean;
  qty?: number;
  duty_cycle?: number;
  power_basis?: 'rated' | 'average';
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
  diagnosis: { outcome: Outcome; reason: string; explanation: string | null; technician_check?: string | null;
    evidence?: { label: string; text: string }[] } | null;
  energy_check: Energy | null;
  technician_report: Report | null;
  no_visit: boolean;
  chat_reply: string | null;
  message_keys: string[];
  missing_fields: string[];
  priority?: 'high' | 'normal';
  demo_id?: 'rainy_days' | 'sparks';
  report_district?: string;
  report_pattern?: 'night_cutoff' | 'no_power' | 'other';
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

export function assessmentIcon(name: string): SVGElement {
  const namespace = 'http://www.w3.org/2000/svg';
  const icon = document.createElementNS(namespace, 'svg');
  const use = document.createElementNS(namespace, 'use');
  use.setAttribute('href', `#icon-${name}`);
  icon.setAttribute('class', 'icon');
  icon.setAttribute('aria-hidden', 'true');
  icon.append(use);
  return icon;
}

export function assessmentDetails(key: string, label: string, open = false): HTMLDetailsElement {
  const details = element('details', 'assessment-detail');
  const summary = element('summary', '', label);
  details.dataset.disclosure = key;
  details.open = open;
  summary.setAttribute('aria-expanded', String(open));
  details.addEventListener('toggle', () => summary.setAttribute('aria-expanded', String(details.open)));
  details.append(summary);
  return details;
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

export type PhotoFindings = { observations: string[]; components: string[] };

export function applyPhotoCheck(report: Report, findings: PhotoFindings | null, text: Text): Report {
  if (!findings || findings.observations.includes('unrelated_photo')) {
    const key = findings ? 'photo_unrelated' : 'photo_not_used';
    return { ...report, photo: { status: 'omitted', observations: text(key) } };
  }
  return { ...report, components: findings.components.length ? findings.components : report.components,
    photo: { status: 'provided', observations: findings.observations } };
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

const NOTICE_KEYS: Record<string, string> = {
  requested_length: 'notice_requested_length', iban_partial: 'notice_iban_partial',
  injury: 'injury_call_999', self_harm: 'support_self_harm', abuse: 'support_abuse',
};
const LANGUAGE_NAMES: Record<Language, string> = { en: 'English', ms: 'Bahasa Melayu', iba: 'bahasa Iban' };

/** The words for a notice code. An unknown code says nothing, so an older page never shows a raw code. */
export function noticeCopy(notice: Notice, language: Language, text: Text): string {
  if (notice.code !== 'unsupported_language') return NOTICE_KEYS[notice.code] ? text(NOTICE_KEYS[notice.code]) : '';
  let name: string | undefined;
  try {
    if (notice.language) name = new Intl.DisplayNames([language === 'en' ? 'en' : 'ms'], { type: 'language', fallback: 'none' }).of(notice.language);
  } catch { /* An old browser shows the general wording. */ }
  return text(name ? 'notice_unsupported_named' : 'notice_unsupported_language')
    .replace('{language}', name ?? '').replace('{current}', LANGUAGE_NAMES[language]);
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
    const gauge = element('progress', 'allowance-gauge');
    gauge.max = energy.allowance_wh;
    gauge.value = Math.min(energy.total_wh, energy.allowance_wh);
    gauge.setAttribute('aria-label', text('energy_screen'));
    gauge.setAttribute('aria-valuetext', `${energy.percentage.toFixed(1)}% ${text('energy_used')}`);
    section.append(table, gauge, element('p', 'table-caption',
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
  const locale = language === 'en' ? 'en-MY' : 'ms-MY';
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
  const photoText = text({ provided: 'photo_present', omitted: 'photo_omitted', none: 'photo_none',
    checking: 'photo_checking', review: 'photo_review', weak_signal: 'photo_weak_signal' }[report.photo.status]);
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
    const observations = report.photo.observations;
    if (label === 'report_photo' && report.photo.status === 'provided' && Array.isArray(observations) && observations.length > 1) {
      const items = element('ul', 'report-photo-findings');
      for (const observation of observations) items.append(element('li', '', observation));
      const details = element('dd', 'report-photo-details');
      details.append(items);
      description.append(element('dt', 'report-photo-label', text(label)), details);
      continue;
    }
    description.append(element('dt', '', text(label)),
      element('dd', label === 'report_priority' && report.priority === 'high' ? 'high-priority' : '', value || text('missing')));
  }
  section.append(description);
  return section;
}

export function renderResult(target: HTMLElement, result: Result | null, language: Language, text: Text,
  forecast: ForecastAdvice | null = null, lowSunThreshold = 3, areaSignal?: AreaSignal): void {
  const opened = new Set(Array.from(target.querySelectorAll<HTMLDetailsElement>('details[open][data-disclosure]'),
    detail => detail.dataset.disclosure));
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
    const safety = result.status === 'safety';
    const summary = element('div', `outcome outcome-${safety ? 'c' : outcome === 'C' ? 'a' : outcome.toLowerCase()}`);
    const mark = element('span', 'outcome-code');
    mark.append(assessmentIcon(safety ? 'shield-alert' : outcome === 'C' ? 'wrench' : outcome === 'B' ? 'battery-low' : 'circle-check'));
    const copy = element('div');
    copy.append(element('p', 'assessment-eyebrow', text('preliminary_assessment')),
      element('h3', '', diagnosisLabel(result, text)));
    summary.append(mark, copy);
    const actions = element('section', safety ? 'next-action urgent-action' : 'next-action');
    actions.append(element('h3', '', text('next_action')));
    for (const key of actionLines) {
      const screenKey = key === 'action_b_low_sun' ? 'action_low_sun_screen' : key === 'action_b_allowance' ? 'action_allowance_screen' : key;
      actions.append(element('p', 'action-line', text(screenKey)));
    }
    target.append(...(safety ? [actions, summary] : [summary, actions]));
    const evidence = element('section', 'assessment-section');
    const bullets = element('ul', 'assessment-evidence');
    function bullet(label: string, sentence: string): HTMLLIElement {
      const item = element('li');
      item.append(element('strong', '', label), document.createTextNode(`: ${sentence}`));
      bullets.append(item);
      return item;
    }
    if (!safety && result.language === language) {
      for (const item of result.diagnosis.evidence?.slice(0, 2) ?? []) bullet(item.label, item.text);
    }
    if (!safety && result.past_sun?.days.length === 3) {
      const sun = result.past_sun;
      const hours = sun.days.map(day => day.sun_hours.toFixed(1)).join(' · ');
      const item = bullet(text('evidence_sun'), text(result.demo_id ? 'evidence_sun_example' : 'evidence_sun_value').replace('{hours}', hours)
        .replace('{area}', sun.area_label).replace('{normal}', sun.normal_sun_hours.toFixed(1)));
      if (result.weather_disagreement || result.weather_drier_than_reported ||
          (result.diagnosis.reason === 'battery_not_holding_charge' &&
            ['rain', 'cloud', 'rain_and_cloud'].includes(result.reported_weather ?? ''))) {
        item.append(element('p', 'table-caption', text('evidence_weather_local')
          .replace('{weather}', text(`reported_weather_${result.reported_weather ?? 'not_stated'}`))));
      }
    }
    const energy = result.energy_check;
    if (!safety && energy?.total_wh != null && energy.percentage != null) {
      bullet(text('evidence_energy'), text('evidence_energy_value')
        .replace('{total}', NUMBER.format(energy.total_wh)).replace('{pct}', NUMBER.format(energy.percentage))
        .replace('{allowance}', NUMBER.format(energy.allowance_wh)));
    }
    if (bullets.children.length) {
      evidence.append(element('h3', '', text('evidence_heading')), bullets);
      target.append(evidence);
    }
    if (!safety && result.diagnosis.explanation && result.language === language) {
      const cause = element('section', 'assessment-section');
      cause.append(element('h3', '', text('likely_cause')));
      for (const line of result.diagnosis.explanation.split('\n')) cause.append(element('p', 'result-description', line));
      if (result.area_explanation) cause.append(element('p', 'result-description', result.area_explanation));
      if (result.diagnosis.technician_check) cause.append(element('p', 'result-description', result.diagnosis.technician_check));
      target.append(cause);
    }
    if (!safety) {
      const note = element('p', 'assessment-guidance');
      note.append(assessmentIcon('info'), document.createTextNode(text('assessment_guidance')));
      target.append(note);
    }
    if (!safety && areaSignal) {
      const nearby = element('section', 'assessment-section');
      const title = element('h3', 'assessment-icon-label');
      title.append(assessmentIcon('map-pin'), document.createTextNode(text('area_situation')));
      const link = element('a', '', text('area_see_more'));
      link.href = '#around-me';
      const area = areaSignal.saved ? text('area_result_saved').replace('{area}', areaSignal.name)
        : text('area_result_district').replace('{area}', areaSignal.name);
      const detail = areaSignal.count === null ? text('area_few') :
        text('area_result_count').replace('{count}', String(areaSignal.count))
          .replace('{problem}', text(`area_category_${areaSignal.category}`));
      nearby.append(title, element('p', '', `${area}: ${detail}`), link);
      if (areaSignal.demo) nearby.append(element('p', 'area-demo-banner', text('area_demo_signal')));
      target.append(nearby);
    }
  }
  if (result.status !== 'safety' && result.past_sun?.days.length === 3 && !result.diagnosis) {
    target.append(pastSunSection(result.past_sun, language, text, lowSunThreshold));
  }
  // Nonsense input shows only its own "Invalid input. Please try again." line below.
  if (result.status === 'needs_input' && !result.message_keys.includes('input_not_understood')) {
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
    const energy = assessmentDetails('energy', text('energy_show_details'), opened.has('energy'));
    energy.append(renderEnergy(result.energy_check, text, advice));
    target.append(energy);
  }
  if (result.no_visit && result.diagnosis?.outcome !== 'C') target.append(element('p', 'visit-note', text('no_visit')));
  if (result.photo_delivery === 'weak_signal') target.append(element('p', 'status-message', text('photo_weak_signal')));
  const needsVisit = result.status === 'safety' || result.diagnosis?.outcome === 'C';
  if (result.diagnosis && !needsVisit) {
    const findings = photoObservations(result);
    if (findings.length) {
      const seen = element('section', 'assessment-section');
      const items = element('ul', 'assessment-evidence');
      for (const finding of findings) items.append(element('li', '', finding));
      seen.append(element('h3', '', text('report_photo')), items);
      target.append(seen);
    }
    if (result.diagnosis.outcome === 'A') return;
  }
  if (result.diagnosis || result.technician_report) {
    const prepared = element('section', 'assessment-section prepared-report');
    const title = element('h3', 'assessment-icon-label');
    title.append(assessmentIcon('file-text'), document.createTextNode(text('prepared_report')));
    prepared.append(title, element('p', '', text('prepared_report_intro')));
    target.append(prepared);
    if (!result.technician_report || !needsVisit) return;
    const sun = result.status === 'safety' ? undefined : result.past_sun;
    let weather: string | undefined;
    if (sun?.days.length === 3) {
      weather = text('report_area_weather_value').replace('{area}', sun.area_label)
        .replace('{normal}', sun.normal_sun_hours.toFixed(1))
        .replace('{weather}', text(`reported_weather_${result.reported_weather ?? 'not_stated'}`));
      sun.days.forEach((day, i) => { weather = weather!.replace(`{d${i + 1}}`, day.sun_hours.toFixed(1)); });
    }
    const details = assessmentDetails('technician', text('technician_view'), opened.has('technician'));
    details.append(reportSection(result.technician_report, text, weather));
    prepared.append(details);
  }
}
