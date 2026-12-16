import { mountShell } from './shell.js';
import { mountPlanner } from './planner.js';
import { mountSystem } from './system.js';
import { detectDanger, detectReportDanger, redactDisplay, type DangerCatalog } from './safety.js';
import type { PreviewPhoto } from './photo.js';
import { mountForecast } from './forecast.js';
import type { DistrictNames } from './forecast-location.js';
import { applyPhotoCheck, assessmentDetails, assessmentIcon, dangerResult, diagnosisLabel, element, emptyResult, formatCaretakerReport, messageCopy, noticeCopy, renderPending, renderResult, retainReportContext, type AreaSignal, type CopyIn, type ForecastAdvice, type Language, type PhotoFindings, type ReportFacts, type Result } from './results.js';
import { mountCaretaker } from './caretaker.js';
import { queueReport, queuedReports, registerOffline, removeQueuedReport } from './offline.js';
import { mountOfflineEstimate } from './energy-offline.js';
import { mountAroundMe } from './around-me.js';

type Catalog = Record<string, string | Record<string, boolean>>;
type DemoName = 'rain' | 'sparks';
type PhotoCredit = { author: string; license: string; license_url: string; source: string };
type Demo = Record<Language, [string, string]> & { location: string; scope: string; photos?: string[]; photo_credits?: PhotoCredit[] };
type AttachedPhoto = { id: number; photo: PreviewPhoto | null; example: boolean; credit?: PhotoCredit };
const MAX_PHOTOS = 5;
const MAX_TEXT = 2000;
const tooLong = (value: string) => Array.from(value).length > MAX_TEXT;
// Read by the content check before any case is looked up, so someone in trouble gets help without a report.
const NO_CASE = 'A'.repeat(43);
const CONTENT_KEYS = ['content_refused', 'support_abuse', 'support_self_harm', 'injury_call_999'];
type CaseSession = { token: string; expiry: number };
type Contacts = { seb_hotline: string; seb_hotline_tel: string; seb_cares_url: string };

const fieldNames = ['location', 'scope', 'scope_detail', 'symptoms', 'weather_usage'] as const;
type FieldName = typeof fieldNames[number];
type DiagnosisRequest = Partial<Record<FieldName, string>> & {
  request_id: string;
  device_nonce: string;
  language: Language;
  photos?: PreviewPhoto[];
  assessment_version: 2;
  offline_replay?: boolean;
  slow_network?: boolean;
  demo_id?: Result['demo_id'];
  weather_evidence?: string;
  area?: ReturnType<ReturnType<typeof mountAroundMe>['selection']>;
};
const newId = () => crypto.randomUUID();
const cloudPreview = location.hostname.endsWith('.cloudfront.net');
const photoEnabled = document.querySelector<HTMLMetaElement>('meta[name="solarfix-photo-analysis"]')?.content === 'true';
const areaEnabled = document.querySelector<HTMLMetaElement>('meta[name="solarfix-around-me"]')?.content === 'true';

