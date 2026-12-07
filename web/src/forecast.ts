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

  function render(): void {
    panel.hidden = !enabled || suppressed;
    search.disabled = active !== null;
    search.textContent = text(active ? 'forecast_searching' : 'forecast_search');
    results.replaceChildren();
    if (panel.hidden) return;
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
        const limit = response.tonight_limit_wh;
        const message = text(limit === null ? 'forecast_low_sun_warning' : 'forecast_low_sun_limit')
          .replace('{days}', String(response.low_sun_days))
          .replace('{wh}', new Intl.NumberFormat('en-MY').format(limit ?? 0));
        region.append(element('p', 'status-message', message));
      }
      region.append(element('p', 'status-message', text(response.low_sun_days ? 'forecast_use_evening' : 'forecast_use_midday')),
        element('p', 'table-caption', text('forecast_guide')));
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
    if (!enabled || suppressed) return;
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

  return {
    render,
    async fromVillage(village: string): Promise<void> {
      const place = village.trim();
      if (!enabled || suppressed || !place || active || response || checkedVillage === place) return;
      checkedVillage = place;
      const version = ++villageVersion;
      districtNames ??= loadDistrictNames().catch(() => ({}));
      const names = await districtNames;
      if (version !== villageVersion || active || response) return;
      const district = matchForecastDistrict(place, names);
      if (district) {
        await lookup({ district_id: district });
      } else {
        details.open = true;
      }
    },
    clearVillage(): void {
      villageVersion++;
      checkedVillage = '';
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
