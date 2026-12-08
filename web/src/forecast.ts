import { matchForecastDistrict, type DistrictNames } from './forecast-location.js';
import { element, type ForecastAdvice, type Text } from './results.js';

type District = { district_id: string; name: string };
type Forecast = {
  status: 'complete';
  district: string;
  days: { date: string; condition: string }[];
  low_sun_days: number;
  tonight_limit_wh: number | null;
  sources: ('met' | 'solar')[];
  weather_evidence?: string;
  today_sun_hours?: number | null;
  normal_sun_hours?: number;
};
type ForecastResponse = Forecast | { status: 'confirm'; districts: District[] }
  | { status: 'invalid_place' | 'no_match' | 'unavailable' };

export function mountForecast(panel: HTMLElement, enabled: boolean, text: Text,
  loadDistrictNames: () => Promise<DistrictNames>, onAdvice: (advice: ForecastAdvice | null) => void) {
  const details = panel.querySelector('details')!;
  const input = panel.querySelector('input')!;
  const search = panel.querySelector('button')!;
  const results = panel.querySelector('#forecast-result')!;
  let districtNames: Promise<DistrictNames> | null = null;
  let active: AbortController | null = null;
  let response: ForecastResponse | null = null;
  let suppressed = false;
  let villageVersion = 0;
  let checkedVillage = '';
  let villagePending: Promise<void> | undefined;
  let reportedWet = false;
  const snapshotKey = 'solarfix.forecast-summary';
  let fetchedAt = 0;
  try {
    const saved = JSON.parse(localStorage.getItem(snapshotKey) ?? 'null') as { response: Forecast; at: number } | null;
    if (!navigator.onLine && saved && Date.now() - saved.at <= 24 * 60 * 60 * 1000) {
      response = saved.response;
      fetchedAt = saved.at;
    }
  } catch { /* The live forecast is still available when storage is unavailable. */ }

  function render(): void {
    panel.hidden = !enabled || suppressed;
    search.disabled = active !== null;
    search.textContent = text(active ? 'forecast_searching' : 'forecast_search');
    results.replaceChildren();
    if (panel.hidden) return;
    if (!navigator.onLine && fetchedAt && Date.now() - fetchedAt > 24 * 60 * 60 * 1000) response = null;
    if (active) results.append(element('p', 'table-caption', text('forecast_searching')));
    if (!response) return;

    if (response.status === 'confirm') {
      results.append(element('p', 'table-caption', text('forecast_confirm')));
      const options = element('div', 'forecast-options');
      for (const district of response.districts) {
        const button = element('button', 'demo-button', district.name);
        button.type = 'button';
        button.addEventListener('click', () => void lookup({ district_id: district.district_id }));
        options.append(button);
      }
      results.append(options);
    } else if (response.status === 'invalid_place' || response.status === 'no_match') {
      results.append(element('p', 'table-caption', text('forecast_no_match')));
    } else if (response.status === 'complete') {
      const region = element('section', 'result-section');
      region.append(element('h3', '', `${text('forecast_next_days')} · ${response.district}`));
      const days = element('ul', 'forecast-days');
      const date = new Intl.DateTimeFormat(document.documentElement.lang, {
        weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC',
      });
      for (const day of response.days) {
        const row = element('li');
        const icon = day.condition === 'rain' || day.condition === 'storm' ? '☂'
          : day.condition === 'unknown' ? '—' : day.condition === 'dry' || day.condition === 'sun' ? '☀' : '☁';
        const symbol = element('span', '', icon);
        symbol.setAttribute('aria-hidden', 'true');
        row.append(symbol, element('strong', '', date.format(new Date(`${day.date}T00:00:00Z`))),
          element('span', '', text(`forecast_day_${day.condition}`)));
        days.append(row);
      }
      region.append(days);
      if (response.low_sun_days) {
        const limit = response.tonight_limit_wh !== null && response.tonight_limit_wh < 3000 ? response.tonight_limit_wh : null;
        const message = text(limit === null ? 'forecast_low_sun_warning' : 'forecast_low_sun_limit')
          .replace('{days}', String(response.low_sun_days))
          .replace('{wh}', new Intl.NumberFormat('en-MY').format(limit ?? 0));
        region.append(element('p', 'status-message', message));
      }
      if (response.low_sun_days) {
        region.append(element('p', 'status-message', text('weather_rain_midday')));
      }
      if ((!response.low_sun_days || reportedWet) && navigator.onLine && response.today_sun_hours != null && response.normal_sun_hours != null && response.today_sun_hours >= response.normal_sun_hours) {
        region.append(element('p', 'status-message', text(reportedWet ? 'weather_good_sun_local' : 'weather_good_sun')));
      }
      if (!navigator.onLine && fetchedAt) {
        region.append(element('p', 'table-caption', text('weather_as_of').replace('{time}', new Date(fetchedAt).toLocaleString(document.documentElement.lang))));
      }
      region.append(element('p', 'table-caption', text('forecast_guide')));
      for (const source of response.sources) {
        const credit = element('a', '', text(`forecast_source_${source}`));
        credit.href = source === 'met' ? 'https://developer.data.gov.my/realtime-api/weather' : 'https://open-meteo.com/';
        const line = element('p', 'table-caption');
        line.append(credit);
        region.append(line);
      }
      results.append(region);
    }
  }

  async function lookup(payload: { place: string } | { district_id: string }): Promise<void> {
    if (!enabled || suppressed || !navigator.onLine) return;
    active?.abort();
    const controller = new AbortController();
    active = controller;
    response = null;
    onAdvice(null);
    render();
    try {
      const result = await fetch('/forecast', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
        cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
      });
      const reply = await result.json() as ForecastResponse;
      if (active !== controller) return;
      response = reply;
      if (reply.status === 'complete') {
        fetchedAt = Date.now();
        const { weather_evidence: _evidence, ...summary } = reply;
        try { localStorage.setItem(snapshotKey, JSON.stringify({ response: summary, at: fetchedAt })); }
        catch { /* The forecast still displays without a saved summary. */ }
        details.open = false;
        onAdvice({ tonightLimitWh: reply.tonight_limit_wh, lowSunDays: reply.low_sun_days });
      }
    } catch {
      if (active === controller) response = null;
    } finally {
      if (active === controller) {
        active = null;
        render();
      }
    }
  }

  function searchForPlace(): void {
    const place = input.value.trim();
    if (place) void lookup({ place });
  }

  search.addEventListener('click', searchForPlace);
  input.addEventListener('keydown', event => {
    if (event.key !== 'Enter' || event.isComposing) return;
    event.preventDefault();
    searchForPlace();
  });
  input.addEventListener('input', () => {
    if (!active && !response) return;
    active?.abort();
    active = null;
    response = null;
    onAdvice(null);
    render();
  });

  function fromVillage(village: string): Promise<void> | undefined {
    const place = village.trim();
    if (checkedVillage === place) return villagePending;
    if (!enabled || suppressed || !place || active || response) return;
    checkedVillage = place;
    const version = ++villageVersion;
    districtNames ??= loadDistrictNames().catch(() => ({}));
    villagePending = districtNames.then(async names => {
      if (version !== villageVersion || active || response) return;
      const district = matchForecastDistrict(place, names);
      if (district) await lookup({ district_id: district });
      else details.open = true;
    });
    return villagePending;
  }

  return {
    render,
    evidence(): string | undefined {
      return response?.status === 'complete' ? response.weather_evidence : undefined;
    },
    fromVillage,
    async evidenceFor(village: string): Promise<string | undefined> {
      if (response?.status === 'complete') return response.weather_evidence;
      const pending = fromVillage(village);
      if (!pending) return undefined;
      const version = villageVersion;
      let timer: ReturnType<typeof setTimeout> | undefined;
      try {
        await Promise.race([pending, new Promise<void>(resolve => { timer = setTimeout(resolve, 3000); })]);
      } finally { clearTimeout(timer); }
      const current = response as ForecastResponse | null;
      return version === villageVersion && checkedVillage === village.trim() && current?.status === 'complete'
        ? current.weather_evidence : undefined;
    },
    setReportedWeather(wet: boolean): void {
      if (wet === reportedWet) return;
      reportedWet = wet;
      render();
    },
    clearVillage(): void {
      villageVersion++;
      checkedVillage = '';
      villagePending = undefined;
      if (!active && !response && !input.value && !details.open) return;
      active?.abort();
      active = null;
      response = null;
      details.open = false;
      input.value = '';
      onAdvice(null);
      render();
    },
    setSuppressed(hidden: boolean): void {
      if (suppressed === hidden) return;
      suppressed = hidden;
      if (hidden) {
        villageVersion++;
        checkedVillage = '';
        active?.abort();
        active = null;
      }
      render();
    },
  };
}
