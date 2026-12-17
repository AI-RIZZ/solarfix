import type * as Leaflet from 'leaflet';
import type { Text } from './results.js';

/** [name, latitude, longitude, households, 1 for a longhouse else 0, the place it was put near if approximate] */
export type Pin = [string, number, number, number, 0 | 1, string];
export type AreaPlaces = { source: string; listed: number; households: number; sares: Pin[] };
export const CATEGORIES = ['danger', 'no_power', 'night_cutoff', 'low_sun', 'allowance_used_up', 'technician_other'] as const;
export type Category = typeof CATEGORIES[number];
type Window = { status: 'complete'; homes: number; categories: Partial<Record<Category, number>>; danger_reported: boolean };
export type ReportArea = { lat: number; lon: number; radius_m: number; last_7d: Window; last_24h: Window | null };
export type Period = 'last_24h' | 'last_7d';
export type SpotSummary = { areas: number; homes: number; danger: boolean; categories: [Category, number][] };

const SARAWAK: [[number, number], [number, number]] = [[0.85, 109.55], [5.05, 115.7]];
// Below this zoom a 1 km circle is smaller than a few pixels, so each area also gets a dot.
const TAP_ZOOM = 12;
const DOT_ZOOM = 11;
const DOT_PIXELS = 7;
const BASES = {
  street: { url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', maxZoom: 19,
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' },
  satellite: { url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', maxZoom: 18,
    attribution: 'Imagery © Esri, Maxar, Earthstar Geographics' },
} as const;
type Base = keyof typeof BASES;

/** Case- and punctuation-insensitive match. "Rh" is short for "Rumah", "Ng" for "Nanga", "Kg" for "Kampung". */
export const searchKey = (name: string) => name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
  .replace(/^rumah\b/, 'rh').replace(/^nanga\b/, 'ng').replace(/^(kampung|kampong|kpg)\b/, 'kg');

/** The SARES place whose full name was typed, ignoring case, punctuation and a bracketed headman's name. */
export function exactPin(pins: Pin[], typed: string): Pin | undefined {
  const plain = (name: string) => searchKey(name.replace(/\([^)]*\)/g, ' '));
  const wanted = searchKey(typed);
  if (!wanted) return undefined;
  return pins.find(pin => searchKey(pin[0]) === wanted) ?? pins.find(pin => plain(pin[0]) === plain(typed));
}

let places: Promise<AreaPlaces> | undefined;
export function loadPlaces(): Promise<AreaPlaces> {
  places ??= fetch(new URL('content/area-places.json', import.meta.url)).then(response => {
    if (!response.ok) throw new Error('Map unavailable');
    return response.json() as Promise<AreaPlaces>;
  }).catch(error => { places = undefined; throw error; });
  return places;
}

export function findPin(pins: Pin[], query: string): Pin | undefined {
  const wanted = searchKey(query);
  if (!wanted) return undefined;
  return pins.find(pin => searchKey(pin[0]) === wanted) ?? pins.find(pin => searchKey(pin[0]).startsWith(wanted))
    ?? pins.find(pin => searchKey(pin[0]).includes(wanted));
}

