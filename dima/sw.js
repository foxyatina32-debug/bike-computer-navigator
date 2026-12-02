// Velokomp service worker: keeps the app shell and libraries available offline.
// Map tiles are cached by the page itself (Cache Storage "velo-tiles-v1").
const SHELL = 'velo-me-shell-v3';   // v174   // v167: + the splash pictures   // v129: pages never wait for a slow network more than 4 s
// v182: the page now checks the map libraries' integrity (SRI) — an old opaque copy would fail that check, so a fresh cache
const LIBS = 'velo-libs-v2';
const SHELL_FILES = ['./', './index.html', './manifest.webmanifest', './icon-180.png', './icon-192.png', './icon-512.png', './off.html', './splash-end.jpg', './russo-cyr.woff2', './russo-lat.woff2', './unbounded-cyr.woff2', './unbounded-lat.woff2'];
const LIB_HOSTS = ['cdn.jsdelivr.net'];
// Libraries are cached at install, so the app opens with no network even on the second ever launch.
const LIB_URLS = [
  'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js',
  'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css',
  'https://cdn.jsdelivr.net/npm/leaflet-rotate@0.2.8/dist/leaflet-rotate.js',
  'https://cdn.jsdelivr.net/npm/sql.js@1.8.0/dist/sql-wasm.js',
  'https://cdn.jsdelivr.net/npm/sql.js@1.8.0/dist/sql-wasm.wasm',
  // v161: 3D navigation works without the internet from the first time (on the offline maps)
  'https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.0/dist/maplibre-gl.js',
  'https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.0/dist/maplibre-gl.css'
];

self.addEventListener('install', e => {
  e.waitUntil(Promise.all([
    caches.open(SHELL).then(c => c.addAll(SHELL_FILES)),
    // v182: a readable copy from the previous libraries cache is moved over (offline starts keep working after the update)
    caches.open(LIBS).then(c => Promise.all(LIB_URLS.map(u => c.match(u).then(async hit => {
      if (hit) return;
      const old = await caches.open('velo-libs-v1').then(o => o.match(u)).catch(() => null);
      if (old && old.type !== 'opaque' && old.ok) return c.put(u, old);
      const r = await fetch(u, { mode: 'cors' }); if (r.ok) return c.put(u, r);
    }).catch(() => {}))))
  ]).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => (k.startsWith('velo-me-shell') && k !== SHELL) || (k.startsWith('velo-libs') && k !== LIBS)).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (LIB_HOSTS.includes(url.hostname)) {
    e.respondWith(caches.open(LIBS).then(async c => {
      // an opaque copy cannot answer a request that checks integrity (crossorigin) — the browser would refuse it: ask the network
      const hit = await c.match(req.url); if (hit && !(hit.type === 'opaque' && req.mode === 'cors')) return hit;
      const res = await fetch(req); if (res.ok || res.type === 'opaque') c.put(req.url, res.clone()); return res;
    }));
    return;
  }
  if (url.pathname.endsWith('/version.json')) return; // update check: always the network, never cached
  // v167: the splash video — Safari asks for it in pieces (Range); the browser's own cache handles that, not this one
  if (req.headers.has('range') || url.pathname.endsWith('.mp4')) return;
  if (url.origin === self.location.origin) {
    // The app itself is checked with the server (no stale copy from the browser's HTTP cache) — but a page never waits for
    // a weak connection more than 4 s: then the copy on the phone opens at once and the fresh one is saved for next time.
    // (Network-first without a time limit gave a white screen for as long as a bad connection hung.)
    const doc = req.mode === 'navigate' || /\/(index\.html|sw\.js|manifest\.webmanifest|off\.html)?$/.test(url.pathname);
    const fresh = doc ? new Request(req.url, { cache: 'no-cache', credentials: 'same-origin' }) : req;
    const net = fetch(fresh).then(res => {
      // v174 (audit 4): the app's page answered with a server error (503 / 504…) → like no network: the copy on the phone opens
      if (doc && res.status >= 500) throw new Error('server ' + res.status);
      if (res.ok) { const copy = res.clone(); caches.open(SHELL).then(c => c.put(req, copy)); }
      return res;
    });
    net.catch(() => {});
    const cached = () => caches.match(req, { ignoreSearch: true }).then(r => r || (doc ? caches.match('./index.html').then(x => x || caches.match('./')) : null));
    // Safari refuses a page answered with a redirected response (blank page): hand over a clean copy of it.
    const clean = res => res && res.redirected ? res.blob().then(b => new Response(b, { status: res.status, statusText: res.statusText, headers: res.headers })) : res;
    if (doc) {
      const late = new Promise((_, no) => setTimeout(() => no(new Error('slow')), 4000));
      e.respondWith(Promise.race([net, late]).catch(() => cached().then(r => r || net)).then(clean));
    } else {
      e.respondWith(net.catch(() => cached().then(r => r || Response.error())));
    }
  }
});
