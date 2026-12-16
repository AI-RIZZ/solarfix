import { createHash } from 'node:crypto';
import { cp, copyFile, mkdir, readFile, readdir, writeFile } from 'node:fs/promises';

await mkdir(new URL('./dist/', import.meta.url), { recursive: true });
const catalog = JSON.parse(await readFile(new URL('./content/i18n/en.json', import.meta.url), 'utf8'));
const photoAnalysisEnabled = process.env.SOLARFIX_PHOTO_ANALYSIS === 'true';
const pageCopy = { ...catalog, og_image: `${process.env.SOLARFIX_SITE_URL || 'https://d2goi3b8ejbbxq.cloudfront.net'}/og-image.jpg`,
  photo_analysis_enabled: String(photoAnalysisEnabled),
  // Match the team deployment by default; retain an explicit opt-out for builds.
  around_me_enabled: String((process.env.SOLARFIX_AROUND_ME ?? 'true') === 'true'),
  footer_photo_privacy: photoAnalysisEnabled ? catalog.footer_photo_privacy_enabled : catalog.footer_photo_privacy };
const read = file => readFile(new URL(file, import.meta.url), 'utf8');
let html = await read('./index.html');
for (const part of ['cover', 'system', 'planner']) {
  html = html.replace(`<!-- include:${part} -->`, await read(`./${part}.html`));
}
const htmlEscape = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };
const page = html.replace(/\{\{(\w+)\}\}/g, (_, key) => {
  if (key === 'build') return '{{build}}';
  if (typeof pageCopy[key] !== 'string') throw new Error(`Missing page text: ${key}`);
  return pageCopy[key].replace(/[&<>"]/g, char => htmlEscape[char]);
});
const styles = await Promise.all(['styles', 'cover', 'system', 'planner', 'workspace'].map(name => read(`./${name}.css`)));
// Leaflet's own styles go first so the Around me map styles in workspace.css can adjust them.
const leafletStyles = await read('./node_modules/leaflet/dist/leaflet.css');
await writeFile(new URL('./dist/styles.css', import.meta.url), [leafletStyles, ...styles].join('\n'));
await cp(new URL('./content/', import.meta.url), new URL('./dist/content/', import.meta.url), { recursive: true });
const districts = JSON.parse(await readFile(new URL('../config/districts.json', import.meta.url), 'utf8'));
const districtNames = Object.fromEntries(
  Object.entries(districts).map(([id, { name, aliases = [] }]) => [id, [name, ...aliases]]),
);
await writeFile(new URL('./dist/content/district-names.json', import.meta.url), JSON.stringify(districtNames));
await cp(new URL('./public/', import.meta.url), new URL('./dist/', import.meta.url), { recursive: true });
await copyFile(new URL('./node_modules/uqr/dist/index.mjs', import.meta.url), new URL('./dist/area-qr.js', import.meta.url));
await copyFile(new URL('./node_modules/uqr/LICENSE', import.meta.url), new URL('./dist/area-qr-license.txt', import.meta.url));
// Leaflet draws the Around me map. It loads only when that tab opens.
await writeFile(new URL('./dist/leaflet.js', import.meta.url),
  (await read('./node_modules/leaflet/dist/leaflet-src.esm.js')).replace(/\n\/\/# sourceMappingURL=.*\s*$/, '\n'));
await copyFile(new URL('./node_modules/leaflet/LICENSE', import.meta.url), new URL('./dist/leaflet-license.txt', import.meta.url));
for (const file of ['appliance_defaults.json', 'appliance_aliases.json', 'place_names.json', 'system_defaults.json', 'contacts.json']) {
  await copyFile(new URL(`../config/${file}`, import.meta.url), new URL(`./dist/content/${file}`, import.meta.url));
}
const scripts = (await readdir(new URL('./dist/', import.meta.url)))
  .filter(file => file.endsWith('.js') && file !== 'sw.js').sort();
const shell = ['styles.css', 'manifest.webmanifest', ...scripts,
  'dm.woff2', 'instrument-serif-latin-400-normal.woff2', 'instrument-serif-latin-400-italic.woff2',
  'longhouse.webp', 'favicon.ico', 'favicon.svg', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png',
  'content/demos.json', 'content/safety.json', 'content/district-names.json', 'content/appliance_defaults.json',
  'content/appliance_aliases.json', 'content/place_names.json', 'content/area-places.json', 'content/system_defaults.json', 'content/contacts.json',
  ...['en', 'ms', 'iba'].map(lang => `content/i18n/${lang}.json`)];
const worker = await readFile(new URL('./sw.js', import.meta.url), 'utf8');
const version = createHash('sha256').update(worker).update(page)
  .update(`${process.env.GITHUB_RUN_ID ?? ''}:${process.env.GITHUB_RUN_ATTEMPT ?? ''}`);
for (const file of shell) version.update(await readFile(new URL(`./dist/${file}`, import.meta.url)));
const build = version.digest('hex').slice(0, 16);
const assetPath = `assets/${build}/`;
const versioned = shell.filter(file => /\.(js|css|woff2)$/.test(file) || file.startsWith('content/'));
await mkdir(new URL(`./dist/${assetPath}`, import.meta.url), { recursive: true });
await Promise.all([
  ...versioned.filter(file => !file.startsWith('content/')).map(file =>
    copyFile(new URL(`./dist/${file}`, import.meta.url), new URL(`./dist/${assetPath}${file}`, import.meta.url))),
  cp(new URL('./dist/content/', import.meta.url), new URL(`./dist/${assetPath}content/`, import.meta.url), { recursive: true }),
]);
const entry = page.replaceAll('{{build}}', build);
await Promise.all([
  writeFile(new URL('./dist/index.html', import.meta.url), entry),
  writeFile(new URL(`./dist/${assetPath}index.html`, import.meta.url), entry),
  writeFile(new URL('./dist/sw.js', import.meta.url), worker.replace('{{version}}', build)
    .replace('{{shell}}', JSON.stringify([`${assetPath}index.html`,
      ...shell.map(file => versioned.includes(file) ? assetPath + file : file)]))),
]);
