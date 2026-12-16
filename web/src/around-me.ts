import { element, type AreaSignal, type Language, type Result, type Text } from './results.js';
import type { DistrictNames } from './forecast-location.js';
import { areaQuery, coarseCell, districtCode, GPS_OPTIONS, normalizeHouseCode, type AreaSelectors } from './around-me-location.js';
import { exactPin, loadPlaces, mountAreaMap } from './area-map.js';

const AREA_STORAGE = 'solarfix.area';
const CHOICE_STORAGE = 'solarfix.area-opt-in';
const categories = ['night_cutoff', 'allowance_used_up', 'low_sun', 'no_power', 'technician_other', 'danger'] as const;
type Category = typeof categories[number];
type Period = 'last_24h' | 'last_7d';
type SavedCode = { code: string; name?: string; district?: string };
type Selection = { house?: SavedCode; cell?: { value: string; saved_at: string; name?: string }; district?: string };
type WindowSummary = { status: 'below_threshold' | 'complete'; homes?: number; categories?: Partial<Record<Category, number>>;
  danger_reported: boolean; latest_danger_hour?: string };
type Periods = Record<Period, WindowSummary>;
type Summary = { longhouse: Periods | null; district: Periods | null };
type CodeReply = { status: 'exact' | 'suggested' | 'unlisted'; code?: string; name?: string; district?: string; proof?: string };
type Confirmation = { entered: string; lookup: CodeReply; fromLink: boolean };

const demoSummary: Summary = {
  longhouse: { last_24h: { status: 'complete', homes: 4, categories: { night_cutoff: 4, danger: 1 }, danger_reported: true },
    last_7d: { status: 'complete', homes: 8, categories: { night_cutoff: 6, low_sun: 4, danger: 1 }, danger_reported: true } },
  district: { last_24h: { status: 'complete', homes: 9, categories: { low_sun: 7, no_power: 3 }, danger_reported: false },
    last_7d: { status: 'complete', homes: 18, categories: { low_sun: 14, no_power: 6 }, danger_reported: false } },
};

function resultSignal(window: WindowSummary, result: Result, name: string, saved: boolean, demo: boolean): AreaSignal {
  const reason = result.diagnosis?.reason;
  const category: Category = reason === 'low_sun' || reason === 'allowance_used_up' ? reason :
    result.report_pattern === 'no_power' ? 'no_power' :
    result.report_pattern === 'night_cutoff' || reason === 'battery_not_holding_charge' ? 'night_cutoff' : 'technician_other';
  const count = window.categories?.[category] ?? 0;
  return { count: window.status === 'complete' && (window.homes ?? 0) >= 3 && count >= 3 ? count : null,
    name, saved, demo, category };
}

async function areaRequest<T>(path: string, payload?: object): Promise<T> {
  const response = await fetch(path, {
    cache: 'no-store',
    ...(payload ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) } : {}),
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw new Error('Area request unavailable');
  return response.json() as Promise<T>;
}

function readSelection(read: (key: string) => string | null): { selection: Selection; legacyDistrict?: string } {
  try {
    const data = JSON.parse(read(AREA_STORAGE) ?? '{}') as Selection | null;
    if (!data || typeof data !== 'object') return { selection: {} };
    return { selection: {
      house: typeof data.house?.code === 'string' && normalizeHouseCode(data.house.code) === data.house.code ? data.house : undefined,
      cell: typeof data.cell?.value === 'string' && /^-?\d{1,2}\.\d{2}_-?\d{1,3}\.\d{2}$/.test(data.cell.value) ? data.cell : undefined,
      district: typeof data.district === 'string' ? data.district : undefined,
    }, legacyDistrict: typeof data.house?.code === 'string' ? districtCode(data.house.code) : undefined };
  } catch { return { selection: {} }; }
}

