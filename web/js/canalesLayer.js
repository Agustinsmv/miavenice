/**
 * Capa visual independiente `canales` para el mapa principal (MapLibre GL JS).
 * Lee exclusivamente de la vista pública `public.canales_publicos` con carga lazy
 * y caché en memoria, sin afectar al radar de `public.lugares`.
 */

import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from "./config.js";
import { centerMapForMobilePopup, createCapaMarkerElement } from "./map.js";

const CANALES_SOURCE_ID = "canales-polygons-source";
const CANALES_FILL_LAYER_ID = "canales-polygons-fill";
const CANALES_LINE_LAYER_ID = "canales-polygons-line";

let cachedCanales = null;
let inflightPromise = null;
let isLayerVisible = false;
let canalesMarkers = [];
let activeCanalesPopup = null;
const boundMaps = new WeakSet();
const canalesByKey = new Map();

function parseGeoJson(raw) {
  let cur = raw;
  for (let depth = 0; depth < 4 && cur != null; depth += 1) {
    if (typeof cur === "string") {
      try {
        cur = JSON.parse(cur);
        continue;
      } catch {
        return null;
      }
    }
    if (typeof cur === "object") {
      if ("type" in cur && "coordinates" in cur) {
        return cur;
      }
      if ("shape" in cur) {
        cur = cur.shape;
        continue;
      }
      if ("geometry" in cur) {
        cur = cur.geometry;
        continue;
      }
      return null;
    }
    return null;
  }
  return null;
}

function normalizePolygonGeometry(raw) {
  const geom = parseGeoJson(raw);
  if (!geom) {
    return null;
  }
  if (
    (geom.type === "Polygon" || geom.type === "MultiPolygon") &&
    Array.isArray(geom.coordinates) &&
    geom.coordinates.length > 0
  ) {
    return geom;
  }
  return null;
}

export async function fetchCanalesPublicos() {
  if (cachedCanales) {
    return cachedCanales;
  }
  if (inflightPromise) {
    return inflightPromise;
  }
  if (!SUPABASE_URL || !SUPABASE_PUBLISHABLE_KEY) {
    return [];
  }

  const select = [
    "id",
    "ck_id",
    "birth_id",
    "nombre",
    "latitud",
    "longitud",
    "geom_geojson",
    "shape_geojson",
    "length_m",
    "area_m2",
    "average_depth_m",
    "intro_it",
  ].join(",");

  const url = `${SUPABASE_URL}/rest/v1/canales_publicos?select=${select}&limit=500`;
  inflightPromise = (async () => {
    try {
      const resp = await fetch(url, {
        headers: {
          apikey: SUPABASE_PUBLISHABLE_KEY,
          Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
          Accept: "application/json",
        },
      });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const rows = await resp.json();
      cachedCanales = Array.isArray(rows) ? rows : [];
      canalesByKey.clear();
      for (const row of cachedCanales) {
        const key = String(row.ck_id || row.birth_id || row.id || "");
        if (key) {
          canalesByKey.set(key, row);
        }
      }
      return cachedCanales;
    } catch (err) {
      console.warn("[canalesLayer] Error cargando canales_publicos:", err);
      return [];
    } finally {
      inflightPromise = null;
    }
  })();

  return inflightPromise;
}

function formatMetric(value, suffix) {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return null;
  }
  return `${Number.isInteger(num) ? num : num.toFixed(1)} ${suffix}`;
}

function buildCanalPopupNode(item) {
  const node = document.createElement("div");
  node.className = "map-popup-content";

  const title = document.createElement("h4");
  title.className = "map-popup-title";
  title.textContent = item.nombre || "Canal";
  node.appendChild(title);

  const metrics = [
    formatMetric(item.length_m, "m"),
    formatMetric(item.area_m2, "m²"),
    formatMetric(item.average_depth_m, "m prof. media"),
  ].filter(Boolean);

  const subtitleParts = [];
  if (item.birth_id) {
    subtitleParts.push(item.birth_id);
  }
  if (metrics.length) {
    subtitleParts.push(metrics.join(" · "));
  }
  if (subtitleParts.length) {
    const meta = document.createElement("p");
    meta.className = "map-popup-meta";
    meta.textContent = subtitleParts.join(" · ");
    node.appendChild(meta);
  }

  const intro = String(item.intro_it || "").trim();
  if (intro) {
    const notes = document.createElement("p");
    notes.className = "map-popup-notes";
    notes.textContent = intro;
    node.appendChild(notes);
  }

  const attr = document.createElement("p");
  attr.style.fontSize = "0.75rem";
  attr.style.color = "#5e6762";
  attr.style.margin = "6px 0 0";
  attr.textContent = "MERGE Canals (2013)";
  node.appendChild(attr);

  return node;
}

function closeActiveCanalesPopup() {
  if (activeCanalesPopup) {
    activeCanalesPopup.remove();
    activeCanalesPopup = null;
  }
}

