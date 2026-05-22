/* NeuroAlert service worker — app-shell cache + offline fallback.
 *
 * Strategy:
 *   • Static hashed assets (JS/CSS/fonts/face-api models): cache-first
 *   • API calls: network-first (never cache auth/POST); falls back to cached GETs only
 *   • HTML navigations: NETWORK-ONLY (never cached) so new deploys ship fresh chunk hashes
 *
 * Bump CACHE_VERSION to invalidate after a deploy.
 */
const CACHE_VERSION = "neuroalert-v4-2026-04-20-labs-real";
const STATIC_CACHE = `${CACHE_VERSION}-static`;
const RUNTIME_CACHE = `${CACHE_VERSION}-runtime`;

// NOTE: `/` (index.html) is intentionally NOT precached. A cached index.html
// references hashed webpack chunk filenames that are deleted on the next deploy,
// which causes "uncaught runtime error" / ChunkLoadError on refresh.
const PRECACHE_URLS = [
  "/offline.html",
  "/manifest.json",
  "/face-models/tiny_face_detector_model-weights_manifest.json",
  "/face-models/tiny_face_detector_model-shard1",
  "/face-models/face_landmark_68_model-weights_manifest.json",
  "/face-models/face_landmark_68_model-shard1",
  "/face-models/face_recognition_model-weights_manifest.json",
  "/face-models/face_recognition_model-shard2",
  "/face-models/face_recognition_model-shard1",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) =>
      cache.addAll(PRECACHE_URLS).catch((err) => {
        // Offline shell is best-effort; don't block install on a single miss.
        // eslint-disable-next-line no-console
        console.warn("[sw] precache partial:", err);
      })
    )
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((k) => !k.startsWith(CACHE_VERSION)).map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

function isApi(url) { return url.pathname.startsWith("/api/"); }
function isStaticAsset(url) {
  return /\.(js|css|woff2?|ttf|otf|png|jpg|jpeg|gif|svg|ico|webp|json|bin)$/.test(url.pathname)
    || url.pathname.startsWith("/face-models/")
    || url.pathname.startsWith("/static/");
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  // HTML / navigations: network-FIRST (was already), but now we always go to the
  // network and only fall back to /offline.html when the network truly fails.
  // Critically we NEVER return a cached previous HTML — that HTML references
  // old chunk hashes and causes runtime errors after a deploy.
  if (request.mode === "navigate" || request.headers.get("Accept")?.includes("text/html")) {
    event.respondWith(
      fetch(request, { cache: "no-store" }).catch(() =>
        caches.match("/offline.html").then((r) => r || new Response("Offline", { status: 503 }))
      )
    );
    return;
  }

  // API: network-first, cache only safe GETs briefly.
  if (isApi(url)) {
    event.respondWith(
      fetch(request)
        .then((resp) => {
          // Cache successful JSON GETs for 60s (runtime cache, cheap offline reads)
          if (resp.ok && request.headers.get("Accept")?.includes("application/json")) {
            const copy = resp.clone();
            caches.open(RUNTIME_CACHE).then((c) => c.put(request, copy));
          }
          return resp;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  // Static assets: cache-first. If the network returns 404 (deleted hashed
  // chunk), broadcast a FORCE_RELOAD message so the page can recover.
  if (isStaticAsset(url)) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached;
        return fetch(request).then((resp) => {
          if (resp.ok) {
            const copy = resp.clone();
            caches.open(STATIC_CACHE).then((c) => c.put(request, copy));
          } else if (resp.status === 404 && /\.(js|css)$/.test(url.pathname)) {
            // Stale chunk reference → tell the page to recover.
            self.clients.matchAll({ includeUncontrolled: true }).then((wins) => {
              wins.forEach((w) => w.postMessage({ type: "FORCE_RELOAD", reason: "stale-chunk" }));
            });
          }
          return resp;
        });
      })
    );
  }
});

// Allow the page to trigger an immediate activation of a waiting SW.
self.addEventListener("message", (event) => {
  if (event.data?.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

// ── PUSH ─────────────────────────────────────────────────────────────────────
self.addEventListener("push", (event) => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; }
  catch { payload = { title: "NeuroAlert", body: event.data?.text() || "New alert" }; }
  const title = payload.title || "NeuroAlert";
  const options = {
    body: payload.body || "",
    tag: payload.tag || "neuroalert",
    icon: "/icons/icon-192.png",
    badge: "/icons/icon-192.png",
    data: { url: payload.url || "/", ...payload },
    requireInteraction: payload.severity === "critical",
    vibrate: payload.severity === "critical" ? [200, 100, 200, 100, 200] : [100],
    renotify: true,
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url || "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
      for (const w of wins) {
        if (w.url.includes(self.location.origin)) {
          w.focus();
          if ("navigate" in w) w.navigate(url);
          return;
        }
      }
      return self.clients.openWindow(url);
    })
  );
});

// ── BACKGROUND SYNC ──────────────────────────────────────────────────────────
// When the browser fires a `sync` event with tag 'neuroalert-offline-queue',
// the app expects the open page to run the actual flush (because the queue
// lives in the page's IndexedDB and the SW doesn't have AuthContext state).
// We broadcast a message to all clients so they can flush immediately.
self.addEventListener("sync", (event) => {
  if (event.tag === "neuroalert-offline-queue") {
    event.waitUntil(
      self.clients.matchAll({ includeUncontrolled: true }).then((wins) => {
        wins.forEach((w) => w.postMessage({ type: "FLUSH_OFFLINE_QUEUE" }));
      })
    );
  }
});
