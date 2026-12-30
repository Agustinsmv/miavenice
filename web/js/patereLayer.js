/**
 * Capa visual independiente `patere` para el mapa principal (MapLibre GL JS).
 * Lee exclusivamente de `public.patere` con carga lazy y caché en memoria,
 * aplicando un ligero desplazamiento visual solo en renderizado cuando varias
 * piezas comparten edificio (sin alterar lat_num / lng_num reales).
 */

import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from "./config.js";
import { getCurrentLang } from "./i18n.js";
import { centerMapForMobilePopup, createCapaMarkerElement } from "./map.js";
import { normalizeExternalUrl } from "./supabase.js";

let cachedPatere = null;
let inflightPromise = null;
let isLayerVisible = false;
let patereMarkers = [];
let activePaterePopup = null;
let activePatereState = null;

const PATERE_SELECT = [
  "ck_id",
  "pvid",
  "rizzi_code",
  "wiki_friendly_title",
  "lat_num",
  "lng_num",
  "coord_origen",
  "coord_aproximada",
  "coord_nota",
  "sestiere",
  "parish",
  "street",
  "street_address",
  "location_italian",
  "subtype",
  "material",
  "approximate_year",
  "diameter_cm",
  "general_subject",
  "specific_subject",
  "texto_limpio_ficha",
  "description_italian",
  "texto_es",
  "texto_en",
  "traduccion_estado",
  "traduccion_revisada",
  "bibliography_italian",
  "image_url_segura",
  "desaparecida_en_2000",
  "texto_con_incidencias",
].join(",");

export async function fetchPaterePublicas() {
  if (cachedPatere) {
    return cachedPatere;
  }
  if (inflightPromise) {
    return inflightPromise;
  }
  if (!SUPABASE_URL || !SUPABASE_PUBLISHABLE_KEY) {
    return [];
  }

  const url = `${SUPABASE_URL}/rest/v1/patere?select=${PATERE_SELECT}&limit=1000`;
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
      cachedPatere = Array.isArray(rows) ? rows : [];
      return cachedPatere;
    } catch (err) {
      console.warn("[patereLayer] Error cargando public.patere:", err);
      return [];
    } finally {
      inflightPromise = null;
    }
  })();

  return inflightPromise;
}

function closeActivePaterePopup() {
  if (activePaterePopup) {
    activePaterePopup.remove();
    activePaterePopup = null;
  }
  activePatereState = null;
}

function getNormalizedLang() {
  const raw = getCurrentLang() || document.documentElement?.lang || "es";
  return String(raw).trim().toLowerCase().slice(0, 2) || "es";
}

function getLocalizedPateraText(item) {
  const lang = getNormalizedLang();
  const fallbackIt = String(
    item.texto_limpio_ficha || item.description_italian || ""
  ).trim();

  if (lang === "en") {
    return String(item.texto_en || fallbackIt).trim();
  }
  if (lang === "it") {
    return fallbackIt;
  }
  return String(item.texto_es || fallbackIt).trim();
}

function getTranslationStatusNote(item, mainText) {
  const lang = getNormalizedLang();
  const state = String(item.traduccion_estado || "").trim();
  if (state === "solo_it" && lang !== "it") {
    return lang === "en" ? "Italian description only" : "Ficha solo en italiano";
  }
  if (state === "pendiente_revision" && !mainText) {
    return lang === "en"
      ? "No catalogued description"
      : lang === "it"
        ? "Nessuna descrizione catalogata"
        : "Sin descripción catalogada";
  }
  return "";
}

function buildPateraPopupNode(item) {
  const node = document.createElement("div");
  node.className = "map-popup-content";

  const safeImg = normalizeExternalUrl(item.image_url_segura);
  if (safeImg) {
    const imgEl = document.createElement("img");
    imgEl.className = "map-popup-thumb";
    imgEl.src = safeImg;
    imgEl.alt = item.wiki_friendly_title || item.pvid || "Patera";
    imgEl.loading = "lazy";
    node.appendChild(imgEl);
  }

  const title = document.createElement("h4");
  title.className = "map-popup-title";
  title.textContent = item.wiki_friendly_title || item.pvid || "Patera";
  node.appendChild(title);

  const metaParts = [
    item.pvid,
    item.rizzi_code && item.rizzi_code !== "unknown" ? item.rizzi_code : null,
    item.subtype && item.subtype !== "unknown" ? item.subtype : null,
    item.material && item.material !== "unknown" ? item.material : null,
    item.diameter_cm && item.diameter_cm !== "unknown" ? `${item.diameter_cm} cm` : null,
    item.sestiere,
    item.street,
  ].filter(Boolean);

  if (metaParts.length) {
    const meta = document.createElement("p");
    meta.className = "map-popup-meta";
    meta.textContent = metaParts.join(" · ");
    node.appendChild(meta);
  }

  if (item.desaparecida_en_2000) {
    const missingEl = document.createElement("p");
    missingEl.className = "map-popup-missing";
    missingEl.textContent = "Pieza marcada como desaparecida en 2000";
    node.appendChild(missingEl);
  }

  if (item.coord_aproximada) {
    const approxEl = document.createElement("p");
    approxEl.className = "map-popup-badge-note";
    approxEl.textContent =
      item.coord_nota || "Ubicación aproximada al edificio";
    node.appendChild(approxEl);
  }

  const mainText = getLocalizedPateraText(item);
  const statusNote = getTranslationStatusNote(item, mainText);
  if (statusNote) {
    const statusEl = document.createElement("p");
    statusEl.className = "map-popup-badge-note";
    statusEl.textContent = statusNote;
    node.appendChild(statusEl);
  }

  if (mainText) {
    const notes = document.createElement("p");
    notes.className = "map-popup-notes";
    notes.textContent = mainText;
    node.appendChild(notes);
  }

  const locIt = String(item.location_italian || "").trim();
  if (locIt && locIt !== mainText) {
    const locEl = document.createElement("p");
    locEl.className = "map-popup-meta";
    locEl.textContent = locIt;
    node.appendChild(locEl);
  }

  const biblio = String(item.bibliography_italian || "").trim();
  if (biblio && biblio !== "unknown") {
    const bibEl = document.createElement("p");
    bibEl.className = "map-popup-biblio";
    bibEl.textContent = biblio;
    node.appendChild(bibEl);
  }

  return node;
}