export function mountAroundMe(text: Text, language: () => Language, getDistricts: () => Promise<DistrictNames>,
  read: (key: string) => string | null, save: (key: string, value: string) => void,
  onAreaChange: () => void = () => {}) {
  const get = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
  const tablist = get('app-tabs');
  const reportTab = get<HTMLButtonElement>('report-tab');
  const aroundTab = get<HTMLButtonElement>('around-tab');
  const reportPanel = get('report-panel');
  const areaPanel = get('around-panel');
  const optIn = get<HTMLInputElement>('area-opt-in');
  const demo = get<HTMLInputElement>('area-demo');
  const selectionBar = get('area-selected');
  const gps = get<HTMLButtonElement>('area-gps');
  const setupStatus = get('area-setup-status');
  const confirmBox = get('area-confirm');
  const status = get('area-status');
  const cards = get('area-cards');
  const weather = get('area-weather');
  const shareDialog = get<HTMLDialogElement>('area-share-dialog');
  const print = get<HTMLButtonElement>('area-print');
  const shareUrl = get<HTMLInputElement>('area-share-url');
  const qr = get('area-share-qr');
  const forget = get<HTMLButtonElement>('area-forget');
  const savePlace = get<HTMLButtonElement>('area-save');
  const refreshButton = get<HTMLButtonElement>('area-refresh');
  const map = mountAreaMap(text, { demo: () => demo.checked, read, save });
  const stored = readSelection(read);
  let saved = stored.selection;
  let legacyDistrict = stored.legacyDistrict;
  let districts: DistrictNames = {};
  let availableDistricts: Promise<DistrictNames> | undefined;
  let summary: Summary | undefined;
  let period: Period = 'last_24h';
  let visible = false;
  let locationPending = false;
  let setupKey = '';
  let districtNotice: { code: string; district: string } | undefined;
  let statusKey = '';
  let sunLow = false;
  let requestVersion = 0;
  let codeVersion = 0;
  let confirmation: Confirmation | undefined;
  let presentedConfirmation: Confirmation | undefined;
  let presentedLanguage: Language | undefined;
  let expires: ReturnType<typeof setTimeout> | undefined;

  const district = () => saved.house?.district ?? saved.district;
  const allAreas = (): AreaSelectors => ({ lh: saved.house?.code, cell: saved.cell?.value, district: district() });
  const hasArea = () => Boolean(saved.house || saved.cell || district());
  const replace = (copy: string, params: Record<string, string>) => copy.replace(/\{(\w+)\}/g, (_, key) => params[key] ?? '');

  function button(label: string, action: () => void, css = 'demo-button'): HTMLButtonElement {
    const item = element('button', css, text(label));
    item.type = 'button';
    item.addEventListener('click', action);
    return item;
  }

  function paint(): void {
    if (!visible) return;
    selectionBar.replaceChildren();
    if (hasArea() && !demo.checked) {
      const label = saved.house ? replace(text('area_house_saved'), { house: saved.house.name ?? saved.house.code }) +
        (saved.house.name ? '' : ` (${text('area_unlisted')})`) :
        saved.cell ? (saved.cell.name ? replace(text('area_place_saved'), { place: saved.cell.name }) : text('area_cell_saved')) :
        replace(text('area_district_saved'), { district: districts[district() ?? '']?.[0] ?? text('area_district') });
      selectionBar.append(element('strong', '', label));
      if (saved.house) selectionBar.append(button('area_share', () => void offerShare()));
    } else {
      selectionBar.append(element('span', 'area-none-saved', text('area_none_saved')));
    }
    // Clear stays in view at all times, and is simply unavailable while there is nothing to clear.
    forget.disabled = !hasArea() || demo.checked;
    savePlace.disabled = demo.checked;
    gps.hidden = demo.checked;
    gps.disabled = locationPending;
    setupStatus.textContent = districtNotice ? replace(text('area_district_code_set'), districtNotice) : setupKey ? text(setupKey) : '';
    status.hidden = !statusKey || demo.checked;
    status.textContent = status.hidden ? '' : text(statusKey);
    const current = demo.checked ? demoSummary : summary;
    get('area-period').hidden = !current || (!current.longhouse && !current.district);
    cards.replaceChildren();
    if (current) paintCards(current);
    if (!demo.checked && district() && !saved.house && !saved.cell) cards.append(element('p', 'table-caption', text('area_district_only')));
    weather.hidden = !sunLow || demo.checked;
    weather.textContent = weather.hidden ? '' : text('area_past_sun');
    paintConfirmation();
  }

  function paintCards(current: Summary): void {
    const longhouse = current.longhouse?.[period];
    const region = current.district?.[period];
    const warnings = [longhouse, region].filter(entry => entry?.danger_reported);
    if (warnings.length) {
      const card = element('article', 'card area-summary area-danger');
      card.append(element('h2', '', text('area_danger_title')), element('p', '', text('area_danger')));
      const recent = warnings.map(item => item?.latest_danger_hour ?? '').sort().at(-1);
      if (recent) {
        const time = element('time', '', new Intl.DateTimeFormat(language() === 'en' ? 'en-MY' : 'ms-MY', {
          dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuching',
        }).format(new Date(recent)));
        time.dateTime = recent;
        card.append(time);
      }
      addCard(card);
    }
    if (longhouse) addCard(summaryCard(demo.checked || saved.house ? 'area_house' : 'area_nearby', longhouse));
    if (region) addCard(summaryCard('area_your_district', region));
  }

  function addCard(card: HTMLElement): void {
    if (demo.checked) card.prepend(element('p', 'area-demo-banner', text('area_demo_banner')));
    cards.append(card);
  }

  function summaryCard(title: string, data: WindowSummary): HTMLElement {
    const card = element('article', 'card area-summary');
    card.append(element('h2', '', text(title)));
    if (data.status === 'below_threshold') {
      card.append(element('p', '', text('area_few')));
      return card;
    }
    const list = element('ul');
    const windowText = text(period === 'last_24h' ? 'area_in_day' : 'area_in_week');
    for (const category of categories) {
      const count = data.categories?.[category];
      if (!count) continue;
      const homes = replace(text(count === 1 ? 'area_one_home' : 'area_many_homes'), { count: String(count) });
      list.append(element('li', '', replace(text('area_count_sentence'), { homes, problem: text(`area_category_${category}`), period: windowText })));
    }
    card.append(list);
    return card;
  }

  function paintConfirmation(): void {
    if (presentedConfirmation === confirmation && presentedLanguage === language()) return;
    presentedConfirmation = confirmation;
    presentedLanguage = language();
    confirmBox.replaceChildren();
    confirmBox.hidden = !confirmation;
    if (!confirmation) return;
    const { lookup, entered, fromLink } = confirmation;
    const copy = replace(text(lookup.status === 'suggested' ? 'area_suggestion' : 'area_confirm_link'), {
      house: lookup.name ?? entered, district: districts[lookup.district ?? '']?.[0] ?? '',
    });
    const question = element('p', '', copy);
    const yes = button('area_yes', () => void acceptCode(confirmation!));
    const no = button('area_no', () => {
      confirmation = undefined;
      if (fromLink) closeLink();
      else saveArea({ ...saved, house: { code: entered } });
      paint();
    });
    confirmBox.append(question, element('div', 'assessment-controls'));
    confirmBox.lastElementChild?.append(yes, no);
  }

  function closeLink(): void {
    if (location.hash.startsWith('#around-me?')) history.replaceState(null, '', '#around-me');
  }

  function saveArea(value: Selection, notice?: typeof districtNotice): void {
    legacyDistrict = undefined;
    saved = value;
    save(AREA_STORAGE, JSON.stringify(saved));
    setupKey = '';
    districtNotice = notice;
    confirmation = undefined;
    closeLink();
    void refresh();
    onAreaChange();
    if (visible && !demo.checked) (notice ? gps : aroundTab).focus();
  }

  async function acceptCode(choice: Confirmation): Promise<void> {
    const version = ++codeVersion;
    const { entered, lookup } = choice;
    try {
      const match = lookup.proof ? await areaRequest<CodeReply>('/longhouse-code', { code: entered, proof: lookup.proof }) : lookup;
      if (version !== codeVersion || confirmation !== choice) return;
      if (lookup.proof && !match.code) throw new Error('Missing confirmation');
      saveArea({ ...saved, house: { code: match.code ?? entered, name: match.name, district: match.district } });
    } catch {
      if (version !== codeVersion) return;
      setupKey = 'area_unavailable';
      paint();
    }
  }

  async function enterCode(raw: string, fromLink = false): Promise<void> {
    const districtId = districtCode(raw);
    const code = normalizeHouseCode(raw);
    const version = ++codeVersion;
    confirmation = undefined;
    districtNotice = undefined;
    setupKey = code || districtId ? 'area_loading' : 'area_invalid_code';
    paint();
    if (districtId) {
      if (fromLink) { closeLink(); setupKey = 'area_district_code_unknown'; paint(); return; }
      await fillDistricts();
      if (version !== codeVersion || !visible || demo.checked) return;
      const name = districts[districtId]?.[0];
      if (!name) { setupKey = 'area_district_code_unknown'; paint(); return; }
      saveArea({ ...saved, house: undefined, district: districtId }, { code: districtId.toUpperCase(), district: name });
      return;
    }
    if (!code) { if (fromLink) closeLink(); return; }
    try {
      await fillDistricts();
      const match = await areaRequest<CodeReply>('/longhouse-code', { code });
      if (version !== codeVersion || !visible || demo.checked) return;
      if (fromLink || match.status === 'suggested') {
        confirmation = { entered: code, lookup: match, fromLink };
        setupKey = '';
        paint();
        confirmBox.querySelector('button')?.focus();
      } else saveArea({ ...saved, house: { code, name: match.name, district: match.district } });
    } catch {
      if (version !== codeVersion) return;
      setupKey = 'area_unavailable';
      paint();
    }
  }

  async function fillDistricts(): Promise<void> {
    availableDistricts ??= getDistricts().catch(error => { availableDistricts = undefined; throw error; });
    districts = await availableDistricts.catch(() => ({}));
    if (legacyDistrict && (saved.district || Object.keys(districts).length)) {
      const migrated = saved.district ?? (Object.hasOwn(districts, legacyDistrict) ? legacyDistrict : undefined);
      legacyDistrict = undefined;
      saved = { ...saved, district: migrated };
      save(AREA_STORAGE, JSON.stringify(saved));
      void refresh();
      onAreaChange();
    }
  }

  async function refresh(afterReport = false): Promise<void> {
    const version = ++requestVersion;
    clearTimeout(expires);
    summary = undefined;
    sunLow = false;
    statusKey = '';
    if ((!visible && !afterReport) || demo.checked || !hasArea() || !navigator.onLine) { paint(); return; }
    statusKey = 'area_loading';
    paint();
    const selectedDistrict = district();
    if (visible && selectedDistrict) void areaRequest<{past_sun?: {low_days: number}}>('/forecast', { district_id: selectedDistrict })
      .then(reply => { if (version === requestVersion) { sunLow = (reply.past_sun?.low_days ?? 0) >= 3; paint(); } })
      .catch(() => {});
    try {
      const data = await areaRequest<Summary>(`/area?${areaQuery(allAreas())}`);
      if (version !== requestVersion) return;
      summary = data;
      statusKey = '';
      expires = setTimeout(() => {
        if (version !== requestVersion) return;
        summary = undefined;
        paint();
        if (visible && navigator.onLine) void refresh();
      }, 300_000);
      paint();
    } catch {
      if (version === requestVersion) { statusKey = 'area_unavailable'; paint(); }
    }
  }

  async function offerShare(): Promise<void> {
    const house = saved.house;
    if (!house || !normalizeHouseCode(house.code)) return;
    const url = new URL(location.href);
    url.search = '';
    url.hash = `around-me?lh=${encodeURIComponent(house.code)}`;
    shareUrl.value = url.href;
    get('area-print-name').textContent = house.name ?? house.code;
    get<HTMLAnchorElement>('area-whatsapp').href = `https://wa.me/?text=${encodeURIComponent(url.href)}`;
    get('area-copy-status').textContent = '';
    qr.replaceChildren();
    print.disabled = true;
    shareDialog.showModal();
    try {
      const module = './area-qr.js';
      const { renderSVG } = await import(module) as typeof import('uqr');
      if (!shareDialog.open || shareUrl.value !== url.href) return;
      const svg = new DOMParser().parseFromString(renderSVG(url.href, { border: 4 }), 'image/svg+xml').documentElement;
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', text('area_print'));
      qr.replaceChildren(document.importNode(svg, true));
      print.disabled = false;
    } catch { if (shareDialog.open) get('area-copy-status').textContent = text('area_unavailable'); }
  }

  function openRoute(): void {
    const [anchor, rawQuery] = location.hash.split('?', 2);
    visible = anchor === '#around-me';
    reportPanel.hidden = visible;
    areaPanel.hidden = !visible;
    reportTab.setAttribute('aria-selected', String(!visible));
    aroundTab.setAttribute('aria-selected', String(visible));
    reportTab.tabIndex = visible ? -1 : 0;
    aroundTab.tabIndex = visible ? 0 : -1;
    const code = visible ? new URLSearchParams(rawQuery).get('lh') : null;
    confirmation = undefined;
    ++codeVersion;
    if (visible) map.show();
    if (visible || legacyDistrict) void fillDistricts().then(paint);
    if (code !== null) void enterCode(code, true);
    void refresh();
  }

  function goTo(nearby: boolean): void {
    const hash = nearby ? '#around-me' : '#report';
    if (location.hash !== hash) history.pushState(null, '', hash);
    openRoute();
  }

  const restoreConsent = () => { optIn.checked = read(CHOICE_STORAGE) === 'yes'; };
  tablist.hidden = false;
  get('area-consent').hidden = false;
  reportPanel.setAttribute('role', 'tabpanel');
  reportPanel.setAttribute('aria-labelledby', 'report-tab');
  restoreConsent();
  demo.checked = false;
  optIn.addEventListener('change', () => save(CHOICE_STORAGE, optIn.checked ? 'yes' : 'no'));
  reportTab.addEventListener('click', () => goTo(false));
  aroundTab.addEventListener('click', () => goTo(true));
  tablist.addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const nearby = event.key === 'End' || (event.key !== 'Home' && !visible);
    goTo(nearby);
    (nearby ? aroundTab : reportTab).focus();
  });
  window.addEventListener('hashchange', openRoute);
  window.addEventListener('online', () => { if (visible && !demo.checked) void refresh(); });
  window.addEventListener('offline', () => { if (visible && !demo.checked) {
    ++requestVersion;
    clearTimeout(expires);
    summary = undefined;
    sunLow = false;
    statusKey = 'area_unavailable';
    paint();
  } });
  demo.addEventListener('change', () => { confirmation = undefined; ++codeVersion; void refresh(); onAreaChange(); });
  get('area-period').addEventListener('change', event => {
    period = (event.target as HTMLInputElement).value === 'last_7d' ? 'last_7d' : 'last_24h';
    paint();
  });
  forget.addEventListener('click', () => { saveArea({}); gps.focus(); });
  savePlace.addEventListener('click', () => {
    const place = map.picked();
    if (!place) {
      setupKey = 'area_save_pick_first';
      paint();
      get('area-map-search').focus();
      return;
    }
    // A searched or tapped place replaces any saved longhouse or district, as only the newest place counts.
    saveArea({ cell: { value: coarseCell(place.lat, place.lon), saved_at: new Date().toISOString().slice(0, 10), ...(place.name ? { name: place.name } : {}) } });
    savePlace.focus();
  });
  refreshButton.addEventListener('click', async () => {
    if (refreshButton.getAttribute('aria-busy') === 'true') return;
    refreshButton.setAttribute('aria-busy', 'true');
    setupKey = '';
    try { await Promise.all([refresh(), map.reload()]); }
    finally {
      refreshButton.removeAttribute('aria-busy');
      if (statusKey !== 'area_unavailable') setupKey = 'area_refreshed';
      paint();
    }
  });
  gps.addEventListener('click', () => {
    if (locationPending) return;
    const fallback = () => { locationPending = false; setupKey = 'area_gps_fallback'; paint(); gps.focus(); };
    if (!navigator.geolocation) { fallback(); return; }
    locationPending = true;
    setupKey = 'area_gps_wait';
    paint();
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      locationPending = false;
      if (!Number.isFinite(coords.latitude) || !Number.isFinite(coords.longitude)) { fallback(); return; }
      saveArea({ ...saved, cell: { value: coarseCell(coords.latitude, coords.longitude), saved_at: new Date().toISOString().slice(0, 10) } });
    }, fallback, GPS_OPTIONS);
  });
  get('area-copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(shareUrl.value); get('area-copy-status').textContent = text('area_copied'); }
    catch { shareUrl.select(); get('area-copy-status').textContent = text('area_copy_manual'); }
  });
  print.addEventListener('click', () => window.print());
  openRoute();

  return {
    repaint: () => { map.repaint(); if (visible) void fillDistricts().then(paint); },
    restoreConsent,
    selection: () => hasArea() ? { ...allAreas(), share: optIn.checked } : undefined,
    /** The saved area, or else the SARES village or longhouse typed in the report, so a report placed by name reaches the map. */
    reportArea: async (typed: string) => {
      if (hasArea()) return { ...allAreas(), share: optIn.checked };
      try {
        const pin = exactPin((await loadPlaces()).sares, typed);
        return pin ? { cell: coarseCell(pin[1], pin[2]), share: optIn.checked } : undefined;
      } catch { return undefined; }
    },
    assessmentSignal: async (result: Result): Promise<AreaSignal | undefined> => {
      if (!result.diagnosis || result.status !== 'complete' || result.diagnosis.outcome === 'A') return undefined;
      if (demo.checked && result.demo_id && demoSummary.district) {
        return resultSignal(demoSummary.district.last_24h, result, result.past_sun?.area_label ?? text('area_district'), false, true);
      }
      if (result.demo_id || !navigator.onLine) return undefined;
      const reportDistrict = result.report_district;
      if (!reportDistrict && !hasArea()) return undefined;
      const query = areaQuery(reportDistrict ? { district: reportDistrict } : allAreas());
      try {
        const current = (!reportDistrict || query === areaQuery(allAreas()) ? summary : undefined) ??
          await areaRequest<Summary>(`/area?${query}`);
        if (!reportDistrict && query !== areaQuery(allAreas())) return undefined;
        availableDistricts ??= getDistricts().catch(error => { availableDistricts = undefined; throw error; });
        const names = await availableDistricts.catch((): DistrictNames => ({}));
        if (!reportDistrict && query !== areaQuery(allAreas())) return undefined;
        const window = (reportDistrict ? current.district : current.longhouse ?? current.district)?.last_24h;
        if (!window) return undefined;
        const name = reportDistrict ? names[reportDistrict]?.[0] ?? reportDistrict
          : current.longhouse ? saved.house?.name ?? saved.house?.code ?? names[district() ?? '']?.[0] ?? text('area_nearby')
          : names[district() ?? '']?.[0] ?? district() ?? text('area_district');
        return resultSignal(window, result, name, !reportDistrict, false);
      } catch { /* The assessment can be used without the area summary. */ }
      return undefined;
    },
    publish: async (grant: string, nonce: string, explain: boolean): Promise<string | undefined> => {
      try {
        const share = optIn.checked;
        const reply = await areaRequest<{ explanation_addendum?: string }>('/area/report', {
          grant, device_nonce: nonce, share, explain,
        });
        if (share) await refresh(true);
        return reply.explanation_addendum;
      } catch { return undefined; }
    },
  };
}
