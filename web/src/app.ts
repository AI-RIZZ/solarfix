import { detectDanger, redactDisplay, type DangerCatalog } from './safety.js';
import { resizePhoto, type PreviewPhoto } from './photo.js';
import { mountForecast } from './forecast.js';
import type { DistrictNames } from './forecast-location.js';
import { dangerResult, element, emptyResult, renderResult, retainReportContext, type ForecastAdvice, type Language, type Result } from './results.js';

type Catalog = Record<string, string | Record<string, boolean>>;
type DemoName = 'rain' | 'sparks';
type Demo = Record<Language, [string, string]> & { location: string; scope: string };
type CaseSession = { token: string; expiry: number };

const fieldNames = ['location', 'scope', 'scope_detail', 'symptoms', 'weather_usage'] as const;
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

async function request(path: string, body: unknown): Promise<Result> {
  const res = await fetch(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    cache: 'no-store', signal: AbortSignal.timeout(cloudPreview ? 32000 : 12000),
  });
  const result = await res.json() as Result;
  if (typeof result.status !== 'string' || !Array.isArray(result.message_keys)) throw new Error('Invalid response');
  return result;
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
  const fields = Object.fromEntries(fieldNames.map(key => [key, byId<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>(key)])) as Record<(typeof fieldNames)[number], HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>;
  const photoInput = byId<HTMLInputElement>('photo');
  const removePhoto = byId<HTMLButtonElement>('remove-photo');
  const photoStatus = byId<HTMLElement>('photo-status');
  const results = byId<HTMLElement>('results');
  const assessment = byId<HTMLElement>('assessment');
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
  let chatPending = false;
  let session: CaseSession | null = null;

  try {
    const stored = JSON.parse(readStorage('solarfix.case', true) ?? 'null') as CaseSession | null;
    if (stored && /^[A-Za-z0-9_-]{43}$/.test(stored.token) && stored.expiry * 1000 > Date.now()) session = stored;
  } catch { /* Treat a malformed stored case as expired. */ }

  const text = (key: string) => {
    if (cloudPreview) {
      if (key === 'preview') key = 'aws_preview';
      if (key === 'temporarily_unavailable' || key === 'connection_error') key = 'aws_unavailable';
    }
    const value = catalogs[language][key] ?? en[key];
    return typeof value === 'string' ? value : key;
  };

  const forecast = mountForecast(byId('forecast'), cloudPreview, text, () => loadJson<DistrictNames>('content/district-names.json'), advice => {
    forecastAdvice = advice;
    if (result?.diagnosis?.outcome === 'B' && result.status !== 'safety') {
      renderResult(results, result, language, text, forecastAdvice);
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
    byId('scope-detail-field').hidden = fields.scope.value !== 'other';
    for (const button of document.querySelectorAll<HTMLButtonElement>('[data-demo]')) {
      button.setAttribute('aria-pressed', String(button.dataset.demo === selectedDemo));
    }
  }

  function applyLanguage(): void {
    document.documentElement.lang = language;
    languageSelect.value = language;
    for (const node of document.querySelectorAll<HTMLElement>('[data-text]')) node.textContent = text(node.dataset.text!);
    for (const node of document.querySelectorAll<HTMLElement>('[data-placeholder]')) node.setAttribute('placeholder', text(node.dataset.placeholder!));
    for (const node of document.querySelectorAll<HTMLElement>('[data-alt]')) node.setAttribute('alt', text(node.dataset.alt!));
    updateControls();
    renderResult(results, result, language, text, forecastAdvice);
    forecast.render();
  }

  function clearErrors(): void {
    for (const key of fieldNames) fields[key].removeAttribute('aria-invalid');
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
    chatPending = false;
    clearErrors();
    renderResult(results, null, language, text);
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
    const hideForecast = value.status === 'safety' || value.diagnosis?.outcome === 'C';
    forecast.setSuppressed(hideForecast);
    renderResult(results, value, language, text, forecastAdvice);
    if (!hideForecast) void forecast.fromVillage(fields.location.value);
  }

  function revealAssessment(): void {
    if (matchMedia('(max-width: 650px)').matches) assessment.scrollIntoView({ block: 'start' });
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
    if (!(event.target instanceof HTMLElement) || !fieldNames.includes(event.target.id as typeof fieldNames[number])) return;
    selectedDemo = null;
    if (event.target === fields.location) forecast.clearVillage();
    event.target.removeAttribute('aria-invalid');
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

  reportForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (reportPending) return;
    resetCase();
    const ticket = generation;
    const values = Object.fromEntries(fieldNames.map(key => [key, fields[key].value.trim()]));
    if (!values.scope) delete values.scope;
    const hazards = detectDanger(safety.danger, Object.values(values));
    const urgent = hazards.length ? dangerResult(language, hazards, fields.scope.value) : null;
    if (urgent) { show(urgent); revealAssessment(); }
    reportPending = true;
    updateControls();
    try {
      const response = await request('/diagnose', {
        ...values, request_id: newId(), device_nonce: deviceNonce, language, ...(photo ? { photo } : {}),
      });
      if (ticket !== generation) return;
      const outcome = response.diagnosis?.outcome;
      if (urgent && (outcome !== 'C' || response.technician_report?.priority !== 'high')) return;
      if (response.case_token && response.expires_at) setSession({ token: response.case_token, expiry: response.expires_at });
      show(response);
      if (response.missing_fields.length) {
        for (const key of response.missing_fields) document.getElementById(key)?.setAttribute('aria-invalid', 'true');
        document.getElementById(response.missing_fields[0])?.focus();
      } else {
        revealAssessment();
      }
    } catch {
      if (ticket !== generation || urgent) return;
      show(emptyResult(language, 'unavailable', ['connection_error']));
      revealAssessment();
    } finally {
      if (ticket === generation) { reportPending = false; updateControls(); }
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
      const reply = await request('/chat', { request_id: newId(), case_token: token, language, message: question });
      if (ticket !== generation) return;
      if (reply.status === 'expired') setSession(null);
      if (urgent && (reply.diagnosis?.outcome !== 'C' || reply.technician_report?.priority !== 'high')) {
        setSession(null);
        appendChat(urgent.message_keys.map(text).join(' '), 'assistant');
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
      if (reply.message_keys.length) appendChat(reply.message_keys.map(text).join(' '), 'assistant');
      if (reply.chat_reply) appendChat(reply.chat_reply, 'assistant');
    } catch {
      if (ticket !== generation) return;
      if (urgent) setSession(null);
      appendChat(urgent ? urgent.message_keys.map(text).join(' ') : text('connection_error'), 'assistant');
    } finally {
      if (ticket === generation) { chatPending = false; updateControls(); }
    }
  });

  applyLanguage();
}

start().catch(() => {
  const results = byId('results');
  results.append(element('p', 'status-message', 'SolarFix could not load. Please reload the page.'));
  byId<HTMLButtonElement>('submit-report').disabled = true;
});
