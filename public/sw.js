/* Makes DFMS installable and lets it open without internet.
   Main admin app: data always comes live from the server. Collector app: works fully offline. */
const CACHE = "dfms-v17";
const SHARED = "dfms-shared";
const SHELL = ["/", "/static/style.css?v=17", "/static/app.js?v=17", "/static/collector.js?v=17",
               "/collector/", "/collector/manifest.webmanifest", "/static/icons/icon-192.png", "/manifest.webmanifest"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE && k !== SHARED).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (url.origin !== location.origin) return;
  // A sheet shared to the Collector app from WhatsApp ("Share → Collector").
  if (e.request.method === "POST" && url.pathname === "/collector/receive") {
    e.respondWith((async () => {
      try {
        const form = await e.request.formData();
        const file = form.get("sheet");
        if (file && file.text) {
          const box = await caches.open(SHARED);
          await box.put("/collector/shared-sheet", new Response(await file.text()));
        }
      } catch { /* the page says nothing came through */ }
      return Response.redirect("/collector/?shared=1", 303);
    })());
    return;
  }
  if (e.request.method !== "GET") return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/export/")) return; // always live
  // Try the network first (so updates show), fall back to the saved copy when offline.
  e.respondWith(fetch(e.request).then(resp => {
    if (resp.ok) { const copy = resp.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return resp;
  }).catch(() => caches.match(e.request)
    .then(r => r || caches.match(e.request, { ignoreSearch: true }))
    .then(r => r || caches.match(url.pathname.startsWith("/collector") ? "/collector/" : "/"))));
});
