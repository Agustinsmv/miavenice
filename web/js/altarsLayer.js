/**
 * Capa visual independiente `altars` para el mapa principal (MapLibre GL JS).
 * Lee exclusivamente de `public.altars` con carga lazy y caché en memoria,
 * soporte bilingüe (es / en / it) y refresco en vivo del popup abierto.
 */

import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from "./config.js";
import { getCurrentLang } from "./i18n.js";
import { centerMapForMobilePopup, createCapaMarkerElement } from "./map.js";

let cachedAltars = null;
let inflightPromise = null;
let isLayerVisible = false;
let altarsMarkers = [];
let activeAltarPopup = null;
let activeAltarState = null;

const ALTARS_SELECT = [
  "ck_id",
  "pvid",
  "rizzi_code",
  "wiki_friendly_title",
  "lat_num",
  "lng_num",
  "coord_aproximada",
  "sestiere",
  "street",
  "street_address",
  "location_italian",
  "subtype",
  "material",
  "approximate_year",
  "height_cm",
  "width_cm",
  "general_subject",
  "specific_subject",
  "description_italian",
  "additional_notes_italian",
  "bibliography_italian",
  "texto_limpio_ficha",
  "desaparecida_en_2000",
  "texto_es",
  "texto_en",
  "traduccion_estado",
  "traduccion_revisada",
].join(",");

function getNormalizedLang() {
  const raw = getCurrentLang() || document.documentElement?.lang || "es";
  return String(raw).trim().toLowerCase().slice(0, 2) || "es";
}

function getLocalizedAltarText(item) {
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

function getTranslationStatusNote(item) {
  const lang = getNormalizedLang();
  const state = String(item.traduccion_estado || "").trim();
  if (state === "solo_it" && lang !== "it") {
    return lang === "en" ? "Italian description only" : "Ficha solo en italiano";
  }
  return "";
}

export async function fetchAltarsPublicos() {
  if (cachedAltars) {
    return cachedAltars;
  }
  if (inflightPromise) {
    return inflightPromise;
  }
  if (!SUPABASE_URL || !SUPABASE_PUBLISHABLE_KEY) {
    return [];
  }

  const url = `${SUPABASE_URL}/rest/v1/altars?select=${ALTARS_SELECT}&limit=500`;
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
      cachedAltars = Array.isArray(rows) ? rows : [];
      return cachedAltars;
    } catch (err) {
      console.warn("[altarsLayer] Error cargando public.altars:", err);
      return [];
    } finally {
      inflightPromise = null;
    }
  })();

  return inflightPromise;
}

function closeActiveAltarPopup() {
  if (activeAltarPopup) {
    activeAltarPopup.remove();
    activeAltarPopup = null;
  }
  activeAltarState = null;
}

function buildAltarPopupNode(item) {
  const node = document.createElement("div");
  node.className = "map-popup-content";

  const title = document.createElement("h4");
  title.className = "map-popup-title";
  title.textContent = item.wiki_friendly_title || item.pvid || "Altar";
  node.appendChild(title);

  const dims =
    item.height_cm &&
    item.width_cm &&
    item.height_cm !== "unknown" &&
    item.width_cm !== "unknown"
      ? `${item.height_cm}×${item.width_cm} cm`
      : null;

  const metaParts = [
    item.pvid,
    item.rizzi_code && item.rizzi_code !== "unknown" ? item.rizzi_code : null,
    item.subtype && item.subtype !== "unknown" ? item.subtype : null,
    item.material && item.material !== "unknown" ? item.material : null,
    item.approximate_year && item.approximate_year !== "unknown"
      ? item.approximate_year
      : null,
    dims,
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
    approxEl.textContent = "Ubicación aproximada por calle/número cívico";
    node.appendChild(approxEl);
  }

  const mainText = getLocalizedAltarText(item);
  const statusNote = getTranslationStatusNote(item);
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

  const extraNotes = String(item.additional_notes_italian || "").trim();
  if (extraNotes && extraNotes !== "unknown") {
    const extraEl = document.createElement("p");
    extraEl.className = "map-popup-meta";
    extraEl.textContent = extraNotes;
    node.appendChild(extraEl);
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

function openAltarPopup(map, lngLat, item, { centerOnMobile = true } = {}) {
  if (!map || !lngLat || !item) {
    return;
  }
  closeActiveAltarPopup();
  if (centerOnMobile) {
    centerMapForMobilePopup(lngLat);
  }
  activeAltarState = { map, lngLat, item };
  const popup = new window.maplibregl.Popup({
    offset: 18,
    closeOnClick: true,
  })
    .setLngLat(lngLat)
    .setDOMContent(buildAltarPopupNode(item))
    .addTo(map);
  activeAltarPopup = popup;
  popup.on("close", () => {
    if (activeAltarPopup === popup) {
      activeAltarState = null;
      activeAltarPopup = null;
    }
  });
}

export function refreshOpenAltarPopup() {
  if (!activeAltarPopup || !activeAltarState) {
    return;
  }
  if (typeof activeAltarPopup.isOpen === "function" && !activeAltarPopup.isOpen()) {
    return;
  }
  const { map, lngLat, item } = activeAltarState;
  openAltarPopup(map, lngLat, item, { centerOnMobile: false });
}

function clearAltarsMarkers() {
  for (const marker of altarsMarkers) {
    marker.remove();
  }
  altarsMarkers = [];
}

function renderAltarsMarkers(map, rows) {
  clearAltarsMarkers();
  if (!map || !window.maplibregl) {
    return;
  }

  for (const row of rows) {
    const lat = Number(row.lat_num);
    const lng = Number(row.lng_num);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      continue;
    }

    const el = createCapaMarkerElement("altars", false);
    el.title = row.wiki_friendly_title || row.pvid || "Altar";
    if (row.coord_aproximada) {
      el.classList.add("is-altar-approx");
    }
    if (row.desaparecida_en_2000) {
      el.classList.add("is-altar-missing");
    }

    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openAltarPopup(map, [lng, lat], row);
    });

    const marker = new window.maplibregl.Marker({
      element: el,
      anchor: "center",
    })
      .setLngLat([lng, lat])
      .addTo(map);

    altarsMarkers.push(marker);
  }
}

export async function setAltarsLayerVisible(map, visible) {
  isLayerVisible = Boolean(visible);
  if (!map) {
    return;
  }
  if (!isLayerVisible) {
    closeActiveAltarPopup();
    clearAltarsMarkers();
    return;
  }

  const rows = await fetchAltarsPublicos();
  if (!isLayerVisible) {
    return;
  }
  renderAltarsMarkers(map, rows);
}