/** Great-circle distance in metres. */
export function metres(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const rad = Math.PI / 180;
  const a = Math.sin((lat2 - lat1) * rad / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin((lon2 - lon1) * rad / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(a));
}

/** Add up the reports of every area whose circle covers the tapped spot. When zoomed out, where an area
 *  shows as a dot bigger than its real circle, `reach` widens the circle to the dot's size. */
export function summarise(areas: ReportArea[], period: Period, lat: number, lon: number, reach = 0): SpotSummary {
  const totals = new Map<Category, number>();
  let homes = 0, count = 0, danger = false;
  for (const area of areas) {
    const window = area[period];
    if (!window || metres(lat, lon, area.lat, area.lon) > Math.max(area.radius_m, reach)) continue;
    count += 1;
    homes += window.homes;
    danger ||= window.danger_reported;
    for (const category of CATEGORIES) {
      const value = window.categories[category] ?? 0;
      if (value) totals.set(category, (totals.get(category) ?? 0) + value);
    }
  }
  // Danger first, then the most reported problems.
  const categories = [...totals].sort(([a, x], [b, y]) => Number(b === 'danger') - Number(a === 'danger') || y - x);
  return { areas: count, homes, danger, categories };
}

/** Made-up reports around a few SARES villages, for the demo switch. */
export function demoAreas(pins: Pin[]): ReportArea[] {
  const pick = ['Long Napir', 'Long Moh', 'Long Lamai', 'Ba Abang'].map(name => pins.find(pin => pin[0].startsWith(name)))
    .concat(pins.filter((_, index) => index % 23 === 5).slice(0, 4)).filter((pin): pin is Pin => Boolean(pin));
  const mixes: Partial<Record<Category, number>>[] = [
    { low_sun: 4, no_power: 1 }, { night_cutoff: 3, allowance_used_up: 2 }, { low_sun: 3 }, { danger: 1, no_power: 3 },
    { technician_other: 3, night_cutoff: 1 }, { allowance_used_up: 4 }, { low_sun: 5, night_cutoff: 2 }, { no_power: 3 },
  ];
  return pick.flatMap((pin, index) => [0, 1].slice(0, index % 3 === 0 ? 2 : 1).map(step => {
    const categories = mixes[(index + step) % mixes.length];
    const homes = Math.max(3, Object.values(categories).reduce((sum, value) => sum + value, 0));
    const week: Window = { status: 'complete', homes, categories, danger_reported: Boolean(categories.danger) };
    return { lat: pin[1] + step * 0.009, lon: pin[2] + step * 0.007, radius_m: 800, last_7d: week, last_24h: step ? null : week };
  }));
}

export function mountAreaMap(text: Text, options: { demo: () => boolean; read: (key: string) => string | null; save: (key: string, value: string) => void }) {
  const get = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
  const card = get('area-map-card');
  const frame = get('area-map');
  const search = get<HTMLInputElement>('area-map-search');
  const names = get<HTMLDataListElement>('area-map-names');
  const spot = get('area-map-summary');
  const placedNote = get('area-map-placed');
  const toggles = { village: get<HTMLInputElement>('area-map-villages'), longhouse: get<HTMLInputElement>('area-map-longhouses'),
    reports: get<HTMLInputElement>('area-map-reports') };
  const baseButtons = [...card.querySelectorAll<HTMLButtonElement>('[data-base]')];
  const periodInputs = [...card.querySelectorAll<HTMLInputElement>('input[name="area-map-window"]')];
  let L: typeof Leaflet | undefined;
  let map: Leaflet.Map | undefined;
  let tiles: Leaflet.TileLayer | undefined;
  let data: AreaPlaces | undefined;
  let reports: ReportArea[] | undefined;
  let reportsFailed = false;
  let loading: Promise<void> | undefined;
  let base: Base = options.read('area-map-base') === 'satellite' ? 'satellite' : 'street';
  let period: Period = 'last_7d';
  let last: { lat: number; lon: number; reach: number; pin?: Pin } | undefined;
  const layers: Partial<Record<'village' | 'longhouse' | 'reports', Leaflet.LayerGroup>> = {};
  let marker: Leaflet.CircleMarker | undefined;
  // The details of a tapped place show in a card on the map, open until closed, another tap or a filter change.
  let popup: Leaflet.Popup | undefined;
  let cardOpen = false;

  const format = (value: number) => new Intl.NumberFormat('en-MY').format(value);
  const fill = (key: string, values: Record<string, string | number>) =>
    Object.entries(values).reduce((line, [name, value]) => line.replaceAll(`{${name}}`, String(value)), text(key));
  const areas = () => options.demo() ? demoAreas(data?.sares ?? []) : reports ?? [];

  function line(className: string, content: string): HTMLParagraphElement {
    const paragraph = document.createElement('p');
    paragraph.className = className;
    paragraph.textContent = content;
    return paragraph;
  }

  function paintBase(): void {
    if (!L || !map) return;
    tiles?.remove();
    const choice = BASES[base];
    // The site sends no referrer, but OpenStreetMap blocks tile requests without one. Send only the site's
    // address with the tiles, never the page or anything the resident typed.
    tiles = L.tileLayer(choice.url, { maxZoom: choice.maxZoom, attribution: choice.attribution, referrerPolicy: 'strict-origin' }).addTo(map);
    for (const button of baseButtons) button.setAttribute('aria-pressed', String(button.dataset.base === base));
    frame.classList.toggle('is-satellite', base === 'satellite');
  }

  function paintReports(): void {
    if (!L || !map) return;
    layers.reports?.remove();
    const group = L.layerGroup();
    for (const area of areas()) {
      const window = area[period];
      if (!window) continue;
      // Each area is the ~1 km GPS square a report came from. Circles are see-through, so where
      // areas overlap, or more homes reported, the shading builds up.
      L.circle([area.lat, area.lon], {
        radius: area.radius_m, interactive: false, className: 'area-map-report',
        color: window.danger_reported ? '#7a1010' : '#d32f2f', weight: window.danger_reported ? 3 : 1,
        dashArray: window.danger_reported ? '6 5' : undefined,
        fillColor: '#d32f2f', fillOpacity: Math.min(0.12 + window.homes * 0.025, 0.4),
      }).addTo(group);
      if (map.getZoom() < DOT_ZOOM) {
        L.circleMarker([area.lat, area.lon], {
          radius: DOT_PIXELS, interactive: false, className: 'area-map-report-dot', weight: window.danger_reported ? 3 : 1.5,
          color: window.danger_reported ? '#7a1010' : '#fff', fillColor: '#d32f2f', fillOpacity: 0.75,
        }).addTo(group);
      }
    }
    layers.reports = group;
    if (toggles.reports.checked) group.addTo(map);
  }

  function paintPins(pins: Pin[]): void {
    if (!L || !map) return;
    for (const [kind, value] of [['village', 0], ['longhouse', 1]] as const) {
      const group = L.layerGroup();
      for (const pin of pins.filter(pin => pin[4] === value)) {
        L.circleMarker([pin[1], pin[2]], {
          radius: 6, weight: 2, color: '#fff', fillOpacity: 1, className: `area-map-pin area-map-pin-${kind}`,
          fillColor: value ? '#2563c9' : '#2f7d6d', dashArray: pin[5] ? '3 2' : undefined,
        }).bindTooltip(pin[0]).on('click', event => { L!.DomEvent.stopPropagation(event); choose(pin); }).addTo(group);
      }
      layers[kind] = group;
      if (toggles[kind].checked) group.addTo(map);
    }
  }

  /** Close the card; when the resident closes it, also go back to the whole of Sarawak. */
  function closeCard(recentre = false): void {
    cardOpen = false;
    if (map && popup) map.closePopup(popup);
    if (recentre) map?.fitBounds(SARAWAK);
  }

  function describe(): void {
    const hint = line('area-map-hint', text('area_map_hint'));
    if (!last || !cardOpen) {
      spot.replaceChildren(hint);
      return;
    }
    const parts: HTMLElement[] = [];
    if (last.pin) {
      const [name, , , households, kind, near] = last.pin;
      parts.push(line('area-map-place', name));
      parts.push(line('area-map-kind', fill(kind ? 'area_map_picked_longhouse' : 'area_map_picked_village', { households: format(households) })));
      if (near) parts.push(line('area-map-approx', fill('area_map_approx', { near })));
    }
    if (options.demo()) parts.push(line('area-demo-banner', text('area_map_demo')));
    if (!options.demo() && reportsFailed) {
      parts.push(line('area-map-note', text('area_map_reports_unavailable')));
    } else {
      const result = summarise(areas(), period, last.lat, last.lon, last.reach);
      const when = text(period === 'last_24h' ? 'area_day' : 'area_week');
      if (!result.areas) {
        parts.push(line('area-map-none', fill('area_map_here_none', { period: when })));
      } else {
        if (result.danger) parts.push(line('area-map-danger', text('area_map_danger')));
        parts.push(line('area-map-homes', fill('area_map_here', { period: when, homes: format(result.homes) })));
        const list = document.createElement('ul');
        for (const [category, count] of result.categories) {
          const item = document.createElement('li');
          item.textContent = fill('area_map_category', { count: format(count), category: text(`area_category_${category}`) });
          list.append(item);
        }
        parts.push(list);
      }
    }
    if (!last.pin && data) {
      const nearest = data.sares.map(pin => ({ pin, distance: metres(last!.lat, last!.lon, pin[1], pin[2]) }))
        .sort((a, b) => a.distance - b.distance)[0];
      if (nearest && nearest.distance < 15000) {
        parts.push(line('area-map-nearest', fill('area_map_nearest', { name: nearest.pin[0], km: (nearest.distance / 1000).toFixed(1) })));
      }
    }
    // Screen readers hear the card through the status area under the map key.
    const said = line('sr-only', parts.map(part => part.textContent).join(' '));
    spot.replaceChildren(hint, said);
    if (!L || !map) return;
    const box = document.createElement('div');
    box.className = 'area-map-tap';
    box.append(...parts);
    // Wide and short, so it fits under the map buttons on a phone; long cards scroll inside.
    const size = map.getSize();
    popup ??= L.popup({ closeOnClick: false, autoPanPaddingTopLeft: [12, 104], autoPanPaddingBottomRight: [12, 56], className: 'area-map-popup' });
    // The width is the text column: the card adds 44 px of margins, and the map keeps 12 px each side.
    const width = Math.min(380, size.x - 80);
    Object.assign(popup.options, { maxWidth: width, minWidth: width, maxHeight: Math.max(160, size.y - 190) });
    popup.setLatLng([last.lat, last.lon]).setContent(box);
    if (!map.hasLayer(popup)) popup.openOn(map);
    // The page may be scrolled so the sticky header covers the top of the map: bring the card into view.
    const shown = popup;
    setTimeout(() => { if (map?.hasLayer(shown)) shown.getElement()?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }, 350);
  }

  function inspect(lat: number, lon: number, pin?: Pin): void {
    // A tap on a zoomed-out dot should count as a tap on its area.
    let reach = 0;
    if (map && map.getZoom() < DOT_ZOOM) {
      const point = map.latLngToContainerPoint([lat, lon]);
      reach = map.distance([lat, lon], map.containerPointToLatLng([point.x + DOT_PIXELS + 3, point.y]));
    }
    last = { lat, lon, reach, pin };
    cardOpen = true;
    if (L && map) {
      marker ??= L.circleMarker([lat, lon], { radius: 11, weight: 3, color: '#173b2d', fill: false, interactive: false });
      marker.setLatLng([lat, lon]).addTo(map);
      // Zoom in on the tapped place first, then open the card there.
      if (map.getZoom() < TAP_ZOOM || !map.getBounds().contains([lat, lon])) {
        let opened = false;
        const open = () => {
          if (opened) return;
          opened = true;
          if (cardOpen && last?.lat === lat && last.lon === lon) describe();
        };
        map.once('moveend', open);
        setTimeout(open, 900);
        map.setView([lat, lon], Math.max(map.getZoom(), TAP_ZOOM));
        return;
      }
    }
    describe();
  }

  function choose(pin: Pin, zoom = false): void {
    if (zoom && map) {
      toggles[pin[4] ? 'longhouse' : 'village'].checked = true;
      if (layers[pin[4] ? 'longhouse' : 'village'] && !map.hasLayer(layers[pin[4] ? 'longhouse' : 'village']!)) layers[pin[4] ? 'longhouse' : 'village']!.addTo(map);
    }
    inspect(pin[1], pin[2], pin);
  }

  function paintCounts(): void {
    if (!data) return;
    const count = (value: 0 | 1) => format(data!.sares.filter(pin => pin[4] === value).length);
    get('area-map-village-count').textContent = `(${count(0)})`;
    get('area-map-longhouse-count').textContent = `(${count(1)})`;
    placedNote.textContent = fill('area_map_placed', { placed: format(data.sares.length), listed: format(data.listed) });
  }

  async function load(): Promise<void> {
    const module = './leaflet.js';
    const [leaflet, loaded] = await Promise.all([import(module) as Promise<typeof Leaflet>, loadPlaces()]);
    L = leaflet;
    data = loaded;
    map = L.map(frame, { zoomSnap: 0.5, minZoom: 6, maxBounds: [[-1, 107.5], [7, 117.5]], zoomControl: false });
    L.control.zoom({ zoomInTitle: text('area_map_zoom_in'), zoomOutTitle: text('area_map_zoom_out') }).addTo(map);
    map.attributionControl.setPrefix(false);
    map.fitBounds(SARAWAK);
    // A tap beside an open card closes it; otherwise a tap opens a card there.
    map.on('click', event => { if (cardOpen) closeCard(true); else inspect(event.latlng.lat, event.latlng.lng); });
    map.on('popupclose', event => {
      if (event.popup !== popup) return;
      // Still open here means the resident closed it (the × button), so go back to the whole of Sarawak.
      if (cardOpen) map?.fitBounds(SARAWAK);
      cardOpen = false;
      marker?.remove();
      spot.replaceChildren(line('area-map-hint', text('area_map_hint')));
    });
    let dotted = map.getZoom() < DOT_ZOOM;
    map.on('zoomend', () => {
      if (dotted !== map!.getZoom() < DOT_ZOOM) { dotted = !dotted; paintReports(); }
    });
    paintBase();
    paintPins(loaded.sares);
    names.replaceChildren(...loaded.sares.map(([name]) => new Option(name)));
    paintCounts();
    card.classList.remove('is-loading');
    describe();
    void fetchReports();
  }

  async function fetchReports(): Promise<void> {
    try {
      const response = await fetch('/area/map', { cache: 'no-store', signal: AbortSignal.timeout(15000) });
      if (!response.ok) throw new Error('Reports unavailable');
      reports = ((await response.json()) as { areas: ReportArea[] }).areas;
      reportsFailed = false;
    } catch {
      reportsFailed = true;
    }
    paintReports();
    describe();
  }

  for (const kind of ['village', 'longhouse', 'reports'] as const) {
    toggles[kind].addEventListener('change', () => {
      const group = layers[kind];
      if (!group || !map) return;
      closeCard();
      if (toggles[kind].checked) group.addTo(map); else group.remove();
    });
  }
  for (const button of baseButtons) {
    button.addEventListener('click', () => {
      base = button.dataset.base === 'satellite' ? 'satellite' : 'street';
      options.save('area-map-base', base);
      paintBase();
    });
  }
  for (const input of periodInputs) {
    input.addEventListener('change', () => {
      if (!input.checked) return;
      period = input.value === 'last_24h' ? 'last_24h' : 'last_7d';
      closeCard();
      paintReports();
    });
  }
  get('area-map-reset').addEventListener('click', () => {
    // Reset means a fresh map: whole state in view, no search text and no picked spot.
    map?.fitBounds(SARAWAK);
    search.value = '';
    closeCard();
    last = undefined;
    marker?.remove();
    describe();
  });
  get('area-map-form').addEventListener('submit', event => {
    event.preventDefault();
    if (!data) return;
    const pin = findPin(data.sares, search.value);
    if (pin) choose(pin, true);
    else if (search.value.trim()) spot.replaceChildren(line('area-map-note', text('area_map_not_found')));
  });
  search.addEventListener('change', () => {
    const pin = data && findPin(data.sares, search.value);
    if (pin && searchKey(pin[0]) === searchKey(search.value)) choose(pin, true);
  });
  get('area-demo').addEventListener('change', () => { closeCard(); paintReports(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && cardOpen) closeCard(true); });

  return {
    /** Load Leaflet, the pins and the reports the first time the Around me tab opens. */
    show(): void {
      loading ??= load().catch(() => {
        loading = undefined;
        spot.replaceChildren(line('area-map-note', text('area_map_unavailable')));
      });
      // The tab was hidden while the map was laid out, so measure it again.
      requestAnimationFrame(() => map?.invalidateSize());
    },
    repaint(): void {
      paintCounts();
      describe();
    },
    /** The place last found by search or tapped on the map, which "Save my location" saves. */
    picked(): { lat: number; lon: number; name?: string } | undefined {
      return last && { lat: last.lat, lon: last.lon, name: last.pin?.[0] };
    },
    /** Fetch the report areas again, for the Refresh button. */
    async reload(): Promise<void> {
      if (data) await fetchReports();
    },
  };
}
