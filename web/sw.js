const CACHE_NAME = "miavenice-pwa-v10";
const TILE_CACHE_NAME = "miavenice-tiles-v1";
const MAX_TILE_ENTRIES = 220;

const PRECACHE_URLS = [
  "./index.html",
  "./mapa.html",
  "./mareas.html",
  "./vaporetto.html",
  "./servicios.html",
  "./alojamientos.html",
  "./guias.html",
  "./manifest.json",
  "./css/styles.css",
  "./css/mobile.css",
  "./js/config.js",
  "./js/i18n.js",
  "./js/helpModal.js",
  "./js/supabase.js",
  "./js/map.js",
  "./js/radar.js",
  "./js/mareas.js",
  "./js/vaporetto.js",
  "./js/vaporettoHorarios.js",
  "./js/servicios.js",
  "./js/alojamientos.js",
  "./js/guias.js",
  "./assets/favicon.svg",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./data/servicios_venecia.json",
  "./data/cotas_venecia.json",
  "./data/vaporetto_horarios.json",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.map((key) => {
            if (key !== CACHE_NAME && key !== TILE_CACHE_NAME) {
              return caches.delete(key);
            }
            return Promise.resolve();
          })
        )
      )
      .then(() => self.clients.claim())
  );
});

function isMapTileRequest(url) {
  return (
    url.hostname.includes("arcgisonline.com") ||
    url.pathname.includes("/tile/")
  );
}

async function trimTileCache(cache) {
  const keys = await cache.keys();
  if (keys.length > MAX_TILE_ENTRIES) {
    const excess = keys.length - MAX_TILE_ENTRIES;
    await Promise.all(keys.slice(0, excess).map((k) => cache.delete(k)));
  }
}

async function handleTileRequest(request) {
  const cache = await caches.open(TILE_CACHE_NAME);
  const cached = await cache.match(request);
  if (cached) {
    return cached;
  }
  try {
    const networkResp = await fetch(request);
    if (networkResp && (networkResp.ok || networkResp.type === "opaque")) {
      await cache.put(request, networkResp.clone());
      trimTileCache(cache).catch(() => {});
    }
    return networkResp;
  } catch {
    return Response.error();
  }
}

async function handleStaleWhileRevalidate(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  const networkPromise = fetch(request)
    .then((resp) => {
      if (resp && resp.ok) {
        cache.put(request, resp.clone()).catch(() => {});
      }
      return resp;
    })
    .catch(() => null);

  if (cached) {
    return cached;
  }
  const networkResp = await networkPromise;
  return networkResp || Response.error();
}

async function handleNetworkFirst(request) {
  const cache = await caches.open(CACHE_NAME);
  try {
    const networkResp = await fetch(request);
    if (networkResp && networkResp.ok) {
      await cache.put(request, networkResp.clone());
    }
    return networkResp;
  } catch {
    const cached = await cache.match(request);
    return cached || Response.error();
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);

  if (url.origin === self.location.origin) {
    if (
      url.pathname.includes("/data/") &&
      (url.pathname.endsWith(".json") || url.pathname.endsWith(".geojson"))
    ) {
      event.respondWith(handleStaleWhileRevalidate(request));
      return;
    }
    event.respondWith(handleNetworkFirst(request));
    return;
  }

  if (isMapTileRequest(url)) {
    event.respondWith(handleTileRequest(request));
  }
});
