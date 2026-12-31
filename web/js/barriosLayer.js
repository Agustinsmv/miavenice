/**
 * Capa visual independiente `barrios` (Sestieri e islas de Venecia)
 * con carga lazy desde `./data/venecia_barrios.geojson`.
 */

import { getCurrentLang } from "./i18n.js";

const BARRIOS_SOURCE_ID = "barrios-polygons-source";
const BARRIOS_FILL_LAYER_ID = "barrios-polygons-fill";
const BARRIOS_LINE_LAYER_ID = "barrios-polygons-line";

let cachedGeoJson = null;
let inflightPromise = null;
let isVisible = false;
const boundMaps = new WeakSet();

async function loadBarriosGeoJson() {
  if (cachedGeoJson) return cachedGeoJson;
  if (inflightPromise) return inflightPromise;

  inflightPromise = fetch("./data/venecia_barrios.geojson")
    .then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    })
    .then((data) => {
      cachedGeoJson = data;
      return data;
    })
    .finally(() => {
      inflightPromise = null;
    });

  return inflightPromise;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function bindEvents(map) {
  if (!map || boundMaps.has(map)) return;
  boundMaps.add(map);

  map.on("mouseenter", BARRIOS_FILL_LAYER_ID, () => {
    map.getCanvas().style.cursor = "pointer";
  });
  map.on("mouseleave", BARRIOS_FILL_LAYER_ID, () => {
    map.getCanvas().style.cursor = "";
  });
  map.on("click", BARRIOS_FILL_LAYER_ID, (e) => {
    const feat = e.features?.[0];
    if (!feat) return;
    const p = feat.properties || {};
    const lang = getCurrentLang();
    const typeLabel = p.es_historico
      ? lang === "it"
        ? "Sestiere / Centro storico"
        : lang === "vec"
          ? "Sestiere / Sentro stòrico"
          : lang === "en"
            ? "Sestiere / Historic center"
            : "Sestiere / Centro histórico"
      : lang === "it"
        ? "Isola / Territorio lagunare"
        : lang === "vec"
          ? "Ìxoła / Teritòrio łagunare"
          : lang === "en"
            ? "Island / Lagoon area"
            : "Isla / Territorio lagunar";
    const srcPrefix = lang === "it" || lang === "vec" ? "Fonte" : lang === "en" ? "Source" : "Fuente";

    new maplibregl.Popup({ closeButton: true, maxWidth: "240px" })
      .setLngLat(e.lngLat)
      .setHTML(`
        <div class="marea-popup">
          <strong>${escapeHtml(p.nombre || "Sestiere / Isla")}</strong>
          <div class="marea-popup-meta">${typeLabel}</div>
          <div class="marea-popup-meta">${srcPrefix}: ${escapeHtml(p.fuente || "OpenStreetMap")}</div>
        </div>
      `)
      .addTo(map);
  });
}

function ensureLayers(map, geojson) {
  if (!map.getSource(BARRIOS_SOURCE_ID)) {
    map.addSource(BARRIOS_SOURCE_ID, {
      type: "geojson",
      data: geojson,
    });
  }

  if (!map.getLayer(BARRIOS_FILL_LAYER_ID)) {
    map.addLayer({
      id: BARRIOS_FILL_LAYER_ID,
      type: "fill",
      source: BARRIOS_SOURCE_ID,
      layout: { visibility: isVisible ? "visible" : "none" },
      paint: {
        "fill-color": ["get", "color"],
        "fill-opacity": ["case", ["boolean", ["get", "es_historico"], false], 0.16, 0.1],
      },
    });
  }

  if (!map.getLayer(BARRIOS_LINE_LAYER_ID)) {
    map.addLayer({
      id: BARRIOS_LINE_LAYER_ID,
      type: "line",
      source: BARRIOS_SOURCE_ID,
      layout: { visibility: isVisible ? "visible" : "none" },
      paint: {
        "line-color": ["get", "color"],
        "line-width": ["case", ["boolean", ["get", "es_historico"], false], 2.2, 1.4],
        "line-opacity": 0.78,
      },
    });
  }

  bindEvents(map);
}

export async function setBarriosLayerVisible(map, visible) {
  isVisible = Boolean(visible);
  if (!map) return;

  const apply = async () => {
    if (isVisible) {
      const data = await loadBarriosGeoJson();
      ensureLayers(map, data);
    }
    const vis = isVisible ? "visible" : "none";
    if (map.getLayer(BARRIOS_FILL_LAYER_ID)) {
      map.setLayoutProperty(BARRIOS_FILL_LAYER_ID, "visibility", vis);
    }
    if (map.getLayer(BARRIOS_LINE_LAYER_ID)) {
      map.setLayoutProperty(BARRIOS_LINE_LAYER_ID, "visibility", vis);
    }
  };

  if (map.isStyleLoaded()) {
    await apply();
  } else {
    map.once("load", apply);
  }
}
