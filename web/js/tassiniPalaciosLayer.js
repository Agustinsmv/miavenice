/**
 * Capa visual independiente `tassini_palacios` para el mapa principal (MapLibre GL JS).
 * Carga bajo demanda (nunca en el arranque inicial):
 *  1) Caché local en navegador (localStorage `miavenice_tassini_v1`, TTL 24 h)
 *  2) Consulta REST de solo lectura a `public.palacios_tassini` en Supabase
 *  3) Respaldo estático offline en `./data/tassini_palacios_*.json|geojson`
 */

import { SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from "./config.js";
import { getCurrentLang } from "./i18n.js";
import { centerMapForMobilePopup, createCapaMarkerElement } from "./map.js";

const CACHE_KEY = "miavenice_tassini_v1";
const CACHE_TTL_MS = 24 * 60 * 60 * 1000;

const GEOJSON_URL = "./data/tassini_palacios_capa.geojson";
const FUENTES_URL = "./data/tassini_fuentes_externas.json";
const NO_GEO_URL = "./data/tassini_palacios_no_geolocalizados.json";

const TASSINI_SELECT = [
  "numero",
  "slug",
  "nombre_es",
  "nombre_en",
  "nombre_it",
  "descripcion_es",
  "descripcion_en",
  "descripcion_it",
  "sestiere",
  "parroquia",
  "numero_anagrafico",
  "estado_revision",
  "estado_fisico",
  "lat",
  "lon",
  "wikidata_qid",
  "fuentes_externas",
].join(",");

let cachedGeoRows = null;
let cachedNoGeoRows = null;
let inflightLoadPromise = null;

let isLayerVisible = false;
let tassiniMarkers = [];
let activeTassiniPopup = null;
let activeTassiniState = null;
let indexPanelEl = null;
let isIndexExpanded = false;
let selectedNoGeoNum = null;

function getNormalizedLang() {
  const raw = getCurrentLang() || document.documentElement?.lang || "es";
  const short = String(raw).trim().toLowerCase().slice(0, 2);
  return short === "it" || short === "en" || short === "es" ? short : "es";
}

function getLangOrder(lang) {
  if (lang === "it") return ["it", "es", "en"];
  if (lang === "en") return ["en", "it", "es"];
  return ["es", "it", "en"];
}

function getLocalizedField(row, baseKey) {
  const lang = getNormalizedLang();
  for (const code of getLangOrder(lang)) {
    const val = String(row?.[`${baseKey}_${code}`] || "").trim();
    if (val) {
      return { text: val, langUsed: code };
    }
  }
  return { text: "", langUsed: lang };
}

function formatTassiniMarkdownText(rawText) {
  return String(rawText || "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/\*(.*?)\*/g, "$1")
    .replace(/^\s*\*\s+/gm, "• ")
    .trim();
}

function getUiLabels(lang) {
  if (lang === "it") {
    return {
      tassiniHeading: "Giuseppe Tassini (MD)",
      externalHeading: "Fonti esterne",
      openLink: "Apri fonte ↗",
      noGeoBtn: "Non geolocalizzati",
      noGeoTitle: "Palazzi non geolocalizzati",
      noGeoEmpty: "Nessun elemento",
      statusMissing: "Demolito / scomparso",
      statusPending: "In attesa di cívico",
    };
  }
  if (lang === "en") {
    return {
      tassiniHeading: "Giuseppe Tassini (MD)",
      externalHeading: "External sources",
      openLink: "Open source ↗",
      noGeoBtn: "Not geolocated",
      noGeoTitle: "Non-geolocated palaces",
      noGeoEmpty: "No items",
      statusMissing: "Demolished / missing",
      statusPending: "Pending civic number",
    };
  }
  return {
    tassiniHeading: "Giuseppe Tassini (MD)",
    externalHeading: "Fuentes externas",
    openLink: "Abrir fuente ↗",
    noGeoBtn: "No geolocalizados",
    noGeoTitle: "Palacios no geolocalizados",
    noGeoEmpty: "Sin elementos",
    statusMissing: "Demolido / desaparecido",
    statusPending: "Pendiente de cívico",
  };
}

function readLocalCache() {
  try {
    const raw = window.localStorage?.getItem(CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (
      !parsed ||
      typeof parsed.savedAt !== "number" ||
      Date.now() - parsed.savedAt > CACHE_TTL_MS ||
      !Array.isArray(parsed.geoRows) ||
      !Array.isArray(parsed.noGeoRows)
    ) {
      return null;
    }
    return { geoRows: parsed.geoRows, noGeoRows: parsed.noGeoRows };
  } catch {
    return null;
  }
}

function writeLocalCache(geoRows, noGeoRows) {
  try {
    window.localStorage?.setItem(
      CACHE_KEY,
      JSON.stringify({
        savedAt: Date.now(),
        geoRows,
        noGeoRows,
      })
    );
  } catch {
    // Ignorar errores de cuota o modo privado
  }
}

async function fetchFromSupabase() {
  if (!SUPABASE_URL || !SUPABASE_PUBLISHABLE_KEY) {
    throw new Error("Faltan credenciales públicas de Supabase");
  }
  const url = `${SUPABASE_URL}/rest/v1/palacios_tassini?select=${TASSINI_SELECT}&order=numero.asc&limit=200`;
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), 8000) : null;

  try {
    const resp = await fetch(url, {
      headers: {
        apikey: SUPABASE_PUBLISHABLE_KEY,
        Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
        Accept: "application/json",
      },
      signal: controller?.signal,
    });
    if (!resp.ok) {
      throw new Error(`Supabase HTTP ${resp.status}`);
    }
    const rows = await resp.json();
    if (!Array.isArray(rows) || !rows.length) {
      throw new Error("Supabase devolvió una lista vacía");
    }

    const geoRows = [];
    const noGeoRows = [];
    for (const row of rows) {
      const lat = row.lat !== null && row.lat !== undefined ? Number(row.lat) : NaN;
      const lon = row.lon !== null && row.lon !== undefined ? Number(row.lon) : NaN;
      if (Number.isFinite(lat) && Number.isFinite(lon)) {
        geoRows.push({ ...row, lat, lon });
      } else {
        noGeoRows.push(row);
      }
    }
    return { geoRows, noGeoRows };
  } finally {
    if (timer) clearTimeout(timer);
  }
}

async function fetchFromStaticFallback() {
  const [geoResp, fuentesResp, noGeoResp] = await Promise.all([
    fetch(GEOJSON_URL, { headers: { Accept: "application/json" } }),
    fetch(FUENTES_URL, { headers: { Accept: "application/json" } }),
    fetch(NO_GEO_URL, { headers: { Accept: "application/json" } }),
  ]);
  if (!geoResp.ok) throw new Error(`GeoJSON HTTP ${geoResp.status}`);
  if (!fuentesResp.ok) throw new Error(`Fuentes HTTP ${fuentesResp.status}`);
  if (!noGeoResp.ok) throw new Error(`NoGeo HTTP ${noGeoResp.status}`);

  const [geoData, fuentesData, noGeoData] = await Promise.all([
    geoResp.json(),
    fuentesResp.json(),
    noGeoResp.json(),
  ]);

  const fuentesMap = fuentesData && typeof fuentesData === "object" ? fuentesData : {};
  const features = Array.isArray(geoData?.features) ? geoData.features : [];
  const geoRows = features
    .map((f) => {
      const coords = f?.geometry?.coordinates;
      const props = f?.properties;
      if (!Array.isArray(coords) || coords.length < 2 || !props) return null;
      const lon = Number(coords[0]);
      const lat = Number(coords[1]);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
      const ext = fuentesMap[String(props.numero)] || null;
      return {
        ...props,
        lat,
        lon,
        wikidata_qid: ext?.wikidata_qid || props.wikidata_qid || null,
        fuentes_externas: Array.isArray(ext?.fuentes) && ext.fuentes.length ? ext.fuentes : null,
      };
    })
    .filter(Boolean);

  const noGeoRows = Array.isArray(noGeoData)
    ? noGeoData.map((item) => {
        const ext = fuentesMap[String(item.numero)] || null;
        return {
          ...item,
          wikidata_qid: ext?.wikidata_qid || null,
          fuentes_externas: Array.isArray(ext?.fuentes) && ext.fuentes.length ? ext.fuentes : null,
        };
      })
    : [];

  return { geoRows, noGeoRows };
}

export async function loadTassiniPalaciosData() {
  if (cachedGeoRows && cachedNoGeoRows) {
    return { geoRows: cachedGeoRows, noGeoRows: cachedNoGeoRows };
  }
  if (inflightLoadPromise) {
    return inflightLoadPromise;
  }

  inflightLoadPromise = (async () => {
    const localCached = readLocalCache();
    if (localCached) {
      cachedGeoRows = localCached.geoRows;
      cachedNoGeoRows = localCached.noGeoRows;
      return localCached;
    }

    try {
      const supaData = await fetchFromSupabase();
      cachedGeoRows = supaData.geoRows;
      cachedNoGeoRows = supaData.noGeoRows;
      writeLocalCache(cachedGeoRows, cachedNoGeoRows);
      return supaData;
    } catch (supaErr) {
      console.warn("[tassiniPalaciosLayer] Supabase no disponible, usando respaldo local:", supaErr);
      try {
        const fallbackData = await fetchFromStaticFallback();
        cachedGeoRows = fallbackData.geoRows;
        cachedNoGeoRows = fallbackData.noGeoRows;
        return fallbackData;
      } catch (fbErr) {
        console.warn("[tassiniPalaciosLayer] Error cargando respaldo local:", fbErr);
        return { geoRows: [], noGeoRows: [] };
      }
    } finally {
      inflightLoadPromise = null;
    }
  })();

  return inflightLoadPromise;
}

function closeActiveTassiniPopup() {
  if (activeTassiniPopup) {
    activeTassiniPopup.remove();
    activeTassiniPopup = null;
  }
  activeTassiniState = null;
}

function buildTassiniPopupNode(row) {
  const lang = getNormalizedLang();
  const labels = getUiLabels(lang);

  const node = document.createElement("div");
  node.className = "map-popup-content tassini-popup";

  const { text: localizedTitle } = getLocalizedField(row, "nombre");
  const title = document.createElement("h4");
  title.className = "map-popup-title";
  title.textContent = `#${row.numero} — ${localizedTitle || row.slug || "Palazzo"}`;
  node.appendChild(title);

  const metaParts = [
    row.sestiere,
    row.parroquia,
    row.numero_anagrafico ? `N. A. ${row.numero_anagrafico}` : null,
    row.estado_fisico && row.estado_fisico !== "sin_confirmar"
      ? row.estado_fisico
      : null,
  ].filter(Boolean);

  if (metaParts.length) {
    const meta = document.createElement("p");
    meta.className = "map-popup-meta";
    meta.textContent = metaParts.join(" · ");
    node.appendChild(meta);
  }

  // Apartado 1 — Giuseppe Tassini (MD)
  const { text: rawDesc, langUsed: descLang } = getLocalizedField(
    row,
    "descripcion"
  );
  const formattedDesc = formatTassiniMarkdownText(rawDesc);

  const tassiniSection = document.createElement("section");
  tassiniSection.className = "tassini-section tassini-section--md";

  const tassiniHead = document.createElement("div");
  tassiniHead.className = "tassini-section-header";
  tassiniHead.textContent = `${labels.tassiniHeading} · [${descLang.toUpperCase()}]`;
  tassiniSection.appendChild(tassiniHead);

  if (formattedDesc) {
    const descEl = document.createElement("div");
    descEl.className = "tassini-md-body";
    descEl.textContent = formattedDesc;
    tassiniSection.appendChild(descEl);
  }
  node.appendChild(tassiniSection);

  // Apartado 2 — Fuentes externas (desde jsonb `fuentes_externas` o respaldo local)
  const fuentes = Array.isArray(row.fuentes_externas) ? row.fuentes_externas : [];
  const wikidataQid = String(row.wikidata_qid || "").trim();

  if (fuentes.length > 0) {
    const extSection = document.createElement("section");
    extSection.className = "tassini-section tassini-section--ext";

    const extHead = document.createElement("div");
    extHead.className = "tassini-section-header";
    extHead.textContent = labels.externalHeading;
    extSection.appendChild(extHead);

    for (const src of fuentes) {
      const card = document.createElement("div");
      card.className = "tassini-ext-item";

      const titleLine = document.createElement("div");
      titleLine.className = "tassini-ext-title";

      const badge = document.createElement("span");
      badge.className = "tassini-lang-badge";
      badge.textContent = `[${String(src.idioma || "it").toLowerCase()}]`;
      titleLine.appendChild(badge);

      const titleText = document.createElement("span");
      titleText.textContent = ` ${src.titulo || src.tipo || "Fuente"}`;
      titleLine.appendChild(titleText);
      card.appendChild(titleLine);

      if (src.extracto_corto) {
        const exEl = document.createElement("p");
        exEl.className = "tassini-ext-extract";
        exEl.textContent = src.extracto_corto;
        card.appendChild(exEl);
      }

      if (src.url) {
        const link = document.createElement("a");
        link.className = "map-popup-link tassini-ext-link";
        link.href = src.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = labels.openLink;
        card.appendChild(link);
      }

      extSection.appendChild(card);
    }

    if (wikidataQid) {
      const qidNote = document.createElement("div");
      qidNote.className = "tassini-qid-inline";
      const qidLink = document.createElement("a");
      qidLink.href = `https://www.wikidata.org/wiki/${encodeURIComponent(wikidataQid)}`;
      qidLink.target = "_blank";
      qidLink.rel = "noopener noreferrer";
      qidLink.textContent = `Wikidata: ${wikidataQid}`;
      qidNote.appendChild(qidLink);
      extSection.appendChild(qidNote);
    }

    node.appendChild(extSection);
  } else if (wikidataQid) {
    const qidOnly = document.createElement("div");
    qidOnly.className = "tassini-qid-only";
    const qidLink = document.createElement("a");
    qidLink.href = `https://www.wikidata.org/wiki/${encodeURIComponent(wikidataQid)}`;
    qidLink.target = "_blank";
    qidLink.rel = "noopener noreferrer";
    qidLink.textContent = `Wikidata: ${wikidataQid} ↗`;
    qidOnly.appendChild(qidLink);
    node.appendChild(qidOnly);
  }

  return node;
}

function openTassiniPopup(map, lngLat, row, { centerOnMobile = true } = {}) {
  if (!map || !lngLat || !row) {
    return;
  }
  closeActiveTassiniPopup();
  if (centerOnMobile) {
    centerMapForMobilePopup(lngLat);
  }
  activeTassiniState = { map, lngLat, row };
  const popup = new window.maplibregl.Popup({
    offset: 18,
    closeOnClick: true,
    maxWidth: "340px",
  })
    .setLngLat(lngLat)
    .setDOMContent(buildTassiniPopupNode(row))
    .addTo(map);
  activeTassiniPopup = popup;
  popup.on("close", () => {
    if (activeTassiniPopup === popup) {
      activeTassiniState = null;
      activeTassiniPopup = null;
    }
  });
}

function removeNoGeoPanel() {
  if (indexPanelEl) {
    indexPanelEl.remove();
    indexPanelEl = null;
  }
}

function renderNoGeoPanel(map) {
  removeNoGeoPanel();
  if (!isLayerVisible || !map) {
    return;
  }
  const mapContainer =
    map.getContainer?.()?.parentElement || document.getElementById("map")?.parentElement;
  if (!mapContainer) {
    return;
  }

  const lang = getNormalizedLang();
  const labels = getUiLabels(lang);
  const items = Array.isArray(cachedNoGeoRows) ? cachedNoGeoRows : [];

  const panel = document.createElement("div");
  panel.className = "tassini-nogeo-panel";

  const toggleBtn = document.createElement("button");
  toggleBtn.type = "button";
  toggleBtn.className = "tassini-nogeo-toggle";
  toggleBtn.setAttribute("aria-expanded", String(isIndexExpanded));
  toggleBtn.textContent = `${labels.noGeoBtn} (${items.length})`;
  toggleBtn.addEventListener("click", () => {
    isIndexExpanded = !isIndexExpanded;
    renderNoGeoPanel(map);
  });
  panel.appendChild(toggleBtn);

  if (isIndexExpanded) {
    const body = document.createElement("div");
    body.className = "tassini-nogeo-body";

    const heading = document.createElement("div");
    heading.className = "tassini-nogeo-heading";
    heading.textContent = labels.noGeoTitle;
    body.appendChild(heading);

    if (!items.length) {
      const empty = document.createElement("p");
      empty.className = "map-popup-meta";
      empty.textContent = labels.noGeoEmpty;
      body.appendChild(empty);
    } else {
      for (const item of items) {
        const card = document.createElement("div");
        card.className = "tassini-nogeo-item";

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tassini-nogeo-item-btn";
        const { text: itemName } = getLocalizedField(item, "nombre");
        const statusText =
          item.estado_revision === "no_existe"
            ? labels.statusMissing
            : labels.statusPending;

        const titleSpan = document.createElement("span");
        titleSpan.className = "tassini-nogeo-item-title";
        titleSpan.textContent = `#${item.numero} — ${itemName}`;
        btn.appendChild(titleSpan);

        const metaSpan = document.createElement("span");
        metaSpan.className = "tassini-nogeo-item-meta";
        metaSpan.textContent = `${item.sestiere || ""} · ${statusText}`;
        btn.appendChild(metaSpan);

        btn.addEventListener("click", () => {
          selectedNoGeoNum = selectedNoGeoNum === item.numero ? null : item.numero;
          renderNoGeoPanel(map);
        });
        card.appendChild(btn);

        if (selectedNoGeoNum === item.numero) {
          const { text: rawDesc } = getLocalizedField(item, "descripcion");
          const detail = document.createElement("div");
          detail.className = "tassini-nogeo-detail";
          detail.textContent = formatTassiniMarkdownText(rawDesc);
          card.appendChild(detail);
        }

        body.appendChild(card);
      }
    }

    panel.appendChild(body);
  }

  mapContainer.appendChild(panel);
  indexPanelEl = panel;
}

export function refreshOpenTassiniPopup() {
  if (isLayerVisible && activeTassiniState?.map) {
    renderNoGeoPanel(activeTassiniState.map);
  } else if (isLayerVisible && indexPanelEl) {
    const mapInstance = tassiniMarkers[0]?._map || null;
    if (mapInstance) {
      renderNoGeoPanel(mapInstance);
    }
  }

  if (!activeTassiniPopup || !activeTassiniState) {
    return;
  }
  if (typeof activeTassiniPopup.isOpen === "function" && !activeTassiniPopup.isOpen()) {
    return;
  }
  const { map, lngLat, row } = activeTassiniState;
  openTassiniPopup(map, lngLat, row, { centerOnMobile: false });
}

function clearTassiniMarkers() {
  for (const marker of tassiniMarkers) {
    marker.remove();
  }
  tassiniMarkers = [];
}

function renderTassiniMarkers(map, geoRows) {
  clearTassiniMarkers();
  if (!map || !window.maplibregl) {
    return;
  }

  for (const row of geoRows) {
    const lat = Number(row.lat);
    const lng = Number(row.lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      continue;
    }

    const el = createCapaMarkerElement("tassini_palacios", false);
    const { text: localizedTitle } = getLocalizedField(row, "nombre");
    el.title = `#${row.numero} — ${localizedTitle || row.slug || "Palazzo"}`;
    el.dataset.tassiniNumero = String(row.numero);

    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openTassiniPopup(map, [lng, lat], row);
    });

    const marker = new window.maplibregl.Marker({
      element: el,
      anchor: "center",
    })
      .setLngLat([lng, lat])
      .addTo(map);

    tassiniMarkers.push(marker);
  }
}

export async function setTassiniPalaciosLayerVisible(map, visible) {
  isLayerVisible = Boolean(visible);
  if (!map) {
    return;
  }
  if (!isLayerVisible) {
    isIndexExpanded = false;
    selectedNoGeoNum = null;
    closeActiveTassiniPopup();
    clearTassiniMarkers();
    removeNoGeoPanel();
    return;
  }

  const { geoRows } = await loadTassiniPalaciosData();
  if (!isLayerVisible) {
    return;
  }
  renderTassiniMarkers(map, geoRows);
  renderNoGeoPanel(map);
}
