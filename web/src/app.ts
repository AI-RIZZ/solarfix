import { detectDanger, redactDisplay, type DangerCatalog } from './safety.js';
import { resizePhoto, type PreviewPhoto } from './photo.js';
import { mountForecast } from './forecast.js';
import type { DistrictNames } from './forecast-location.js';
import { dangerResult, element, emptyResult, formatCaretakerReport, messageCopy, renderPending, renderResult, retainReportContext, type ForecastAdvice, type Language, type ReportFacts, type Result } from './results.js';

type Catalog = Record<string, string | Record<string, boolean>>;
type DemoName = 'rain' | 'sparks';
type Demo = Record<Language, [string, string]> & { location: string; scope: string };
type CaseSession = { token: string; expiry: number };

const fieldNames = ['location', 'scope', 'scope_detail', 'symptoms', 'weather_usage'] as const;
type FieldName = typeof fieldNames[number];
type DiagnosisRequest = Partial<Record<FieldName, string>> & {
  request_id: string;
  device_nonce: string;
  language: Language;
  photo?: PreviewPhoto;
};
const newId = () => crypto.randomUUID();
const cloudPreview = location.hostname.endsWith('.cloudfront.net');

function byId<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Missing interface element ${id}`);
  return node as T;
}

async function loadJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error('Preview asset unavailable');
  return response.json() as Promise<T>;
}

function readStorage(key: string, session = false): string | null {
  try { return (session ? sessionStorage : localStorage).getItem(key); }
  catch { return null; }
}

function saveStorage(key: string, value: string, session = false): void {
  try { (session ? sessionStorage : localStorage).setItem(key, value); }
  catch { /* The current tab still works with storage disabled. */ }
}

async function request(path: string, body: { language: Language }): Promise<Result> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      cache: 'no-store', signal: AbortSignal.timeout(cloudPreview || path === '/diagnose' ? 32000 : 12000),
    });
  } catch (error) {
    console.error(path, 'Network request failed', error instanceof Error ? error.name : 'Unknown error');
    return emptyResult(body.language, 'unavailable', ['connection_error']);
  }
  try {
    const result = await response.json() as Result;
    if (typeof result?.status !== 'string' || !Array.isArray(result.message_keys) || !Array.isArray(result.missing_fields)) {
      throw new Error('Invalid response');
    }
    if (response.status < 500) return result;
    console.error(path, 'Server error', response.status);
    return { ...result, message_keys: [...result.message_keys.filter(key => key !== 'temporarily_unavailable'), 'server_error'] };
  } catch {
    console.error(path, 'Invalid response', response.status);
    const failure = response.status < 500 && !response.ok ? 'invalid_request' : 'server_error';
    return emptyResult(body.language, 'unavailable', [failure]);
  }
}

async function start(): Promise<void> {
  const [en, ms, iba, safety, demos] = await Promise.all([
    loadJson<Catalog>('content/i18n/en.json'), loadJson<Catalog>('content/i18n/ms.json'),
    loadJson<Catalog>('content/i18n/iba.json'), loadJson<{ danger: DangerCatalog }>('content/safety.json'),
    loadJson<Record<DemoName, Demo>>('content/demos.json'),
  ]);
  const catalogs = { en, ms, iba };
  const languageSelect = byId<HTMLSelectElement>('language');
  const reportForm = byId<HTMLFormElement>('report-form');
  const chatForm = byId<HTMLFormElement>('chat-form');
  const fields = Object.fromEntries(fieldNames.map(key => [key, byId<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>(key)])) as Record<FieldName, HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>;
  const photoInput = byId<HTMLInputElement>('photo');
  const removePhoto = byId<HTMLButtonElement>('remove-photo');
  const photoStatus = byId<HTMLElement>('photo-status');
  const results = byId<HTMLElement>('results');
  const assessment = byId<HTMLElement>('assessment');
  const assessmentTitle = byId<HTMLHeadingElement>('assessment-title');
  const assessmentStatus = byId<HTMLElement>('assessment-status');
  const assessmentControls = byId<HTMLElement>('assessment-controls');
  const retryReport = byId<HTMLButtonElement>('retry-report');
  const shareReport = byId<HTMLButtonElement>('share-report');
  const shareStatus = byId<HTMLElement>('share-status');
  const submitReport = byId<HTMLButtonElement>('submit-report');
  const submitLabel = byId<HTMLElement>('submit-label');
  const chatLog = byId<HTMLElement>('chat-log');
  const chatHint = byId<HTMLElement>('chat-hint');
  const message = byId<HTMLInputElement>('message');
  const sendChat = byId<HTMLButtonElement>('send-chat');
  let language: Language = 'en';
  const preferred = readStorage('solarfix.language');
  if (preferred === 'ms' || preferred === 'iba') language = preferred;
  const deviceNonce = readStorage('solarfix.device') || newId();
  saveStorage('solarfix.device', deviceNonce);

  let selectedDemo: DemoName | null = null;
  let photo: PreviewPhoto | null = null;
  let photoState = 'photo_optional';
  let photoVersion = 0;
  let result: Result | null = null;
  let forecastAdvice: ForecastAdvice | null = null;
  let generation = 0;
  let reportPending = false;
  let reportTimer: ReturnType<typeof setTimeout> | undefined;
  let slowReport = false;
  let retryPayload: DiagnosisRequest | null = null;
  let reportFacts: ReportFacts = {};
  let reportTime: Date | null = null;
  let useCopy = typeof navigator.share !== 'function';
  let chatPending = false;
  let session: CaseSession | null = null;

  try {
    const stored = JSON.parse(readStorage('solarfix.case', true) ?? 'null') as CaseSession | null;
    if (stored && /^[A-Za-z0-9_-]{43}$/.test(stored.token) && stored.expiry * 1000 > Date.now()) session = stored;
  } catch { /* Treat a malformed stored case as expired. */ }

  const text = (key: string) => {
    const value = catalogs[language][key] ?? en[key];
    return typeof value === 'string' ? value : key;
  };

  const forecast = mountForecast(byId('forecast'), cloudPreview, text, () => loadJson<DistrictNames>('content/district-names.json'), advice => {
    forecastAdvice = advice;
    if (result?.diagnosis?.outcome === 'B' && result.status !== 'safety') {
      renderAssessment();
    }
  });

  function setSession(value: CaseSession | null): void {
    session = value;
    saveStorage('solarfix.case', JSON.stringify(value), true);
  }

  function updateControls(): void {
    submitReport.disabled = reportPending;
    submitLabel.textContent = text(reportPending ? 'working' : 'submit');
    message.disabled = !session || chatPending;
    sendChat.disabled = message.disabled;
    sendChat.textContent = text(chatPending ? 'chat_pending' : 'chat_send');
    chatHint.textContent = text(session ? 'chat_intro' : 'chat_wait');
    photoStatus.textContent = text(photoState);
    removePhoto.hidden = !photo;
    retryReport.hidden = !retryPayload || reportPending;
    shareReport.hidden = !result?.technician_report && result?.diagnosis?.outcome !== 'B';
    shareReport.textContent = text(useCopy ? 'copy_report' : 'share_report');
    assessmentControls.hidden = retryReport.hidden && shareReport.hidden;
    byId('scope-detail-field').hidden = fields.scope.value !== 'other';
    for (const button of document.querySelectorAll<HTMLButtonElement>('[data-demo]')) {
      button.setAttribute('aria-pressed', String(button.dataset.demo === selectedDemo));
    }
  }

  function renderAssessment(): void {
    results.setAttribute('aria-busy', String(reportPending && !result));
    if (reportPending && !result) renderPending(results, slowReport, text);
    else renderResult(results, result, language, text, forecastAdvice);
  }

  function applyLanguage(): void {
    document.documentElement.lang = language;
    document.title = text('meta_title');
    languageSelect.value = language;
    for (const node of document.querySelectorAll<HTMLElement>('[data-text]')) node.textContent = text(node.dataset.text!);
    for (const node of document.querySelectorAll<HTMLElement>('[data-placeholder]')) node.setAttribute('placeholder', text(node.dataset.placeholder!));
    for (const node of document.querySelectorAll<HTMLElement>('[data-alt]')) node.setAttribute('alt', text(node.dataset.alt!));
    for (const node of document.querySelectorAll<HTMLElement>('[data-label]')) node.setAttribute('aria-label', text(node.dataset.label!));
    for (const node of reportForm.querySelectorAll<HTMLElement>('.field-error')) node.textContent = text('required_field');
    updateControls();
    renderAssessment();
    forecast.render();
  }

  function clearFieldError(key: FieldName): void {
    fields[key].removeAttribute('aria-invalid');
    fields[key].removeAttribute('aria-describedby');
    document.getElementById(`${key}-error`)?.remove();
  }

  function showFieldErrors(missing: string[]): void {
    const keys = fieldNames.filter(key => missing.includes(key));
    for (const key of keys) {
      const field = fields[key];
      const note = element('span', 'field-error', text('required_field'));
      note.id = `${key}-error`;
      field.setAttribute('aria-invalid', 'true');
      field.setAttribute('aria-describedby', note.id);
      field.after(note);
    }
    if (keys[0]) fields[keys[0]].focus();
  }

  function clearPhoto(): void {
    photoVersion++;
    photoInput.value = '';
    photoState = 'photo_optional';
    photo = null;
    updateControls();
  }

  function resetCase(): void {
    generation++;
    setSession(null);
    result = null;
    chatLog.replaceChildren();
    chatForm.reset();
    reportPending = false;
    clearTimeout(reportTimer);
    slowReport = false;
    retryPayload = null;
    reportFacts = {};
    reportTime = null;
    chatPending = false;
    assessmentStatus.textContent = '';
    shareStatus.textContent = '';
    for (const key of fieldNames) clearFieldError(key);
    renderAssessment();
    forecast.setSuppressed(false);
    updateControls();
  }

  function fillDemo(name: DemoName): void {
    const example = demos[name];
    selectedDemo = name;
    fields.location.value = example.location;
    fields.scope.value = example.scope;
    fields.scope_detail.value = '';
    [fields.symptoms.value, fields.weather_usage.value] = example[language];
    updateControls();
  }

  function show(value: Result): void {
    result = value;
    if (value.diagnosis) reportTime ??= new Date();
    const hideForecast = value.status === 'safety' || value.diagnosis?.outcome === 'C';
    forecast.setSuppressed(hideForecast);
    renderAssessment();
    updateControls();
    if (!hideForecast) void forecast.fromVillage(fields.location.value);
  }

  function revealAssessment(): void {
    const diagnosis = result?.diagnosis;
    assessmentStatus.textContent = diagnosis ? text(`outcome_${diagnosis.outcome.toLowerCase()}`)
      : result?.message_keys.map(key => messageCopy(key, text)).join(' ') || text('assessment');
    assessmentTitle.focus({ preventScroll: true });
    const instant = result?.status === 'safety' || matchMedia('(prefers-reduced-motion: reduce)').matches;
    assessment.scrollIntoView({ block: 'start', behavior: instant ? 'instant' : 'smooth' });
  }

  function appendChat(content: string, author: 'assistant' | 'user'): void {
    chatLog.append(element('p', `chat-bubble ${author}`, content));
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  languageSelect.addEventListener('change', () => {
    const selected = languageSelect.value;
    if (selected !== 'en' && selected !== 'ms' && selected !== 'iba') return;
    language = selected;
    saveStorage('solarfix.language', language);
    if (selectedDemo && !result) fillDemo(selectedDemo);
    applyLanguage();
  });
  byId('reset').addEventListener('click', () => {
    reportForm.reset();
    forecast.clearVillage();
    selectedDemo = null;
    clearPhoto();
    resetCase();
  });
  for (const button of document.querySelectorAll<HTMLButtonElement>('[data-demo]')) {
    button.addEventListener('click', () => {
      forecast.clearVillage();
      resetCase();
      clearPhoto();
      const demo = button.dataset.demo as DemoName;
      fillDemo(demo);
      if (demo === 'rain') void forecast.fromVillage(fields.location.value);
    });
  }
  fields.location.addEventListener('change', () => void forecast.fromVillage(fields.location.value));
  reportForm.addEventListener('input', event => {
    if (!(event.target instanceof HTMLElement) || !fieldNames.includes(event.target.id as FieldName)) return;
    selectedDemo = null;
    if (event.target === fields.location) forecast.clearVillage();
    clearFieldError(event.target.id as FieldName);
    updateControls();
  });
  removePhoto.addEventListener('click', clearPhoto);
  photoInput.addEventListener('change', async () => {
    const version = ++photoVersion;
    const file = photoInput.files?.[0];
    photo = null;
    photoState = 'photo_optional';
    if (!file) { updateControls(); return; }
    try {
      const resized = await resizePhoto(file);
      if (version !== photoVersion) return;
      photo = resized;
      photoState = 'photo_ready';
    } catch {
      if (version !== photoVersion) return;
      photoInput.value = '';
      photoState = 'photo_error';
    }
    updateControls();
  });

  async function assess(payload: DiagnosisRequest): Promise<void> {
    if (reportPending) return;
    resetCase();
    const ticket = generation;
    reportTime = new Date();
    reportFacts = {
      location: redactDisplay(payload.location ?? ''), symptoms: redactDisplay(payload.symptoms ?? ''),
      scope: payload.scope, scope_detail: redactDisplay(payload.scope_detail ?? ''),
    };
    const hazards = detectDanger(safety.danger, fieldNames.map(key => payload[key] ?? ''));
    const urgent = hazards.length ? dangerResult(language, hazards, payload.scope ?? '') : null;
    reportPending = true;
    if (urgent) {
      show(urgent);
      revealAssessment();
    } else {
      renderAssessment();
      assessmentStatus.textContent = text('working');
      reportTimer = setTimeout(() => {
        slowReport = true;
        renderAssessment();
        assessmentStatus.textContent = text('working_slow');
      }, 20000);
    }
    updateControls();
    try {
      const response = await request('/diagnose', payload);
      if (ticket !== generation) return;
      const failure = response.message_keys.find(key => key === 'connection_error' || key === 'server_error');
      if (failure) retryPayload = payload;
      const outcome = response.diagnosis?.outcome;
      if (urgent && (outcome !== 'C' || response.technician_report?.priority !== 'high')) {
        if (failure) show({ ...urgent, message_keys: [...urgent.message_keys, failure] });
        return;
      }
      if (response.case_token && response.expires_at) setSession({ token: response.case_token, expiry: response.expires_at });
      show(response);
      if (response.missing_fields.length) {
        showFieldErrors(response.missing_fields);
        assessmentStatus.textContent = text('needs_input');
      } else if (!urgent) {
        revealAssessment();
      }
    } finally {
      if (ticket === generation) {
        clearTimeout(reportTimer);
        reportPending = false;
        updateControls();
      }
    }
  }

  reportForm.addEventListener('submit', event => {
    event.preventDefault();
    const values = Object.fromEntries(fieldNames.map(key => [key, fields[key].value.trim()]));
    if (!values.scope) delete values.scope;
    void assess({ ...values, request_id: newId(), device_nonce: deviceNonce, language, ...(photo ? { photo } : {}) });
  });

  retryReport.addEventListener('click', () => {
    if (retryPayload) void assess(retryPayload);
  });

  shareReport.addEventListener('click', async () => {
    if (!result || !reportTime) return;
    const ticket = generation;
    const timestamp = reportTime.toLocaleString(language === 'ms' ? 'ms-MY' : 'en-MY', { dateStyle: 'medium', timeStyle: 'short' });
    const share = { title: text('share_title'), text: formatCaretakerReport(result, reportFacts, timestamp, text) };
    shareStatus.textContent = '';
    if (!useCopy && (!navigator.canShare || navigator.canShare(share))) {
      try {
        await navigator.share(share);
      } catch (error) {
        if (ticket !== generation || (error instanceof Error && error.name === 'AbortError')) return;
        console.error('Report sharing failed', error instanceof Error ? error.name : 'Unknown error');
        useCopy = true;
        updateControls();
      }
      return;
    }
    useCopy = true;
    updateControls();
    try {
      await navigator.clipboard.writeText(share.text);
      if (ticket === generation) shareStatus.textContent = text('share_copied');
    } catch (error) {
      console.error('Report clipboard write failed', error instanceof Error ? error.name : 'Unknown error');
      if (ticket === generation) shareStatus.textContent = text('share_error');
    }
  });

  chatForm.addEventListener('submit', async event => {
    event.preventDefault();
    const question = message.value.trim();
    if (!question || !session || chatPending) return;
    const ticket = generation;
    const token = session.token;
    const previousReport = result?.technician_report ?? null;
    const hazards = detectDanger(safety.danger, [question]);
    const urgent = hazards.length ? dangerResult(language, hazards, previousReport?.scope ?? '') : null;
    if (urgent) show(retainReportContext(urgent, previousReport));
    appendChat(redactDisplay(question), 'user');
    message.value = '';
    chatPending = true;
    updateControls();
    try {
      const chatRequest = { request_id: newId(), case_token: token, language, message: question };
      const reply = await request('/chat', chatRequest);
      if (ticket !== generation) return;
      if (reply.status === 'expired') setSession(null);
      if (urgent && (reply.diagnosis?.outcome !== 'C' || reply.technician_report?.priority !== 'high')) {
        setSession(null);
        appendChat(urgent.message_keys.map(key => messageCopy(key, text)).join(' '), 'assistant');
        return;
      }
      if (reply.status === 'safety' || (reply.diagnosis?.outcome === 'C' && (urgent || result?.diagnosis?.outcome !== 'C'))) {
        show(retainReportContext(reply, previousReport));
      } else if (reply.energy_check && reply.diagnosis?.outcome !== 'C') {
        const previous = result ?? reply;
        show({ ...previous, energy_check: reply.energy_check,
          message_keys: reply.energy_check.rows.length
            ? previous.message_keys.filter(key => key !== 'energy_incomplete') : previous.message_keys });
      }
      if (reply.message_keys.length) appendChat(reply.message_keys.map(key => messageCopy(key, text)).join(' '), 'assistant');
      if (reply.chat_reply) appendChat(reply.chat_reply, 'assistant');
    } finally {
      if (ticket === generation) { chatPending = false; updateControls(); }
    }
  });

  applyLanguage();
}

start().catch(error => {
  console.error('SolarFix initialization failed', error instanceof Error ? error.name : 'Unknown error');
  byId('app-load-error').hidden = false;
  byId<HTMLButtonElement>('submit-report').disabled = true;
});
