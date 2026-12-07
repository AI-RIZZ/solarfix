export type DistrictNames = Record<string, string[]>;

export function matchForecastDistrict(village: string, names: DistrictNames): string | null {
  const normalize = (value: string) => value.normalize('NFKC').toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const search = new Set([normalize(village), ...village.split(',').map(normalize)]);
  const districts = Object.entries(names).filter(([, aliases]) => aliases.some(alias => search.has(normalize(alias))));
  return districts.length === 1 ? districts[0][0] : null;
}
