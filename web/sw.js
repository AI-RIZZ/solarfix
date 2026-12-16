const build = '{{version}}';
const cacheName = `solarfix-shell-${build}`;
const scope = self.registration.scope;
const shell = {{shell}}.map(file => new URL(file, scope).href);
const entry = new URL(`assets/${build}/index.html`, scope).href;
const apiPaths = ['area', 'diagnose', 'chat', 'forecast', 'photo-check', 'energy-plan', 'longhouse-code'];

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    await cache.addAll(shell);
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(name => name.startsWith('solarfix-shell-') && name !== cacheName)
      .map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  // Never cache a live/fixture flag. An offline launch still has the full manual planner.
  if (url.href === new URL('planner-mode', scope).href) {
    event.respondWith(fetch(event.request).catch(() => Response.json({mode:'offline'})));
    return;
  }
  if (!url.href.startsWith(scope) || apiPaths.some(api => {
    const path = new URL(api, scope).pathname;
    return url.pathname === path || url.pathname.startsWith(path + '/');
  })) return;
  const navigation = event.request.mode === 'navigate' && [new URL(scope).pathname, new URL('index.html', scope).pathname].includes(url.pathname);
  const scriptOrStyle = /\.(js|css)$/.test(url.pathname);
  const knownAsset = shell.includes(url.href);
  if (!navigation && !scriptOrStyle && !knownAsset) return;
  event.respondWith(caches.open(cacheName).then(async cache => {
    if (!navigation && !scriptOrStyle) return (await cache.match(url.href)) ?? fetch(event.request);
    const key = navigation ? entry : url.href;
    try {
      const response = await fetch(event.request);
      if (response.ok && (knownAsset || (navigation && (await response.clone().text()).includes(`src="assets/${build}/app.js"`)))) {
        await cache.put(key, response.clone()).catch(() => {});
      }
      return response;
    } catch (error) {
      const cached = await cache.match(key);
      if (cached) return cached;
      throw error;
    }
  }));
});
