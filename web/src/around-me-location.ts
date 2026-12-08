export const GPS_OPTIONS = { timeout: 20000, enableHighAccuracy: false, maximumAge: 30 * 86400000 };

export type AreaSelectors = { lh?: string; cell?: string; district?: string };

export function districtCode(value: string): string | undefined {
  const match = /^DS-?(\d{3})$/i.exec(value.replace(/\s/g, ''));
  return match ? `Ds${match[1]}` : undefined;
}

export function normalizeHouseCode(value: string): string | undefined {
  if (districtCode(value)) return undefined;
  const normalized = value.trim().replace(/ +/g, '-');
  if (/^[0-9-]+$/.test(normalized) && normalized.replace(/-/g, '').length >= 8) return undefined;
  return /^[A-Za-z0-9-]{3,16}$/.test(normalized) ? normalized.toUpperCase() : undefined;
}

export function coarseCell(latitude: number, longitude: number): string {
  const fixed = (value: number) => value.toFixed(2).replace(/^-0\.00$/, '0.00');
  return `${fixed(latitude)}_${fixed(longitude)}`;
}

export function areaQuery(selectors: AreaSelectors): string {
  const query = new URLSearchParams();
  if (selectors.lh) query.append('lh', selectors.lh);
  else if (selectors.cell) query.append('cell', selectors.cell);
  if (selectors.district) query.append('district', selectors.district);
  return query.toString();
}
