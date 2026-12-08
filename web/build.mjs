import { createHash } from 'node:crypto';
import { cp, copyFile, mkdir, readFile, readdir, writeFile } from 'node:fs/promises';

await mkdir(new URL('./dist/', import.meta.url), { recursive: true });
const catalog = JSON.parse(await readFile(new URL('./content/i18n/en.json', import.meta.url), 'utf8'));
const photoAnalysisEnabled = process.env.SOLARFIX_PHOTO_ANALYSIS === 'true';
const pageCopy = { ...catalog, og_image: 'https://d2goi3b8ejbbxq.cloudfront.net/og-image.jpg',
  photo_analysis_enabled: String(photoAnalysisEnabled),
  around_me_enabled: String(process.env.SOLARFIX_AROUND_ME === 'true'),
  footer_photo_privacy: photoAnalysisEnabled ? catalog.footer_photo_privacy_enabled : catalog.footer_photo_privacy };
const html = await readFile(new URL('./index.html', import.meta.url), 'utf8');
const htmlEscape = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };
const page = html.replace(/\{\{(\w+)\}\}/g, (_, key) => {
  if (typeof pageCopy[key] !== 'string') throw new Error(`Missing page text: ${key}`);
  return pageCopy[key].replace(/[&<>"]/g, char => htmlEscape[char]);
});
await writeFile(new URL('./dist/index.html', import.meta.url), page);
await copyFile(new URL('./styles.css', import.meta.url), new URL('./dist/styles.css', import.meta.url));
await cp(new URL('./content/', import.meta.url), new URL('./dist/content/', import.meta.url), { recursive: true });
const districts = JSON.parse(await readFile(new URL('../config/districts.json', import.meta.url), 'utf8'));
const districtNames = Object.fromEntries(
  Object.entries(districts).map(([id, { name, aliases = [] }]) => [id, [name, ...aliases]]),
);
await writeFile(new URL('./dist/content/district-names.json', import.meta.url), JSON.stringify(districtNames));
await cp(new URL('./public/', import.meta.url), new URL('./dist/', import.meta.url), { recursive: true });
await copyFile(new URL('./node_modules/uqr/dist/index.mjs', import.meta.url), new URL('./dist/area-qr.js', import.meta.url));
await copyFile(new URL('./node_modules/uqr/LICENSE', import.meta.url), new URL('./dist/area-qr-license.txt', import.meta.url));
for (const file of ['appliance_defaults.json', 'appliance_aliases.json', 'place_names.json', 'system_defaults.json', 'contacts.json']) {
  await copyFile(new URL(`../config/${file}`, import.meta.url), new URL(`./dist/content/${file}`, import.meta.url));
}
const scripts = (await readdir(new URL('./dist/', import.meta.url)))
  .filter(file => file.endsWith('.js') && !['sw.js', 'area-qr.js'].includes(file)).sort();
const shell = ['index.html', 'styles.css', 'manifest.webmanifest', ...scripts,
  'longhouse.webp', 'favicon.ico', 'favicon.svg', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png',
  'content/demos.json', 'content/safety.json', 'content/district-names.json', 'content/appliance_defaults.json',
  'content/appliance_aliases.json', 'content/place_names.json', 'content/system_defaults.json', 'content/contacts.json',
  ...['en', 'ms', 'iba'].map(lang => `content/i18n/${lang}.json`)];
const worker = await readFile(new URL('./sw.js', import.meta.url), 'utf8');
const version = createHash('sha256').update(worker).update(`${process.env.GITHUB_RUN_ID ?? ''}:${process.env.GITHUB_RUN_ATTEMPT ?? ''}`);
for (const file of shell) version.update(await readFile(new URL(`./dist/${file}`, import.meta.url)));
await writeFile(new URL('./dist/sw.js', import.meta.url), worker.replace('{{version}}', version.digest('hex').slice(0, 16))
  .replace('{{shell}}', JSON.stringify(shell)));