function byId<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Missing interface element ${id}`);
  return node as T;
}

async function loadJson<T>(path: string): Promise<T> {
  const response = await fetch(new URL(path, import.meta.url));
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
      cache: 'no-store', signal: AbortSignal.timeout(25000),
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
    // API Gateway answers 429 itself when the shared daily limit or the rate limit is reached; that is not the resident's mistake.
    const failure = response.status === 429 ? 'service_busy' : response.status < 500 && !response.ok ? 'invalid_request' : 'server_error';
    return emptyResult(body.language, 'unavailable', [failure]);
  }
}

async function start(): Promise<void> {
  const [en, ms, iba, safety, demos, defaults, system, placeNames, aliases, contacts] = await Promise.all([
    loadJson<Catalog>('content/i18n/en.json'), loadJson<Catalog>('content/i18n/ms.json'),
    loadJson<Catalog>('content/i18n/iba.json'), loadJson<{ danger: DangerCatalog }>('content/safety.json'),
    loadJson<Record<DemoName, Demo>>('content/demos.json'),
    loadJson<Parameters<typeof mountOfflineEstimate>[1]>('content/appliance_defaults.json'),
    loadJson<{ daily_allowance_wh: number; low_sun_threshold_hours: number }>('content/system_defaults.json'),
    loadJson<string[]>('content/place_names.json'),
    loadJson<Parameters<typeof mountOfflineEstimate>[4]>('content/appliance_aliases.json'),
    loadJson<Contacts>('content/contacts.json').catch(() => undefined),
  ]);
  const catalogs = { en, ms, iba };
  const languageSelect = byId<HTMLSelectElement>('language');
  const reportForm = byId<HTMLFormElement>('report-form');
  const chatForm = byId<HTMLFormElement>('chat-form');
  const fields = Object.fromEntries(fieldNames.map(key => [key, byId<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>(key)])) as Record<FieldName, HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>;
  const photoInput = byId<HTMLInputElement>('photo');
  const photoDrop = byId<HTMLLabelElement>('photo-drop');
  const photoPreviews = byId<HTMLUListElement>('photo-previews');
  const photoCredits = byId<HTMLElement>('photo-credits');
  const removePhoto = byId<HTMLButtonElement>('remove-photo');
  const photoStatus = byId<HTMLElement>('photo-status');
  const results = byId<HTMLElement>('results');
  const assessment = byId<HTMLElement>('assessment');
  const assessmentTitle = byId<HTMLHeadingElement>('assessment-title');
  const assessmentStatus = byId<HTMLElement>('assessment-status');
  const assessmentControls = byId<HTMLElement>('assessment-controls');
  const retryReport = byId<HTMLButtonElement>('retry-report');
  const retryTextOnly = byId<HTMLButtonElement>('retry-text-only');
  const shareReport = byId<HTMLButtonElement>('share-report');
  const shareStatus = byId<HTMLElement>('share-status');
  const caretakerActions = byId<HTMLElement>('caretaker-actions');
  const offlineBanner = byId<HTMLElement>('offline-banner');
  const queueNotice = byId<HTMLElement>('queue-notice');
  const queueInbox = byId<HTMLElement>('queue-inbox');
  const offlineEstimate = byId<HTMLElement>('offline-estimate');
  const clarification = byId<HTMLElement>('clarification');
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
  // Up to five photos; a null photo is still being resized. photoNotice is the last add's problem, if any.
  let photos: AttachedPhoto[] = [];
  let photoNotice: string | null = null;
  let photoVersion = 0;
  let photoSeq = 0;
  let result: Result | null = null;
  let forecastAdvice: ForecastAdvice | null = null;
  let generation = 0;
  let reportPending = false;
  let reportTimer: ReturnType<typeof setTimeout> | undefined;
  let slowReport = false;
  let retryPayload: DiagnosisRequest | null = null;
  let reportFacts: ReportFacts = {};
  let reportTime: Date | null = null;
  let nearby: AreaSignal | undefined;
  let nearbyVersion = 0;
  let chatPending = false;
  let session: CaseSession | null = null;
  let networkFailed = false;
  let slowNetwork = false;
  let flushing = false;
  let activeReportId: string | null = null;
  let retryWithoutPhoto = false;
  let pendingAnswer: { request_id: string; case_token: string; language: Language; answers: { id: string; text: string }[];
    slow_network: boolean; area_pending?: string; device_nonce?: string } | null = null;
  const offline = () => !navigator.onLine || networkFailed;

  // The report is not kept after a reload, so the chat must not answer about a case the page no longer shows.
  try { sessionStorage.removeItem('solarfix.case'); } catch { /* Storage is disabled. */ }

  // Iban keys under _review still hold the Malay words, so they count as borrowed too.
  const borrowedKeys = iba._review as Record<string, boolean>;
  const copyIn: CopyIn = (chosen, borrowed) => key => {
    const target = chosen ?? language;
    const value = catalogs[target][key] ?? (target === 'iba' ? ms[key] : undefined) ?? en[key];
    if (target === 'iba' && typeof value === 'string' && (iba[key] === undefined || borrowedKeys[key])) borrowed?.();
    return typeof value === 'string' ? value : key;
  };
  const text = copyIn();
  byId('photo-field').hidden = !photoEnabled;
  if (photoEnabled) document.querySelector<HTMLElement>('[data-text="footer_photo_privacy"]')!.dataset.text = 'footer_photo_privacy_enabled';
  const caretaker = mountCaretaker(text, () => { updateControls(); });
  const aroundMe = areaEnabled ? mountAroundMe(text, () => language,
    () => loadJson<DistrictNames>('content/district-names.json'), readStorage, saveStorage, () => {
      nearby = undefined;
      if (result) { renderAssessment(); refreshNearby(result); }
    }) : undefined;
  const renderPlanner = mountPlanner(defaults, system.daily_allowance_wh, text, copyIn);
  const renderSystem = mountSystem(text);
  const renderShell = mountShell(text, areaEnabled, caretaker);
  const renderOfflineEstimate = mountOfflineEstimate(offlineEstimate, defaults, system.daily_allowance_wh, text, aliases);
  void registerOffline().catch(() => { /* Online use remains available. */ });

  const forecast = mountForecast(byId('forecast'), cloudPreview, text, () => loadJson<DistrictNames>('content/district-names.json'), advice => {
    forecastAdvice = advice;
    if (result?.diagnosis?.outcome === 'B' && result.status !== 'safety') {
      renderAssessment();
    }
  });

  function setSession(value: CaseSession | null): void {
    session = value;
  }

  function updateControls(): void {
    const preparing = photoState() === 'photo_preparing';
    const urgentWhilePreparing = preparing && detectReportDanger(safety.danger, {
      location: fields.location.value, symptoms: fields.symptoms.value,
      weather_usage: fields.weather_usage.value, scope_detail: fields.scope_detail.value,
    }, placeNames).length > 0;
    submitReport.disabled = reportPending || (preparing && !urgentWhilePreparing);
    submitLabel.textContent = text(reportPending ? 'working' : 'submit');
    submitReport.setAttribute('aria-busy', String(reportPending && !result));
    sendChat.setAttribute('aria-busy', String(chatPending));
    byId<HTMLProgressElement>('report-progress').value = fieldNames.filter(key =>
      key !== 'scope_detail' && fields[key].value.trim()).length;
    message.disabled = chatPending || offline() || (reportPending && !session) || result?.status === 'needs_info';
    offlineBanner.hidden = !offline();
    offlineEstimate.hidden = !offline() || result?.status === 'safety' || result?.diagnosis?.outcome === 'C' || Boolean(result?.energy_check);
    sendChat.disabled = message.disabled;
    sendChat.textContent = text(offline() ? 'needs_signal' : chatPending ? 'chat_pending' : 'chat_send');
    chatHint.textContent = text(session ? 'chat_intro' : 'chat_wait');
    photoStatus.textContent = text(photoState()).replace('{count}', String(photos.length)).replace('{max}', String(MAX_PHOTOS));
    removePhoto.hidden = photos.length < 2;
    retryReport.hidden = !retryPayload || reportPending;
    retryTextOnly.hidden = !retryPayload?.photos?.length || !retryWithoutPhoto || reportPending;
    shareReport.hidden = !result?.technician_report && !result?.diagnosis;
    shareReport.textContent = text('copy_report');
    assessmentControls.hidden = retryReport.hidden && retryTextOnly.hidden;
    caretakerActions.hidden = shareReport.hidden;
    if (result && reportTime && !caretakerActions.hidden) {
      caretaker.controls(caretakerActions, result, reportFacts, reportDate(), offline());
    }
    byId('scope-detail-field').hidden = fields.scope.value !== 'other';
    for (const button of document.querySelectorAll<HTMLButtonElement>('[data-demo]')) {
      button.setAttribute('aria-pressed', String(button.dataset.demo === selectedDemo));
    }
  }

  function reportDate(): string {
    return (reportTime ?? new Date()).toLocaleString(language === 'en' ? 'en-MY' : 'ms-MY', { dateStyle: 'medium', timeStyle: 'short' });
  }

  function renderAssessment(): void {
    const helpOpen = Boolean(results.querySelector('details[data-disclosure="help"][open]'));
    assessment.append(assessmentControls, caretakerActions);
    assessmentControls.append(shareReport, shareStatus);
    results.setAttribute('aria-busy', String(reportPending && !result));
    if (reportPending && !result) renderPending(results, slowReport, text);
    else renderResult(results, result, language, text, forecastAdvice, system.low_sun_threshold_hours, nearby);
    const prepared = results.querySelector('.prepared-report');
    if (!prepared) return;
    const actions = element('div', 'prepared-actions');
    actions.append(caretakerActions, shareReport, shareStatus);
    const reportDetails = prepared.querySelector('details');
    prepared.insertBefore(actions, reportDetails);
    if (!contacts) return;
    const urgent = result?.status === 'safety' || result?.diagnosis?.outcome === 'C';
    const official = element('div', 'prepared-official');
    const phone = element('a', 'demo-button seb-call');
    phone.href = `tel:${contacts.seb_hotline_tel}`;
    phone.append(assessmentIcon('phone'), document.createTextNode(text('seb_call').replace('{number}', contacts.seb_hotline)));
    const portal = element('a', 'demo-button');
    portal.href = contacts.seb_cares_url;
    portal.target = '_blank';
    portal.rel = 'noopener';
    portal.append(assessmentIcon('external-link'), document.createTextNode(text('seb_open')));
    official.append(phone, portal, element('p', 'table-caption', text('seb_login')));
    if (urgent) {
      official.append(element('p', 'table-caption', text('seb_sares_hint')));
      actions.append(official);
    } else {
      const help = assessmentDetails('help', text('seb_still_help'), helpOpen);
      help.append(official);
      actions.append(help);
    }
  }

  function applyLanguage(): void {
    document.documentElement.lang = language;
    document.title = text('meta_title');
    languageSelect.value = language;
    for (const node of document.querySelectorAll<HTMLElement>('[data-text]')) node.textContent = text(node.dataset.text!);
    for (const node of document.querySelectorAll<HTMLElement>('[data-placeholder]')) node.setAttribute('placeholder', text(node.dataset.placeholder!));
    for (const node of document.querySelectorAll<HTMLElement>('[data-alt]')) node.setAttribute('alt', text(node.dataset.alt!));
    for (const node of document.querySelectorAll<HTMLElement>('[data-label]')) node.setAttribute('aria-label', text(node.dataset.label!));
    renderPhotos();
    updateControls();
    renderAssessment();
    renderOfflineEstimate();
    forecast.render();
    aroundMe?.repaint();
    renderPlanner();
    renderSystem();
    renderShell();
  }

  function clearFieldError(key: FieldName): void {
    fields[key].removeAttribute('aria-invalid');
    fields[key].removeAttribute('aria-describedby');
    document.getElementById(`${key}-error`)?.remove();
  }

  function showFieldErrors(missing: string[], message = 'required_field'): void {
    const keys = fieldNames.filter(key => missing.includes(key));
    for (const key of keys) {
      const field = fields[key];
      const note = element('span', 'field-error', text(message));
      note.dataset.text = message;
      note.id = `${key}-error`;
      field.setAttribute('aria-invalid', 'true');
      field.setAttribute('aria-describedby', note.id);
      field.after(note);
    }
    if (keys[0]) fields[keys[0]].focus();
  }

  function readyPhotos(): PreviewPhoto[] {
    return photos.flatMap(item => item.photo ? [item.photo] : []);
  }

  function sameAsAttached(sent: PreviewPhoto[]): boolean {
    const ready = readyPhotos();
    return sent.length === ready.length && sent.every((item, index) => item === ready[index]);
  }

  function photoState(): string {
    if (photos.some(item => !item.photo)) return 'photo_preparing';
    if (photoNotice) return photoNotice;
    return photos.length ? 'photo_count' : 'photo_optional';
  }

  function renderPhotos(): void {
    photoPreviews.replaceChildren(...photos.map((item, index) => {
      const tile = element('li', item.photo ? 'photo-preview' : 'photo-preview is-preparing');
      if (item.photo) {
        const image = element('img');
        image.src = `data:${item.photo.mime_type};base64,${item.photo.data}`;
        image.alt = text(item.example ? 'photo_example_alt' : 'photo_alt').replace('{n}', String(index + 1));
        tile.append(image);
      }
      if (item.example) tile.append(element('span', 'photo-badge', text('photo_example')));
      const remove = element('button', 'photo-remove', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', text('photo_remove_one').replace('{n}', String(index + 1)));
      remove.addEventListener('click', () => removePhotoItem(item));
      tile.append(remove);
      return tile;
    }));
    photoPreviews.hidden = !photos.length;
    // The example photos are from Wikimedia Commons; most licences ask for the author and licence to be named.
    const credits = photos.flatMap(item => item.credit ? [item.credit] : []);
    photoCredits.replaceChildren();
    if (credits.length) {
      photoCredits.append(`${text('photo_credits')} `);
      credits.forEach((credit, index) => {
        const author = element('a', '', credit.author);
        author.href = credit.source;
        author.target = '_blank';
        author.rel = 'noopener';
        const licence = credit.license_url ? element('a', '', credit.license) : document.createTextNode(credit.license);
        if (licence instanceof HTMLAnchorElement) { licence.href = credit.license_url; licence.target = '_blank'; licence.rel = 'noopener license'; }
        photoCredits.append(...(index ? ['; '] : []), author, ' (', licence, ')');
      });
    }
    photoCredits.hidden = !credits.length;
    const full = photos.length >= MAX_PHOTOS;
    photoDrop.classList.toggle('is-full', full);
    photoInput.disabled = full;
  }

  function photosChanged(): void {
    renderPhotos();
    updateControls();
  }

  function leaveDemo(): void {
    if (!selectedDemo) return;
    selectedDemo = null;
    forecast.setSuppressed(false);
  }

  // Photos are resized one at a time: five full-size phone photos decoded at once can exhaust a cheap phone's memory.
  async function addPhotos(sources: Array<File | Promise<File>>, credits?: PhotoCredit[]): Promise<void> {
    if (!sources.length) return;
    const example = Boolean(credits);
    if (!example) leaveDemo();
    const room = Math.max(0, MAX_PHOTOS - photos.length);
    photoNotice = sources.length > room ? 'photo_limit' : null;
    const version = photoVersion;
    const added = sources.slice(0, room).map((source, index) => ({ source, item: { id: ++photoSeq, photo: null, example, credit: credits?.[index] } as AttachedPhoto }));
    photos = [...photos, ...added.map(entry => entry.item)];
    photosChanged();
    const { examplePhoto, resizePhoto } = await import('./photo.js');
    for (const { source, item } of added) {
      try {
        const file = await source;
        const ready = example ? await examplePhoto(file) : await resizePhoto(file);
        if (version !== photoVersion || !photos.includes(item)) continue;
        item.photo = ready;
      } catch (error) {
        if (version !== photoVersion) return;
        photos = photos.filter(entry => entry !== item);
        photoNotice = error instanceof Error && error.message === 'HEIC decode unavailable' ? 'photo_heic_error' : 'photo_error';
      }
      photosChanged();
    }
  }

  function removePhotoItem(item: AttachedPhoto): void {
    photos = photos.filter(entry => entry !== item);
    photoNotice = null;
    // The example's pictures belong to it: removing one makes it the resident's own report.
    if (item.example) leaveDemo();
    photosChanged();
    photoInput.focus();
  }

  function clearPhoto(): void {
    photoVersion++;
    photoInput.value = '';
    photoNotice = null;
    photos = [];
    photosChanged();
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
    retryWithoutPhoto = false;
    pendingAnswer = null;
    reportFacts = {};
    reportTime = null;
    chatPending = false;
    assessmentStatus.textContent = '';
    shareStatus.textContent = '';
    clarification.replaceChildren();
    clarification.hidden = true;
    for (const key of fieldNames) clearFieldError(key);
    renderAssessment();
    forecast.setSuppressed(false);
    updateControls();
  }

  function fillDemo(name: DemoName): void {
    const example = demos[name];
    selectedDemo = name;
    forecast.setSuppressed(true);
    fields.location.value = example.location;
    fields.scope.value = example.scope;
    fields.scope_detail.value = '';
    [fields.symptoms.value, fields.weather_usage.value] = example[language];
    updateControls();
    if (photoEnabled && example.photos?.length) {
      void addPhotos(example.photos.map(async path => {
        const response = await fetch(new URL(path, document.baseURI));
        if (!response.ok) throw new Error('Example photo unavailable');
        return new File([await response.blob()], path.split('/').pop() ?? 'example.jpg', { type: 'image/jpeg' });
      }), example.photo_credits ?? []);
    }
  }

  function show(value: Result): void {
    result = value;
    nearby = undefined;
    if (value.reported_weather) forecast.setReportedWeather(['rain', 'cloud', 'rain_and_cloud'].includes(value.reported_weather));
    if (value.diagnosis) reportTime ??= new Date();
    const hideForecast = Boolean(value.demo_id || selectedDemo) || value.status === 'safety' ||
      (value.diagnosis?.outcome === 'C' && value.diagnosis.reason !== 'battery_not_holding_charge');
    forecast.setSuppressed(hideForecast);
    renderAssessment();
    updateControls();
    if (value.status === 'needs_info') showQuestions(value.questions ?? []);
    else { clarification.hidden = true; clarification.replaceChildren(); }
    if (!hideForecast) void forecast.fromVillage(fields.location.value);
    if (!value.area_grant) refreshNearby(value);
  }

  function refreshNearby(value: Result): void {
    const version = ++nearbyVersion;
    if (aroundMe) void aroundMe.assessmentSignal(value).then(signal => {
      if (signal && result === value && version === nearbyVersion) { nearby = signal; renderAssessment(); }
    });
  }

  function followAreaResult(response: Result, ticket: number): void {
    const grant = response.area_grant;
    if (!aroundMe || !grant || response.demo_id) return;
    requestAnimationFrame(() => setTimeout(async () => {
      if (ticket !== generation) return;
      const explain = response.status === 'complete' &&
        (!response.report_district || response.report_district === aroundMe.selection()?.district);
      const addendum = await aroundMe.publish(grant, deviceNonce, explain);
      if (ticket === generation && result === response) refreshNearby(response);
      if (addendum && ticket === generation && result === response && response.status === 'complete') {
        result.area_explanation = addendum;
        renderAssessment();
      }
    }, 0));
  }

  function revealAssessment(): void {
    const diagnosis = result?.diagnosis;
    assessmentStatus.textContent = diagnosis ? diagnosisLabel(result!, text)
      : result?.message_keys.map(key => messageCopy(key, text)).join(' ') || text('assessment');
    if (!assessment.getClientRects().length) return;
    assessmentTitle.focus({ preventScroll: true });
    const instant = result?.status === 'safety' || diagnosis?.outcome === 'C' || matchMedia('(prefers-reduced-motion: reduce)').matches;
    assessment.scrollIntoView({ block: 'start', behavior: instant ? 'instant' : 'smooth' });
  }

  function appendChat(content: string, author: 'assistant' | 'user' | 'notice', spoken?: Language): void {
    const bubble = element('p', `chat-bubble ${author}`, content);
    if (spoken) bubble.lang = spoken;
    chatLog.append(bubble);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function showQuestions(questions: NonNullable<Result['questions']>): void {
    clarification.replaceChildren();
    clarification.hidden = false;
    const form = element('form', 'clarification-form');
    const inputs = questions.map(question => {
      const label = element('label', 'field', question.text);
      const input = element('input');
      input.name = `answer_${question.id}`;
      input.maxLength = 400;
      input.required = true;
      label.append(input);
      form.append(label);
      const chips = element('div', 'assessment-controls');
      for (const reply of question.quick_replies ?? []) {
        const chip = element('button', 'demo-button', reply);
        chip.type = 'button';
        chip.addEventListener('click', () => { input.value = reply; pendingAnswer = null; });
        chips.append(chip);
      }
      form.append(chips);
      input.addEventListener('input', () => { pendingAnswer = null; });
      return { question, input };
    });
    const send = element('button', 'demo-button', text('send_answers'));
    form.append(send);
    clarification.append(form);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!session || chatPending || (offline() && !navigator.onLine)) return;
      const answers = inputs.map(({ question, input }) => ({ id: question.id, text: input.value.trim() }));
      if (answers.some(answer => !answer.text)) return;
      const areaPending = result?.area_pending;
      pendingAnswer ??= { request_id: newId(), case_token: session.token, language, answers, slow_network: slowNetwork,
        ...(areaPending ? { area_pending: areaPending, device_nonce: deviceNonce } : {}) };
      const hazards = detectDanger(safety.danger, answers.map(answer => answer.text));
      if (hazards.length) {
        const urgent = retainReportContext(dangerResult(language, hazards, ''), result?.technician_report ?? null);
        show(urgent);
        revealAssessment();
      }
      const ticket = generation;
      chatPending = true;
      const started = performance.now();
      send.disabled = true;
      send.textContent = text('working');
      const reply = await request('/chat', pendingAnswer);
      if (ticket !== generation) return;
      chatPending = false;
      send.disabled = false;
      if (performance.now() - started > 15000) slowNetwork = true;
      if (reply.status === 'unavailable' || reply.status === 'conflict') {
        networkFailed = reply.message_keys.includes('connection_error');
        slowNetwork = true;
        if (pendingAnswer) pendingAnswer.slow_network = true;
        send.textContent = text('answer_retry');
        updateControls();
        return;
      }
      networkFailed = false;
      if (hazards.length && reply.status !== 'safety') return;
      for (const answer of answers) appendChat(redactDisplay(answer.text), 'user');
      pendingAnswer = null;
      if (reply.case_token && reply.expires_at) setSession({ token: reply.case_token, expiry: reply.expires_at });
      if (reply.status === 'expired') setSession(null);
      show(reply);
      followAreaResult(reply, ticket);
      if (reply.status !== 'needs_info') revealAssessment();
    });
    clarification.scrollIntoView({ block: 'nearest' });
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
    aroundMe?.restoreConsent();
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
    });
  }
  fields.location.addEventListener('change', () => {
    if (!selectedDemo) void forecast.fromVillage(fields.location.value);
  });
  reportForm.addEventListener('input', event => {
    if (!(event.target instanceof HTMLElement) || !fieldNames.includes(event.target.id as FieldName)) return;
    if (selectedDemo) forecast.setSuppressed(false);
    selectedDemo = null;
    if (event.target === fields.location) forecast.clearVillage();
    if (event.target === fields.weather_usage || event.target === fields.symptoms) {
      forecast.setReportedWeather(/\b(?:rain(?:y|ing)?|cloud(?:y|s)?|hujan|mendung|ujan)\b/iu.test(
        `${fields.weather_usage.value} ${fields.symptoms.value}`));
    }
    clearFieldError(event.target.id as FieldName);
    updateControls();
  });
  removePhoto.addEventListener('click', () => {
    if (photos.some(item => item.example)) leaveDemo();
    clearPhoto();
    photoInput.focus();
  });
  photoInput.addEventListener('change', () => {
    const files = [...photoInput.files ?? []];
    photoInput.value = '';
    void addPhotos(files);
  });
  // Drag and drop onto the photo card. Dropped files that are not pictures are ignored.
  let dragDepth = 0;
  const photoField = byId<HTMLElement>('photo-field');
  photoField.addEventListener('dragenter', event => {
    if (!event.dataTransfer?.types.includes('Files')) return;
    event.preventDefault();
    dragDepth++;
    photoDrop.classList.add('is-dragging');
  });
  photoField.addEventListener('dragover', event => {
    if (!event.dataTransfer?.types.includes('Files')) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = photos.length >= MAX_PHOTOS ? 'none' : 'copy';
  });
  photoField.addEventListener('dragleave', () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) photoDrop.classList.remove('is-dragging');
  });
  photoField.addEventListener('drop', event => {
    if (!event.dataTransfer?.files.length) return;
    event.preventDefault();
    dragDepth = 0;
    photoDrop.classList.remove('is-dragging');
    const files = [...event.dataTransfer.files].filter(file => file.type.startsWith('image/') || /\.(?:heic|heif)$/i.test(file.name));
    if (!files.length) {
      photoNotice = 'photo_error';
      updateControls();
      return;
    }
    void addPhotos(files);
  });

  function queueMessage(key: string, timestamp?: number): void {
    queueNotice.hidden = false;
    queueNotice.textContent = timestamp === undefined ? text(key) : text(key).replace('{time}', new Date(timestamp).toLocaleString(language === 'en' ? 'en-MY' : 'ms-MY'));
  }

  async function saveOffline(payload: DiagnosisRequest): Promise<void> {
    try {
      const now = Date.now();
      await queuedReports(now);
      const saved = await queueReport({ id: payload.request_id, savedAt: now, language: payload.language,
        scope: payload.scope, symptoms: payload.symptoms, scope_detail: payload.scope_detail, weather_usage: payload.weather_usage });
      queueMessage(saved ? 'queue_saved' : 'queue_full', now);
    } catch { queueMessage('queue_error'); }
  }

  async function flushQueue(): Promise<void> {
    if (flushing || offline() || reportPending || chatPending) return;
    flushing = true;
    try {
      const pending = await queuedReports();
      if (pending.expired) queueMessage('queue_expired');
      let sent = 0;
      for (const item of pending.reports) {
        if (offline() || reportPending || chatPending || result?.status === 'needs_info') break;
        const payload: DiagnosisRequest = { request_id: item.id, device_nonce: deviceNonce, language: item.language,
          scope: item.scope, scope_detail: item.scope_detail, symptoms: item.symptoms, weather_usage: item.weather_usage,
          assessment_version: 2, offline_replay: true, slow_network: true };
        const ticket = generation;
        const response = await request('/diagnose', payload);
        if (response.status === 'unavailable' || response.status === 'conflict') {
          if (response.message_keys.includes('connection_error')) {
            networkFailed = true;
            updateControls();
          }
          break;
        }
        await removeQueuedReport(item.id);
        sent++;
        const openReport = () => {
          resetCase();
          activeReportId = item.id;
          reportTime = new Date(item.savedAt);
          reportFacts = { symptoms: redactDisplay(item.symptoms ?? ''), scope: item.scope, scope_detail: item.scope_detail };
          if (response.case_token && response.expires_at) setSession({ token: response.case_token, expiry: response.expires_at });
          show(response);
          revealAssessment();
        };
        if (ticket === generation && (!result || activeReportId === item.id)) openReport();
        else {
          queueInbox.hidden = false;
          const button = element('button', 'demo-button', text('queue_open').replace('{time}', new Date(item.savedAt).toLocaleTimeString()));
          button.type = 'button';
          button.addEventListener('click', openReport);
          queueInbox.append(button);
        }
      }
      if (sent && sent === pending.reports.length && !pending.expired) queueNotice.hidden = true;
    } catch { /* Retry when the app opens or reconnects. */ }
    finally { flushing = false; }
  }

  function connectivityChanged(): void {
    networkFailed = !navigator.onLine;
    renderAssessment();
    updateControls();
    forecast.render();
    if (!offline()) void flushQueue();
  }

  async function enrichPhoto(payload: DiagnosisRequest, token: string, attachments: PreviewPhoto[], ticket: number): Promise<void> {
    let findings: PhotoFindings | null = null;
    try {
      const response = await fetch('/photo-check', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
        signal: AbortSignal.timeout(15000),
        body: JSON.stringify({ request_id: newId(), case_token: token, language: payload.language, photos: attachments }),
      });
      if (response.ok) {
        const value = await response.json();
        if (Array.isArray(value.observations) && Array.isArray(value.components)) findings = value;
      }
    } catch { /* The safety result remains visible even when the upload fails. */ }
    if (ticket !== generation || !result?.technician_report || result.diagnosis?.outcome !== 'C') return;
    show({ ...result, technician_report: applyPhotoCheck(result.technician_report, findings, text) });
    if (sameAsAttached(attachments)) clearPhoto();
  }

  async function assess(payload: DiagnosisRequest, omittedPhoto = false): Promise<Result | undefined> {
    if (reportPending) return;
    const hazards = detectReportDanger(safety.danger, payload, placeNames);
    if (photoState() === 'photo_preparing' && !hazards.length) return;
    resetCase();
    if (payload.demo_id) forecast.setSuppressed(true);
    const ticket = generation;
    activeReportId = payload.request_id;
    reportTime = new Date();
    reportFacts = {
      location: redactDisplay(payload.location ?? ''), symptoms: redactDisplay(payload.symptoms ?? ''),
      scope: payload.scope, scope_detail: redactDisplay(payload.scope_detail ?? ''),
    };
    const urgent = hazards.length ? dangerResult(language, hazards, payload.scope ?? '') : null;
    if (urgent && payload.demo_id) urgent.demo_id = payload.demo_id;
    if (urgent?.technician_report && payload.photos?.length) urgent.technician_report.photo.status = 'checking';
    if (urgent?.technician_report) {
      urgent.technician_report.location = reportFacts.location ?? null;
      urgent.technician_report.symptoms = reportFacts.symptoms ?? null;
      urgent.technician_report.scope_detail = reportFacts.scope_detail;
      urgent.technician_report.weather_usage = redactDisplay(payload.weather_usage ?? '');
    }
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
    const started = performance.now();
    try {
      if (offline() && !navigator.onLine) {
        if (urgent?.technician_report && payload.photos?.length) {
          urgent.technician_report.photo.status = 'review';
          show(urgent);
        }
        if (!payload.demo_id) await saveOffline(payload);
        // Don't leave "Checking your report…" behind: say it was saved for later.
        if (!urgent) assessmentStatus.textContent = queueNotice.textContent ?? '';
        return;
      }
      const requestBody = { ...payload, slow_network: payload.slow_network || slowNetwork };
      if (urgent) delete requestBody.photos;
      else if (!payload.demo_id) requestBody.weather_evidence = await forecast.evidenceFor(payload.location ?? '');
      if (ticket !== generation) return;
      const response = await request('/diagnose', requestBody);
      if (ticket !== generation) return;
      if (performance.now() - started > 15000) slowNetwork = true;
      networkFailed = response.message_keys.includes('connection_error');
      const failure = response.message_keys.find(key => key === 'connection_error' || key === 'server_error' || key === 'service_busy');
      if (failure || response.status === 'conflict') {
        retryPayload = payload;
        retryWithoutPhoto = Boolean(payload.photos?.length && failure && failure !== 'service_busy');
        if (failure !== 'service_busy') slowNetwork = true;
      }
      if (networkFailed && !payload.demo_id) await saveOffline(payload);
      const outcome = response.diagnosis?.outcome;
      if (urgent && (outcome !== 'C' || response.technician_report?.priority !== 'high')) {
        if (urgent.technician_report && payload.photos?.length) urgent.technician_report.photo.status = 'review';
        if (failure) show({ ...urgent, message_keys: [...urgent.message_keys, failure] });
        return response;
      }
      if (response.case_token && response.expires_at) setSession({ token: response.case_token, expiry: response.expires_at });
      if (urgent && payload.photos?.length && response.technician_report) response.technician_report.photo.status = response.case_token ? 'checking' : 'review';
      if (omittedPhoto && response.diagnosis && response.technician_report?.photo.status !== 'provided') {
        if (response.technician_report) response.technician_report.photo.status = 'weak_signal';
        else response.photo_delivery = 'weak_signal';
      }
      show(response);
      followAreaResult(response, ticket);
      if (urgent && payload.photos?.length && response.case_token) void enrichPhoto(payload, response.case_token, payload.photos, ticket);
      else if (payload.photos?.length && !failure && sameAsAttached(payload.photos)) clearPhoto();
      if (response.missing_fields.length) {
        showFieldErrors(response.missing_fields);
        assessmentStatus.textContent = text('needs_input');
      } else if (!urgent) {
        revealAssessment();
      }
      if (!failure && response.status !== 'conflict') void removeQueuedReport(payload.request_id).catch(() => {});
      return response;
    } finally {
      if (ticket === generation) {
        clearTimeout(reportTimer);
        reportPending = false;
        updateControls();
      }
    }
  }

  let placing = false;
  fields.location.addEventListener('focus', () => { void aroundMe?.reportArea(''); }, { once: true });
  reportForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (placing) return;
    const values = Object.fromEntries(fieldNames.map(key => [key, fields[key].value.trim()]));
    if (!values.scope) delete values.scope;
    if (!values.symptoms) {
      // Nothing to assess yet: point at the empty fields without spending a request.
      const missing = (['scope', 'symptoms', 'weather_usage'] as const).filter(key => !values[key]);
      for (const key of fieldNames) clearFieldError(key);
      showFieldErrors([...missing]);
      fields[missing[0]].focus();
      return;
    }
    const long = (['symptoms', 'weather_usage'] as const).filter(key => tooLong(fields[key].value));
    if (long.length) {
      for (const key of fieldNames) clearFieldError(key);
      showFieldErrors(long, 'text_too_long');
      return;
    }
    placing = true;
    let area;
    try { area = selectedDemo ? undefined : await aroundMe?.reportArea(values.location ?? ''); } finally { placing = false; }
    void assess({ ...values, request_id: newId(), device_nonce: deviceNonce, language, assessment_version: 2,
      ...(selectedDemo ? { demo_id: selectedDemo === 'rain' ? 'rainy_days' : selectedDemo } : { area }),
      ...(photoEnabled && readyPhotos().length ? { photos: readyPhotos() } : {}) });
  });

  retryReport.addEventListener('click', () => {
    if (retryPayload) void assess(retryPayload);
  });
  retryTextOnly.addEventListener('click', () => {
    if (!retryPayload) return;
    const { photos: _discarded, ...payload } = retryPayload;
    clearPhoto();
    void assess(payload, true);
  });

  shareReport.addEventListener('click', async () => {
    if (!result || !reportTime) return;
    const ticket = generation;
    const timestamp = reportDate();
    const report = formatCaretakerReport(result, reportFacts, timestamp, text);
    shareStatus.textContent = '';
    try {
      await navigator.clipboard.writeText(report);
      if (ticket === generation) shareStatus.textContent = text('share_copied');
    } catch (error) {
      console.error('Report clipboard write failed', error instanceof Error ? error.name : 'Unknown error');
      if (ticket === generation) shareStatus.textContent = text('share_error');
    }
  });

  // The words stay in the box until they fit. A cut question could get a wrong answer.
  function checkMessage(): boolean {
    const problem = tooLong(message.value) ? 'text_too_long' : message.value && !message.value.trim() ? 'ef_blank' : '';
    const note = byId<HTMLElement>('message-error');
    note.hidden = !problem;
    note.dataset.text = problem;
    note.textContent = problem ? text(problem) : '';
    message.setAttribute('aria-invalid', String(Boolean(problem)));
    return !problem;
  }
  message.addEventListener('input', checkMessage);

  chatForm.addEventListener('submit', async event => {
    event.preventDefault();
    const question = message.value.trim();
    if (!checkMessage() || !question || message.disabled) return;
    const ticket = generation;
    const previousReport = result?.technician_report ?? null;
    const hazards = detectDanger(safety.danger, [question]);
    const urgent = hazards.length ? dangerResult(language, hazards, previousReport?.scope ?? '') : null;
    if (urgent) { show(retainReportContext(urgent, previousReport)); revealAssessment(); }
    appendChat(redactDisplay(question), 'user');
    message.value = '';
    if (!session && urgent) {
      appendChat(urgent.message_keys.map(key => messageCopy(key, text)).join(' '), 'assistant');
      updateControls();
      return;
    }
    const token = session?.token ?? NO_CASE;
    chatPending = true;
    updateControls();
    try {
      const chatRequest = { request_id: newId(), case_token: token, language, message: question, assessment_version: 2 as const };
      const reply = await request('/chat', chatRequest);
      if (ticket !== generation) return;
      networkFailed = reply.message_keys.includes('connection_error');
      if (token === NO_CASE) {
        const help = reply.message_keys.filter(key => CONTENT_KEYS.includes(key));
        appendChat(help.length ? help.map(key => messageCopy(key, text)).join(' ') : text('chat_submit_first')
          .replace('{form}', text('form_title')).replace('{button}', text('submit')), 'assistant');
        return;
      }
      if (reply.status === 'expired') setSession(null);
      const spoken = reply.reply_language ?? language;
      let borrowed = false;
      const copy = copyIn(spoken, () => { borrowed = true; });
      if (urgent && (reply.diagnosis?.outcome !== 'C' || reply.technician_report?.priority !== 'high')) {
        setSession(null);
        appendChat(urgent.message_keys.map(key => messageCopy(key, text)).join(' '), 'assistant');
        return;
      }
      if (reply.status === 'safety' || (reply.diagnosis?.outcome === 'C' && (urgent || result?.diagnosis?.outcome !== 'C'))) {
        show(retainReportContext(reply, previousReport));
        if (!urgent) revealAssessment();
      } else if (reply.energy_check && reply.diagnosis?.outcome !== 'C') {
        const previous = result ?? reply;
        show({ ...previous, energy_check: reply.energy_check,
          message_keys: reply.energy_check.rows.length
            ? previous.message_keys.filter(key => key !== 'energy_incomplete') : previous.message_keys });
      }
      for (const notice of reply.notices ?? []) {
        if (notice.code === 'iban_partial') borrowed = true;
        else appendChat(noticeCopy(notice, spoken, copy), 'notice', spoken);
      }
      if (reply.message_keys.length) appendChat(reply.message_keys.map(key => messageCopy(key, copy)).join(' '), 'assistant', spoken);
      if (reply.chat_reply) appendChat(reply.chat_reply, 'assistant', spoken);
      if (borrowed) appendChat(noticeCopy({ code: 'iban_partial' }, spoken, copy), 'notice', spoken);
    } finally {
      if (ticket === generation) { chatPending = false; updateControls(); }
    }
  });

  applyLanguage();
  window.addEventListener('online', connectivityChanged);
  window.addEventListener('offline', connectivityChanged);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') connectivityChanged();
  });
  if (navigator.onLine) void flushQueue();
  else void queuedReports().then(pending => {
    if (pending.expired) queueMessage('queue_expired');
    else if (pending.reports[0]) queueMessage('queue_saved', pending.reports[0].savedAt);
  }).catch(() => {});
}

start().catch(error => {
  console.error('SolarFix initialization failed', error instanceof Error ? error.name : 'Unknown error');
  byId('app-load-error').hidden = false;
  delete document.documentElement.dataset.entry;
  byId('cover').hidden = true;
  byId('safety').hidden = false;
  byId<HTMLButtonElement>('submit-report').disabled = true;
});
