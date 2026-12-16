import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { runInNewContext } from 'node:vm';

test('the worker skips API requests and serves navigations network-first with a matching offline shell', async () => {
  const source = await readFile(new URL('../sw.js', import.meta.url), 'utf8');
  const root = 'https://solarfix.test/';
  const entry = root + 'assets/current/index.html';
  const page = build => new Response(`<script src="assets/${build}/app.js"></script>`);
  const cache = new Map([[entry, page('current')]]);
  const handlers = new Map();
  let network = page('next');
  const calls = [];
  runInNewContext(source.replace('{{version}}', 'current').replace('{{shell}}', '["assets/current/index.html"]'), {
    URL,
    self: { registration: { scope: root }, addEventListener: (kind, callback) => handlers.set(kind, callback) },
    caches: { open: async () => ({ match: async key => cache.get(key)?.clone(), put: async (key, value) => cache.set(key, value) }) },
    fetch: async request => {
      calls.push(request.url);
      if (!network) throw new Error('offline');
      return network.clone();
    },
  });
  function request(path, mode = 'navigate') {
    let response;
    handlers.get('fetch')({
      request: { method: 'GET', url: root + path, mode },
      respondWith: value => { response = value; },
    });
    return response;
  }
  for (const path of ['area?lh=BUJANG', 'area/report', 'diagnose', 'chat', 'forecast', 'photo-check', 'energy-plan', 'longhouse-code']) {
    assert.equal(request(path), undefined);
  }
  assert.deepEqual(calls, []);
  assert.match(await (await request('')).text(), /assets\/next\//);
  network = null;
  assert.match(await (await request('')).text(), /assets\/current\//);
  assert.deepEqual(calls, [root, root]);
});
