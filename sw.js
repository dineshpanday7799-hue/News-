const CACHE = "loksewa-news-shell-v4";
const BASE = "/News-/";
const SHELL = [BASE, BASE + "index.html", BASE + "manifest.webmanifest", BASE + "icons/loksewa-icon.svg"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(new Request(request, {cache: "no-store"})).then(response => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then(cache => cache.put(request, copy));
        }
        return response;
      }).catch(async () => {
        const cachedPage = await caches.match(request);
        if (cachedPage) return cachedPage;
        if (new URL(request.url).pathname === BASE || new URL(request.url).pathname === BASE + "index.html") return caches.match(BASE);
        return new Response("This page has not been saved for offline reading yet. Connect to the internet and open it once.", {
          status: 503, headers: {"Content-Type": "text/plain; charset=utf-8"}
        });
      })
    );
  }
});
