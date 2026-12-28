// Keeps the whole app in the browser, so it opens without a connection. add_offline.py fills in FILES and VERSION.
// NSH 0.11.1 doesn't make one of these.
const VERSION = "__VERSION__";
const FILES = __FILES__;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(FILES)));
});
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(names.filter((name) => name !== VERSION).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin) return;
  // Django's answers are never served from here. The store on the page knows how old its copy is.
  if (url.pathname.startsWith("/fieldroom/")) return;
  event.respondWith(
    caches.open(VERSION).then(async (cache) => {
      const page = event.request.mode === "navigate" && !url.pathname.endsWith(".html");
      return (await cache.match(page ? "./" : event.request)) ?? fetch(event.request);
    }),
  );
});
