import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
const read = p => readFileSync(new URL(p, import.meta.url), 'utf8');
const page = read('../dist/index.html');
const cover = read('../cover.html');
const header = read('../index.html');
test('homepage sections follow narrative order, with one hero CTA and one tools list', () => {
  assert.deepEqual([...cover.matchAll(/<section[^>]*\bid="([^"]+)"/g)].map(m=>m[1]), ['home','about','tools','faq']);
  const hero = cover.split('</section>')[0];
  assert.deepEqual([...hero.matchAll(/<a\b[^>]*href="([^"]+)"/g)].map(m=>m[1]), ['#about']);
  const tools = cover.match(/<section[^>]+id="tools"[\s\S]*?<\/section>/)[0];
  assert.deepEqual([...tools.matchAll(/<a\b[^>]*href="([^"]+)"/g)].map(m=>m[1]), ['#report','#energy','#around-me','#safety']);
  assert.doesNotMatch(cover, /class="closing"|include:system/);
});
test('header entry and FAQ anchor refer to existing sections, without obsolete app CTA', () => {
  assert.match(header, /href="#tools" class="pill mast-open"/);
  assert.doesNotMatch(header, /href="#system"|data-text="nav_open"/);
  for (const id of ['home','about','tools','faq','report-panel','planner-view','around-panel','safety']) {
    assert.equal([...page.matchAll(new RegExp(`\\bid="${id}"`, 'g'))].length,1,id);
  }
  assert.equal([...cover.matchAll(/<details>/g)].length,2);
});
test('new homepage copy is available in English and Malay for existing Iban fallback', () => {
  for (const lang of ['en','ms']) {
    const dict = JSON.parse(read(`../content/i18n/${lang}.json`));
    for (const key of ['cover_scroll','nav_why','nav_faq','nav_start','about_challenge','faq_kicker','faq_title']) assert.ok(dict[key], `${lang}: ${key}`);
  }
});
