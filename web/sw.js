const cacheName = 'solarfix-shell-{{version}}';
const scope = self.registration.scope;
const shell = {{shell}}.map(file => new URL(file, scope).href);
const entry = new URL('index.html', scope).href;

self.addEventListener('install', event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll(shell)));
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(name => name.startsWith('solarfix-shell-') && name !== cacheName)
      .map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});

self.addEventListener('message', event => {
  if (event.data === 'activate-solarfix-update') event.waitUntil(self.skipWaiting());
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  const key = url.href === scope ? entry : url.href;
  if (!shell.includes(key)) return;
  event.respondWith(caches.open(cacheName).then(async cache => (await cache.match(key)) ?? fetch(event.request)));
});
