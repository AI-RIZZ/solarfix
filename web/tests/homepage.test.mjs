import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
const read = p => readFileSync(new URL(p, import.meta.url), 'utf8');
const page = read('../dist/index.html');
const cover = read('../cover.html');
const header = read('../index.html');
test('homepage sections follow narrative order, with one hero CTA and one tools list', () => {
  assert.deepEqual([...cover.matchAll(/<section[^>]*\bid="([^"]+)"/g)].map(m=>m[1]), ['home','about','tools','tutorial','faq']);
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
  assert.equal([...cover.matchAll(/<details>/g)].length,8);
});
test('new homepage copy is available in English and Malay for existing Iban fallback', () => {
  for (const lang of ['en','ms']) {
    const dict = JSON.parse(read(`../content/i18n/${lang}.json`));
    for (const key of ['cover_scroll','nav_why','nav_faq','nav_start','about_challenge','faq_kicker','faq_title']) assert.ok(dict[key], `${lang}: ${key}`);
  }
});

test('the FAQ answers privacy and AI questions, with the AI notice first', () => {
  const cover = read('../cover.html');
  const keys = [...cover.matchAll(/<summary data-text="([a-z_]+)"/g)].map(m => m[1]);
  assert.equal(keys[0], 'faq_ai_q');
  for (const topic of ['ai', 'collect', 'data', 'photos', 'area', 'phone']) {
    assert.ok(keys.includes(`faq_${topic}_q`), topic);
    for (const lang of ['en', 'ms']) {
      const dict = JSON.parse(read(`../content/i18n/${lang}.json`));
      assert.ok(dict[`faq_${topic}_q`] && dict[`faq_${topic}_a`], `${lang}: ${topic}`);
    }
  }
});
test('footer links to the privacy policy, disclaimer and licence, and the storage notice links to the policy', () => {
  for (const part of ['privacy', 'disclaimer', 'licence']) {
    assert.match(header, new RegExp(`href="#legal\\?${part}"`));
    assert.equal([...page.matchAll(new RegExp(`\\bid="legal-${part}"`, 'g'))].length, 1, part);
  }
  assert.match(page, /id="storage-notice"[\s\S]*?href="#legal\?privacy"[\s\S]*?id="storage-ok"/);
  assert.match(page, /mailto:solarfix\.aws@gmail\.com/);
  for (const file of ['solarfix-license.txt', 'leaflet-license.txt', 'area-qr-license.txt', 'lucide-license.txt', 'dm-license.txt', 'instrument-license.txt']) {
    assert.match(page, new RegExp(`href="${file.replace('.', '\\.')}"`), file);
  }
  assert.match(read('../../LICENSE'), /^MIT License\n\nCopyright \(c\) 2026 Team AI-RIZZ/);
});