function openPateraPopup(map, lngLat, item) {
  if (!map || !lngLat || !item) {
    return;
  }
  closeActivePaterePopup();
  centerMapForMobilePopup(lngLat);
  activePatereState = { map, lngLat, item };
  activePaterePopup = new window.maplibregl.Popup({
    offset: 18,
    closeOnClick: true,
  })
    .setLngLat(lngLat)
    .setDOMContent(buildPateraPopupNode(item))
    .addTo(map);
  activePaterePopup.on("close", () => {
    activePatereState = null;
    activePaterePopup = null;
  });
}

export function refreshOpenPaterePopup() {
  if (!activePaterePopup || !activePatereState) {
    return;
  }
  if (typeof activePaterePopup.isOpen === "function" && !activePaterePopup.isOpen()) {
    return;
  }
  activePaterePopup.setDOMContent(buildPateraPopupNode(activePatereState.item));
}

function clearPatereMarkers() {
  for (const marker of patereMarkers) {
    marker.remove();
  }
  patereMarkers = [];
}

/**
 * Calcula coordenadas visuales evitando solapamiento exacto cuando N > 1 piezas
 * comparten edificio, sin mutar lat_num / lng_num del registro original.
 */
function computeRenderPositions(rows) {
  const groups = new Map();
  for (const row of rows) {
    const lat = Number(row.lat_num);
    const lng = Number(row.lng_num);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      continue;
    }
    const key = `${lat.toFixed(6)},${lng.toFixed(6)}`;
    if (!groups.has(key)) {
      groups.set(key, []);
    }
    groups.get(key).push({ row, lat, lng });
  }

  const positioned = [];
  for (const entries of groups.values()) {
    const n = entries.length;
    if (n === 1) {
      positioned.push({
        row: entries[0].row,
        renderLat: entries[0].lat,
        renderLng: entries[0].lng,
      });
      continue;
    }
    const radiusLat = 0.000045 + Math.min(n, 10) * 0.000003;
    const radiusLng = radiusLat / Math.cos((entries[0].lat * Math.PI) / 180);
    entries.forEach((entry, idx) => {
      const angle = (idx / n) * 2 * Math.PI;
      positioned.push({
        row: entry.row,
        renderLat: entry.lat + radiusLat * Math.sin(angle),
        renderLng: entry.lng + radiusLng * Math.cos(angle),
      });
    });
  }
  return positioned;
}

function renderPatereMarkers(map, rows) {
  clearPatereMarkers();
  if (!map || !window.maplibregl) {
    return;
  }

  const positioned = computeRenderPositions(rows);
  for (const { row, renderLat, renderLng } of positioned) {
    const el = createCapaMarkerElement("patere", false);
    el.title = row.wiki_friendly_title || row.pvid || "Patera";
    if (row.coord_aproximada) {
      el.classList.add("is-patere-approx");
    }
    if (row.desaparecida_en_2000) {
      el.classList.add("is-patere-missing");
    }

    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openPateraPopup(map, [renderLng, renderLat], row);
    });

    const marker = new window.maplibregl.Marker({
      element: el,
      anchor: "center",
    })
      .setLngLat([renderLng, renderLat])
      .addTo(map);

    patereMarkers.push(marker);
  }
}

export async function setPatereLayerVisible(map, visible) {
  isLayerVisible = Boolean(visible);
  if (!map) {
    return;
  }
  if (!isLayerVisible) {
    closeActivePaterePopup();
    clearPatereMarkers();
    return;
  }

  const rows = await fetchPaterePublicas();
  if (!isLayerVisible) {
    return;
  }
  renderPatereMarkers(map, rows);
}