function openCanalPopup(map, lngLat, item) {
  if (!map || !lngLat || !item) {
    return;
  }
  closeActiveCanalesPopup();
  centerMapForMobilePopup(lngLat);
  activeCanalesPopup = new window.maplibregl.Popup({
    offset: 18,
    closeOnClick: true,
  })
    .setLngLat(lngLat)
    .setDOMContent(buildCanalPopupNode(item))
    .addTo(map);
}

function buildPolygonsGeoJson(rows) {
  const features = [];
  for (const row of rows) {
    const geom = normalizePolygonGeometry(row.shape_geojson);
    if (!geom) {
      continue;
    }
    const key = String(row.ck_id || row.birth_id || row.id || "");
    features.push({
      type: "Feature",
      geometry: geom,
      properties: { key },
    });
  }
  return { type: "FeatureCollection", features };
}

function ensurePolygonLayers(map, rows) {
  if (!map || !map.getStyle()) {
    return;
  }
  const fc = buildPolygonsGeoJson(rows);
  console.info("[canalesLayer] source polígonos:", fc.features.length, "features | filas:", rows.length);

  if (!map.getSource(CANALES_SOURCE_ID)) {
    map.addSource(CANALES_SOURCE_ID, { type: "geojson", data: fc });
  } else {
    map.getSource(CANALES_SOURCE_ID).setData(fc);
  }

  if (!map.getLayer(CANALES_FILL_LAYER_ID)) {
    map.addLayer({
      id: CANALES_FILL_LAYER_ID,
      type: "fill",
      source: CANALES_SOURCE_ID,
      paint: {
        "fill-color": "#2b6f8a",
        "fill-opacity": 0.3,
      },
    });
  }

  if (!map.getLayer(CANALES_LINE_LAYER_ID)) {
    map.addLayer({
      id: CANALES_LINE_LAYER_ID,
      type: "line",
      source: CANALES_SOURCE_ID,
      paint: {
        "line-color": "#174354",
        "line-width": 2,
      },
    });
  }

  map.moveLayer(CANALES_FILL_LAYER_ID);
  map.moveLayer(CANALES_LINE_LAYER_ID);
  map.setLayoutProperty(CANALES_FILL_LAYER_ID, "visibility", "visible");
  map.setLayoutProperty(CANALES_LINE_LAYER_ID, "visibility", "visible");

  if (!boundMaps.has(map)) {
    boundMaps.add(map);
    map.on("mouseenter", CANALES_FILL_LAYER_ID, () => {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", CANALES_FILL_LAYER_ID, () => {
      map.getCanvas().style.cursor = "";
    });
    map.on("click", CANALES_FILL_LAYER_ID, (ev) => {
      const feature = ev.features?.[0];
      const key = feature?.properties?.key;
      const item = key ? canalesByKey.get(String(key)) : null;
      if (item) {
        openCanalPopup(map, ev.lngLat, item);
      }
    });
  }
}

function clearCanalMarkers() {
  for (const marker of canalesMarkers) {
    marker.remove();
  }
  canalesMarkers = [];
}

function renderCanalMarkers(map, rows) {
  clearCanalMarkers();
  if (!map || !window.maplibregl) {
    return;
  }

  for (const row of rows) {
    const geom = parseGeoJson(row.geom_geojson);
    let lng = row.longitud;
    let lat = row.latitud;
    if (geom?.type === "Point" && Array.isArray(geom.coordinates) && geom.coordinates.length >= 2) {
      [lng, lat] = geom.coordinates;
    }
    if (!Number.isFinite(Number(lng)) || !Number.isFinite(Number(lat))) {
      continue;
    }

    const el = createCapaMarkerElement("canales", false);
    el.title = row.nombre || "Canal";
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openCanalPopup(map, [Number(lng), Number(lat)], row);
    });

    const marker = new window.maplibregl.Marker({
      element: el,
      anchor: "center",
    })
      .setLngLat([Number(lng), Number(lat)])
      .addTo(map);

    canalesMarkers.push(marker);
  }
}

export async function setCanalesLayerVisible(map, visible) {
  isLayerVisible = Boolean(visible);
  if (!map) {
    return;
  }

  if (!isLayerVisible) {
    closeActiveCanalesPopup();
    clearCanalMarkers();
    if (map.getLayer(CANALES_FILL_LAYER_ID)) {
      map.setLayoutProperty(CANALES_FILL_LAYER_ID, "visibility", "none");
    }
    if (map.getLayer(CANALES_LINE_LAYER_ID)) {
      map.setLayoutProperty(CANALES_LINE_LAYER_ID, "visibility", "none");
    }
    return;
  }

  const rows = await fetchCanalesPublicos();
  if (!isLayerVisible) {
    return;
  }
  if (map.isStyleLoaded()) {
    ensurePolygonLayers(map, rows);
  } else {
    map.once("load", () => {
      if (isLayerVisible) {
        ensurePolygonLayers(map, rows);
      }
    });
  }
  renderCanalMarkers(map, rows);
}

export function refreshCanalesLayerOnStyleLoad(map) {
  if (!isLayerVisible || !cachedCanales || !map) {
    return;
  }
  ensurePolygonLayers(map, cachedCanales);
}
