import { cp, copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';

await mkdir(new URL('./dist/', import.meta.url), { recursive: true });
for (const file of ['index.html', 'styles.css']) {
  await copyFile(new URL(`./${file}`, import.meta.url), new URL(`./dist/${file}`, import.meta.url));
}
await cp(new URL('./content/', import.meta.url), new URL('./dist/content/', import.meta.url), { recursive: true });
const districts = JSON.parse(await readFile(new URL('../config/districts.json', import.meta.url), 'utf8'));
const districtNames = Object.fromEntries(
  Object.entries(districts).map(([id, { name, aliases = [] }]) => [id, [name, ...aliases]]),
);
await writeFile(new URL('./dist/content/district-names.json', import.meta.url), JSON.stringify(districtNames));
await cp(new URL('./public/', import.meta.url), new URL('./dist/', import.meta.url), { recursive: true });
