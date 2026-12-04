// Keeps the app opening instantly and readable offline.
const CACHE = "bayan-v1";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icons/icon-192.png", "icons/apple-touch-icon.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  // Network first (fresh news), fall back to the last copy when offline.
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone();
    if (r.ok) caches.open(CACHE).then(c => c.put(url.pathname.endsWith("news.json") ? "data/news.json" : e.request, copy));
    return r;
  }).catch(() => caches.match(url.pathname.endsWith("news.json") ? "data/news.json" : e.request).then(r => r || caches.match("index.html"))));
});
