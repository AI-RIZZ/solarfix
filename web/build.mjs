import { cp, copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';

await mkdir(new URL('./dist/', import.meta.url), { recursive: true });
const catalog = JSON.parse(await readFile(new URL('./content/i18n/en.json', import.meta.url), 'utf8'));
const pageCopy = { ...catalog, og_image: 'https://d2goi3b8ejbbxq.cloudfront.net/og-image.jpg' };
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
