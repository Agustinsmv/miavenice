/**
 * Orquestador del radar de MiaVenice:
 * - Sincroniza slider de radio, geolocalización (con fallback a Rialto) y clic en el mapa
 * - Carga mareas (Punta della Salute) y alertas AVM / sciopero desde Supabase
 * - Renderiza resultados con distancia en metros y soporte ES / IT / EN
 */

import { MAP_DEFAULTS, RADAR_DEFAULTS } from "./config.js";
import { applyTranslations, getCurrentLang, t } from "./i18n.js";
import "./helpModal.js";
import { renderAppBadgeHtml, resolveIconKeyForItem } from "./icons.js";
import {
  buildBookingSearchUrl,
  buildGoogleMapsSearchUrl,
  buscarLugaresCercanos,
  buscarLugaresPorNombre,
  ensureAirbnbReviewsLoaded,
  fetchAlertasSciopero,
  fetchLugaresMapaCompleto,
  fetchMareasTiempoReal,
  getExternalLinkLabel,
  normalizeExternalUrl,
} from "./supabase.js";
import {
  drawRadarOverlay,
  extractCoordinates,
  flyToPoint,
  getLocalizedNotaHistorica,
  getLocalizedWikipediaUrl,
  getConoscereVeneziaUrl,
  getPaoloMontiPhoto,
  getMap,
  renderFloodAlertZones,
  getMapZoom,
  highlightResultMarker,
  pulseResultMarker,
  initMap,
  onOriginDragEnd,
  onResultMarkerClick,
  onDirectionsRequest,
  onZoomChange,
  openResultPopupById,
  openVaporettoStopPopupById,
  recenterRialto,
  refreshRadarOverlayPopups,
  setMapStyle,
  toggle3DTilt,
  zoomOutToFullVenice,
} from "./map.js";
import { openWikiDrawer } from "./wikiDrawer.js";
import { setCanalesLayerVisible } from "./canalesLayer.js";
import { setBarriosLayerVisible } from "./barriosLayer.js";
import {
  clearWalkingRouteOnMap,
  drawRouteOnMap,
  evaluateRouteDryness,
  findRouteOptions,
} from "./walkRouter.js";
import { setPatereLayerVisible, refreshOpenPaterePopup } from "./patereLayer.js";
import { setAltarsLayerVisible, refreshOpenAltarPopup } from "./altarsLayer.js";
import {
  setTassiniPalaciosLayerVisible,
  refreshOpenTassiniPopup,
} from "./tassiniPalaciosLayer.js";

const DEFAULT_POINT = {
  lat: MAP_DEFAULTS.center[1],
  lon: MAP_DEFAULTS.center[0],
};

// Gráfico oficial de previsión de mareas CPSM (actualizar aquí si cambia la ruta)
const CPSM_CHART_URL =
  "https://www.comune.venezia.it/sites/default/files/publicCPSM2/previsioni/previsione.png";
const CPSM_PORTAL_URL = "https://www.comune.venezia.it/maree";

let activePoint = { ...DEFAULT_POINT };
let fixedLayerFilter = null;
const activeLayerFilters = new Set();
let isCanalesLayerActive = false;
let isBarriosLayerActive = false;
let isPatereLayerActive = false;
let isAltarsLayerActive = false;
let isTassiniPalaciosLayerActive = false;
let activePublicoFilter = null;
let lastResults = [];
let activeSearchTarget = null;
let activeFocusItem = null;
let activeSubtipoFilter = null;
let manualFullMap = false;
let lastFullMapActive = false;

const SUBLAYER_SPECS = {
  alojamiento: [
    { value: null, label: "Todos", icon: "alojamiento" },
    { value: "Hotel", label: "Hoteles", icon: "aloj_hotel" },
    { value: "Hostal", label: "Hostales", icon: "aloj_hostal" },
    { value: "Apartamento", label: "Apartamentos", icon: "aloj_apartamento" },
    { value: "B&B / Casa de huéspedes", label: "B&B / Huéspedes", icon: "aloj_bb" },
    { value: "Camping", label: "Camping", icon: "aloj_camping" },
  ],
  comercio_turismo: [
    { value: null, labelKey: "sublayer.all", icon: null },
    { value: "Supermercados", labelKey: "sublayer.Supermercados", icon: null },
    { value: "Alimentación", labelKey: "sublayer.Alimentacion", icon: null },
    { value: "Mercados", labelKey: "sublayer.Mercados", icon: null },
    { value: "Artesanía y cristal", labelKey: "sublayer.Artesania", icon: null },
    { value: "Tiendas y compras", labelKey: "sublayer.Tiendas", icon: null },
    { value: "Info turística", labelKey: "sublayer.InfoTuristica", icon: null },
    { value: "Servicios de barrio", labelKey: "sublayer.ServiciosBarrio", icon: null },
  ],
};

function getActiveSublayerMode() {
  if (fixedLayerFilter === "alojamiento" || activeLayerFilters.has("alojamiento")) {
    return "alojamiento";
  }
  if (activeLayerFilters.has("comercio_turismo")) {
    return "comercio_turismo";
  }
  return null;
}

function renderSublayerFilter() {
  const container = document.getElementById("sublayer-filter");
  if (!container) return;
  const mode = getActiveSublayerMode();
  if (!mode || !SUBLAYER_SPECS[mode]) {
    activeSubtipoFilter = null;
    container.innerHTML = "";
    container.hidden = true;
    return;
  }

  const specs = SUBLAYER_SPECS[mode];
  if (!specs.some((s) => s.value === activeSubtipoFilter)) {
    activeSubtipoFilter = null;
  }

  container.innerHTML = "";
  for (const spec of specs) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `sublayer-chip${activeSubtipoFilter === spec.value ? " is-active" : ""}`;
    if (spec.icon) {
      const iconWrap = document.createElement("span");
      iconWrap.className = "layer-chip-icon";
      iconWrap.innerHTML = renderAppBadgeHtml(spec.icon, { size: 16, radius: 4 });
      btn.appendChild(iconWrap);
    }
    const lbl = document.createElement("span");
    lbl.textContent = spec.labelKey ? t(spec.labelKey) : spec.label;
    btn.appendChild(lbl);

    btn.addEventListener("click", () => {
      activeSubtipoFilter = spec.value;
      renderSublayerFilter();
      runRadarSearch({
        lat: activePoint.lat,
        lon: activePoint.lon,
        radioMetros: getSliderRadius(),
        filtroCapas: getEffectiveCapas(),
        filtroPublico: getEffectivePublico(),
      });
    });
    container.appendChild(btn);
  }
  container.hidden = false;
}

function isFullMapActive() {
  if (manualFullMap) {
    return true;
  }
  return (activeLayerFilters.size > 0 || fixedLayerFilter === "alojamiento") && getMapZoom() < 15.5;
}

function syncFullMapButton() {
  const btn = document.getElementById("btn-full-map");
  if (!btn) {
    return;
  }
  const active = isFullMapActive();
  btn.classList.toggle("is-active", active);
  btn.setAttribute("aria-pressed", String(active));
}

const SAVED_ROUTES_KEY = "miavenice_saved_routes_v1";

function loadSavedRoutes() {
  try {
    const raw = window.localStorage?.getItem(SAVED_ROUTES_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    return Array.isArray(arr) ? arr : [];
  } catch {
    return [];
  }
}

function persistSavedRoutes(list) {
  try {
    window.localStorage?.setItem(SAVED_ROUTES_KEY, JSON.stringify(list.slice(0, 8)));
  } catch (err) {
    console.warn("[routes] No se pudo guardar en localStorage:", err?.message);
  }
}

function saveRouteEntry({ destName, item, options }) {
  if (!destName || !Array.isArray(options) || options.length === 0) return;
  const list = loadSavedRoutes().filter((r) => r.destName !== destName);
  list.unshift({
    id: String(Date.now()),
    destName,
    itemId: item?.id ?? null,
    options,
    savedAt: Date.now(),
  });
  persistSavedRoutes(list);
  renderSavedRoutesUI();
}

function renderSavedRoutesUI() {
  const btn = document.getElementById("btn-saved-routes");
  const menu = document.getElementById("saved-routes-menu");
  if (!btn || !menu) return;
  const list = loadSavedRoutes();
  if (list.length === 0) {
    btn.hidden = true;
    menu.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    return;
  }
  btn.hidden = false;
  btn.textContent = `${t("route.saved")} (${list.length})`;
  menu.innerHTML = "";
  for (const entry of list) {
    const row = document.createElement("div");
    row.className = "saved-route-row";

    const loadBtn = document.createElement("button");
    loadBtn.type = "button";
    loadBtn.className = "saved-route-load";
    const bestMin = entry.options?.[0]?.minutes;
    loadBtn.textContent = bestMin
      ? `${entry.destName} (~${bestMin} min)`
      : entry.destName;
    loadBtn.addEventListener("click", () => {
      menu.hidden = true;
      btn.setAttribute("aria-expanded", "false");
      displayRouteOptions(entry.destName, entry.options, { id: entry.itemId });
    });
    row.appendChild(loadBtn);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "saved-route-del";
    delBtn.textContent = "×";
    delBtn.title = "Eliminar";
    delBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const next = loadSavedRoutes().filter((r) => r.id !== entry.id);
      persistSavedRoutes(next);
      renderSavedRoutesUI();
    });
    row.appendChild(delBtn);
    menu.appendChild(row);
  }
}

function displayRouteOptions(destName, opts, item = null) {
  const banner = document.getElementById("walk-route-banner");
  const textEl = document.getElementById("walk-route-text");
  const optionsEl = document.getElementById("walk-route-options");
  const reopenBtn = document.getElementById("walk-route-reopen");

  const isMobileList =
    window.matchMedia("(max-width: 768px)").matches &&
    document.querySelector(".app-layout")?.classList.contains("mobile-view-list");
  if (isMobileList) {
    setMobileViewTab("mapa");
  }
  if (reopenBtn) reopenBtn.hidden = true;

  const selectOption = (opt) => {
    const draw = () => {
      if (opt.mode === "vaporetto") {
        drawRouteOnMap(
          getMap(),
          {
            walkCoordsList: opt.walkCoordsList,
            waterCoordsList: opt.waterCoordsList,
            waterStops: opt.waterStops || [],
          },
          {
            fitBounds: true,
            onStopClick: (s) => openVaporettoStopPopupById(s.stop_id, s),
          }
        );
      } else {
        drawRouteOnMap(
          getMap(),
          { walkCoordsList: [opt.coords], waterCoordsList: [], waterStops: [] },
          { fitBounds: true }
        );
      }
    };
    if (isMobileList) {
      setTimeout(draw, 80);
    } else {
      draw();
    }
    if (textEl) {
      let baseText = "";
      if (opt.mode === "vaporetto") {
        const legsText = opt.legs
          .map((l) => {
            const stopsSeq = Array.isArray(l.stops) && l.stops.length > 0
              ? l.stops.map((s) => s.stop_name).join(" → ")
              : `${l.fromStop.stop_name} → ${l.toStop.stop_name}`;
            return `Vaporetto L${l.routeShortName}: ${stopsSeq}`;
          })
          .join(" · ");
        baseText = `${destName} · ~${opt.minutes} min · ${t("route.walkShort")} ${opt.walkToDist} m → ${legsText} → ${t("route.walkShort")} ${opt.walkFromDist} m`;
      } else {
        baseText = `${destName} · ${opt.distanceMeters} m · ~${opt.minutes} min · ${opt.bridges} ${t("route.bridges")}`;
      }
      textEl.textContent = baseText;

      if (Number.isFinite(lastLiveTideCm)) {
        const walkList = opt.mode === "vaporetto" ? opt.walkCoordsList : [opt.coords];
        evaluateRouteDryness(walkList, lastLiveTideCm).then((dryInfo) => {
          if (!dryInfo || textEl.textContent !== baseText) return;
          if (dryInfo.status === "flood") {
            textEl.textContent = `${baseText} · ${t("route.tideFlood")} (+${dryInfo.minCotaCm} cm)`;
          } else if (dryInfo.status === "warn") {
            textEl.textContent = `${baseText} · ${t("route.tideWarn")} (+${dryInfo.minCotaCm} cm)`;
          } else if (lastLiveTideCm >= 70) {
            textEl.textContent = `${baseText} · ${t("route.tideDry")} (+${dryInfo.minCotaCm} cm)`;
          }
        });
      }
    }
  };

  if (optionsEl) {
    optionsEl.innerHTML = "";
    if (opts.length > 1) {
      opts.forEach((opt, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `walk-route-opt-btn${idx === 0 ? " is-active" : ""}`;
        if (opt.mode === "vaporetto") {
          const lineTag = opt.legs.map((l) => `L${l.routeShortName}`).join("+");
          btn.textContent = `Vaporetto ${lineTag} · ~${opt.minutes} min`;
        } else {
          btn.textContent = `${t("route.walkShort")} · ~${opt.minutes} min (${opt.distanceMeters} m)`;
        }
        btn.addEventListener("click", () => {
          optionsEl.querySelectorAll(".walk-route-opt-btn").forEach((b) => {
            b.classList.remove("is-active");
          });
          btn.classList.add("is-active");
          selectOption(opt);
        });
        optionsEl.appendChild(btn);
      });
      optionsEl.hidden = false;
    } else {
      optionsEl.hidden = true;
    }
  }

  selectOption(opts[0]);
  if (banner) {
    banner.hidden = false;
  }
}

async function navigateWalkingToPlace(item, coords) {
  if (!coords) return;
  const banner = document.getElementById("walk-route-banner");
  const textEl = document.getElementById("walk-route-text");
  const optionsEl = document.getElementById("walk-route-options");
  const reopenBtn = document.getElementById("walk-route-reopen");
  const destName = item?.nombre || item?.name || "Destino";

  const isMobileList =
    window.matchMedia("(max-width: 768px)").matches &&
    document.querySelector(".app-layout")?.classList.contains("mobile-view-list");
  if (isMobileList) {
    setMobileViewTab("mapa");
  }

  if (reopenBtn) reopenBtn.hidden = true;
  if (optionsEl) {
    optionsEl.innerHTML = "";
    optionsEl.hidden = true;
  }
  if (banner && textEl) {
    textEl.textContent = `${destName}: ${t("route.loading")}`;
    banner.hidden = false;
  }

  try {
    const result = await findRouteOptions({
      fromLat: activePoint.lat,
      fromLon: activePoint.lon,
      toLat: coords.lat,
      toLon: coords.lon,
    });
    if (!result.ok || result.options.length === 0) {
      clearWalkingRouteOnMap(getMap());
      if (banner && textEl) {
        textEl.textContent =
          result.reason === "out_of_bounds"
            ? `${destName}: ${t("route.outOfBounds")}`
            : `${destName}: ${t("route.noWalk")}`;
        banner.hidden = false;
      }
      return;
    }

    if (item?.id !== undefined && item?.id !== null) {
      activeFocusItem = item;
      highlightResultCard(item.id, { scroll: false });
      pulseResultMarker(item.id);
    }

    saveRouteEntry({ destName, item, options: result.options });
    displayRouteOptions(destName, result.options, item);
  } catch (err) {
    console.warn("[walkRouter] Error calculando ruta:", err);
    if (banner && textEl) {
      textEl.textContent = `${destName}: ${t("route.noWalk")}`;
      banner.hidden = false;
    }
  }
}

function normalizeSearchText(str) {
  return String(str || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function approxMetersBetween(lat1, lon1, lat2, lon2) {
  const dLat = (lat2 - lat1) * 111320;
  const dLon = (lon2 - lon1) * 111320 * Math.cos((lat1 * Math.PI) / 180);
  return Math.hypot(dLat, dLon);
}

function findMatchingSearchedPlace(candidates = [], target = null) {
  if (!target || !Array.isArray(candidates) || candidates.length === 0) {
    return null;
  }
  const targetNorm = normalizeSearchText(target.name);
  let best = null;
  let bestScore = -Infinity;

  for (const item of candidates) {
    const coords = extractCoordinates(item);
    if (!coords) continue;
    const dist = approxMetersBetween(target.lat, target.lon, coords.lat, coords.lon);
    if (dist > 75) continue;

    const itemNameNorm = normalizeSearchText(item.nombre || item.name || item.stop_name);
    let score = -dist;
    if (targetNorm && itemNameNorm) {
      if (itemNameNorm === targetNorm) {
        score += 500;
      } else if (
        itemNameNorm.includes(targetNorm) ||
        targetNorm.includes(itemNameNorm)
      ) {
        score += 250;
      }
    }
    if (score > bestScore) {
      bestScore = score;
      best = item;
    }
  }
  return best;
}

function getEffectiveCapas() {
  if (fixedLayerFilter) {
    return [fixedLayerFilter];
  }
  return activeLayerFilters.size > 0 ? Array.from(activeLayerFilters) : null;
}

function getEffectivePublico() {
  if (fixedLayerFilter === "alojamiento" || activeLayerFilters.has("alojamiento")) {
    return null;
  }
  return activePublicoFilter;
}
let lastTidesData = [];
let lastLiveTideCm = null;
let lastAlertsData = [];
let lastModalTrigger = null;
const sourceState = {
  tide: null,
  alerts: null,
  radar: null,
};

function updateDataModeBadge(block, isDemo) {
  sourceState[block] = Boolean(isDemo);
  const badge = document.getElementById("data-mode-badge");
  if (!badge) {
    return;
  }

  const demoBlocks = Object.entries(sourceState)
    .filter(([, demo]) => demo === true)
    .map(([name]) => name);

  if (demoBlocks.length === 0) {
    badge.hidden = true;
    badge.removeAttribute("title");
  } else {
    badge.hidden = false;
    badge.title = `Fallback demo en: ${demoBlocks.join(", ")}`;
  }
}

function decodeHtmlEntities(text) {
  if (typeof text !== "string" || !text.includes("&")) {
    return text;
  }
  const textarea = document.createElement("textarea");
  textarea.innerHTML = text;
  return textarea.value;
}

function formatDateTime(raw, { veniceLocalText = false } = {}) {
  if (!raw) {
    return "";
  }
  const str = String(raw).trim();
  const localeMap = { es: "es-ES", it: "it-IT", en: "en-GB" };
  const locale = localeMap[getCurrentLang()] || "es-ES";

  // El feed de mareas CPSM entrega "YYYY-MM-DD HH:MM:SS" en hora solar/CET de Venecia (UTC+1)
  let dateObj;
  if (veniceLocalText && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?$/.test(str)) {
    const isoCpsm = `${str.replace(" ", "T")}+01:00`;
    dateObj = new Date(isoCpsm);
  } else {
    dateObj = new Date(str);
  }

  if (Number.isNaN(dateObj.getTime())) {
    return veniceLocalText ? `${str} (CET)` : str;
  }

  const options = {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  };
  if (veniceLocalText) {
    options.timeZone = "Europe/Rome";
  }
  return new Intl.DateTimeFormat(locale, options).format(dateObj);
}

/**
 * Carga y pinta la lectura de marea de Punta della Salute.
 */
export async function loadTideStatus() {
  const valueEl = document.getElementById("tide-value");
  const metaEl = document.getElementById("tide-meta");
  const timeEl = document.getElementById("tide-time");
  const linkEl = document.getElementById("tide-link");
  if (!valueEl) {
    return;
  }

  const { data, isDemo } = await fetchMareasTiempoReal(15);
  updateDataModeBadge("tide", isDemo);
  lastTidesData = Array.isArray(data) ? data : [];

  const latest =
    lastTidesData.find((r) =>
      String(r.estacion || r.stazione || "").toLowerCase().includes("salute")
    ) ||
    lastTidesData[0] ||
    null;
  if (!latest) {
    valueEl.textContent = "-- cm";
    if (timeEl) timeEl.textContent = "";
    return;
  }

  const rawLevel = latest.nivel_cm ?? latest.valore ?? latest.altura_cm;
  const numLevel = Number(rawLevel);
  lastLiveTideCm = Number.isFinite(numLevel) ? numLevel : null;
  const tideCard = document.getElementById("tide-status");
  if (tideCard) {
    tideCard.classList.remove("is-tide-warn", "is-tide-high", "is-tide-extreme");
  }

  if (Number.isFinite(numLevel)) {
    const rounded = Math.round(numLevel);
    const sign = rounded > 0 ? "+" : "";
    valueEl.textContent = `${sign}${rounded} cm`;
    if (tideCard) {
      if (rounded >= 140) tideCard.classList.add("is-tide-extreme");
      else if (rounded >= 110) tideCard.classList.add("is-tide-high");
      else if (rounded >= 80) tideCard.classList.add("is-tide-warn");
    }
  } else {
    valueEl.textContent = "-- cm";
  }

  const floodSummary = Number.isFinite(numLevel)
    ? await renderFloodAlertZones(numLevel)
    : { affected: 0, borderline: 0 };

  if (metaEl) {
    const station = latest.estacion || latest.stazione || t("status.tideStation");
    let metaText = latest.tendencia ? `${station} · ${latest.tendencia}` : station;
    if (Number.isFinite(numLevel) && numLevel >= 80 && (floodSummary.affected > 0 || floodSummary.borderline > 0)) {
      metaText += ` · ⚠ ${floodSummary.affected} ${t("lodging.affectedZones")}`;
    }
    metaEl.textContent = metaText;
  }

  if (timeEl) {
    const readingText = formatDateTime(latest.fecha_lectura, { veniceLocalText: true });
    const syncText = formatDateTime(latest.sincronizado_utc || latest.fecha_hora);
    const parts = [];
    if (readingText) parts.push(`${t("status.tideReading")}: ${readingText}`);
    if (syncText) parts.push(`${t("status.synced")}: ${syncText}`);
    timeEl.textContent = parts.join("\n");
    timeEl.style.whiteSpace = "pre-line";
  }

  if (linkEl) {
    linkEl.href = latest.url || "https://www.comune.venezia.it/maree";
  }
}

/**
 * Carga y pinta el estado de alertas AVM / sciopero.
 */
export async function loadAlertsStatus() {
  const cardEl = document.getElementById("sciopero-status");
  const valueEl = document.getElementById("sciopero-value");
  const metaEl = document.getElementById("sciopero-meta");
  const timeEl = document.getElementById("sciopero-time");
  const linkEl = document.getElementById("sciopero-link");
  if (!valueEl) {
    return;
  }

  const { data, isDemo } = await fetchAlertasSciopero(10);
  updateDataModeBadge("alerts", isDemo);
  lastAlertsData = Array.isArray(data) ? data : [];

  const activeAlert = lastAlertsData.length > 0
    ? lastAlertsData.find(
        (a) =>
          a.activa === true ||
          a.estado === "alerta" ||
          String(a.tipo_alerta || "").toUpperCase().includes("SCIOPERO")
      ) || lastAlertsData[0]
    : null;

  if (!activeAlert) {
    valueEl.textContent = t("status.normal");
    cardEl?.classList.remove("has-alert");
    if (metaEl) metaEl.textContent = "";
    if (timeEl) timeEl.textContent = "";
    if (linkEl) linkEl.href = "https://actv.avmspa.it/it";
    return;
  }

  const tipo = String(activeAlert.tipo_alerta || "").toUpperCase();
  const hasStrike =
    activeAlert.activa === true ||
    activeAlert.estado === "alerta" ||
    tipo.includes("SCIOPERO") ||
    tipo.includes("AVVISO");

  cardEl?.classList.toggle("has-alert", hasStrike);
  valueEl.textContent = decodeHtmlEntities(
    activeAlert.titulo || activeAlert.estado || t("status.normal")
  );
  if (metaEl) {
    metaEl.textContent = decodeHtmlEntities(
      activeAlert.detalle || activeAlert.descripcion || activeAlert.tipo_alerta || ""
    );
  }
  if (timeEl) {
    const detectedText = formatDateTime(activeAlert.detectado_utc || activeAlert.created_at);
    timeEl.textContent = detectedText ? `${t("status.detected")}: ${detectedText}` : "";
  }
  if (linkEl) {
    linkEl.href = activeAlert.url || "https://actv.avmspa.it/it";
  }
}

/**
 * Resalta la tarjeta seleccionada en la lista lateral y opcionalmente hace scroll hacia ella.
 */
export function highlightResultCard(id, { scroll = true } = {}) {
  const listElement = document.getElementById("radar-results");
  if (!listElement || id === undefined || id === null) {
    return;
  }

  listElement.querySelectorAll(".results-item.is-selected").forEach((el) => {
    el.classList.remove("is-selected");
  });

  const target = Array.from(listElement.querySelectorAll(".results-item")).find(
    (el) => el.dataset.resultId === String(id)
  );
  if (!target) {
    return;
  }

  target.classList.add("is-selected");
  if (scroll) {
    target.scrollIntoView({ behavior: "smooth", block: "center" });
  }
}

/**
 * Renderiza la lista lateral de resultados con distancia en metros.
 */
export function renderRadarResults(
  items = [],
  listElement = document.getElementById("radar-results")
) {
  const totalItems = Array.isArray(items) ? items.length : 0;
  const countEl = document.getElementById("radar-count");
  if (countEl) {
    countEl.textContent = String(totalItems);
  }
  updateMobileTabCount(totalItems);

  if (!listElement) {
    return;
  }

  listElement.innerHTML = "";

  if (!Array.isArray(items) || items.length === 0) {
    const empty = document.createElement("li");
    empty.className = "results-empty";
    empty.textContent = t("radar.empty");
    listElement.appendChild(empty);
    return;
  }

  const LIST_PAGE_SIZE = 100;
  let renderedCount = 0;

  const renderBatch = (start, end) => {
    const slice = items.slice(start, end);
    for (const item of slice) {
    const li = document.createElement("li");
    li.className = "results-item";
    if (item.id !== undefined && item.id !== null) {
      li.dataset.resultId = String(item.id);
    }

    const formatCapaLabel = (raw) => {
      if (!raw) return "";
      const text = String(raw).trim();
      const key = `layers.${text}`;
      const translated = t(key);
      if (translated && translated !== key) {
        return translated;
      }
      if (text.includes("_")) {
        return text
          .replace(/_/g, " ")
          .replace(/\b\w/g, (c) => c.toUpperCase());
      }
      return text;
    };

    const name = item.nombre || item.name || item.stop_name || "Lugar";
    const rawCat = item.categoria || item.category || "";
    const category = rawCat
      ? formatCapaLabel(rawCat)
      : [
          item.subtipo && item.subtipo !== "No disponible" ? item.subtipo : null,
          formatCapaLabel(item.capa),
          item.sestiere_oficial,
        ]
          .filter(Boolean)
          .join(" · ");
    const distance =
      typeof item.distancia_metros === "number"
        ? `${Math.round(item.distancia_metros)} m`
        : "";

    const mainRow = document.createElement("div");
    mainRow.className = "results-item-main";

    const badgeWrap = document.createElement("span");
    badgeWrap.className = "results-item-badge";
    badgeWrap.innerHTML = renderAppBadgeHtml(resolveIconKeyForItem(item), { size: 28, radius: 8 });
    mainRow.appendChild(badgeWrap);

    const contentCol = document.createElement("div");
    contentCol.className = "results-item-content";

    const topRow = document.createElement("div");
    topRow.className = "results-item-top";

    const titleEl = document.createElement("strong");
    titleEl.textContent = name;
    topRow.appendChild(titleEl);

    if (distance) {
      const distEl = document.createElement("span");
      distEl.className = "results-item-distance";
      distEl.textContent = distance;
      topRow.appendChild(distEl);
    }

    contentCol.appendChild(topRow);

    if (category) {
      const catEl = document.createElement("div");
      catEl.className = "results-item-cat";
      catEl.textContent = category;
      contentCol.appendChild(catEl);
    }

    const notesText = getLocalizedNotaHistorica(item);
    if (notesText) {
      const notesEl = document.createElement("p");
      notesEl.className = "results-item-notes";
      notesEl.textContent = notesText;
      contentCol.appendChild(notesEl);
    }

    const coords = extractCoordinates(item);
    const focusOnPlace = () => {
      activeSearchTarget = null;
      activeFocusItem = item;
      highlightResultCard(item.id, { scroll: false });
      highlightResultMarker(item.id);
      pulseResultMarker(item.id);
      const isMobileList =
        window.matchMedia("(max-width: 768px)").matches &&
        document.querySelector(".app-layout")?.classList.contains("mobile-view-list");

      if (isMobileList) {
        setMobileViewTab("mapa");
        setTimeout(() => {
          if (coords) {
            flyToPoint(coords.lon, coords.lat, MAP_DEFAULTS.zoom);
          }
          openResultPopupById(item.id);
        }, 80);
      } else {
        if (coords) {
          flyToPoint(coords.lon, coords.lat, MAP_DEFAULTS.zoom);
        }
        openResultPopupById(item.id);
      }
    };

    const wikiUrl = getLocalizedWikipediaUrl(item);
    const paoloPhoto = !wikiUrl ? getPaoloMontiPhoto(item) : null;
    if (paoloPhoto) {
      const imgEl = document.createElement("img");
      imgEl.className = "map-popup-thumb";
      imgEl.style.maxHeight = "110px";
      imgEl.style.marginTop = "6px";
      imgEl.src = paoloPhoto.thumbUrl;
      imgEl.alt = name;
      imgEl.loading = "lazy";
      contentCol.appendChild(imgEl);
    }

    const actionsRow = document.createElement("div");
    actionsRow.className = "results-item-actions";

    const mapBtn = document.createElement("button");
    mapBtn.type = "button";
    mapBtn.className = "results-item-btn results-item-btn--primary";
    mapBtn.textContent = t("radar.viewOnMap");
    mapBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      focusOnPlace();
    });
    actionsRow.appendChild(mapBtn);

    if (coords) {
      const dirBtn = document.createElement("button");
      dirBtn.type = "button";
      dirBtn.className = "results-item-btn results-item-btn--route";
      dirBtn.textContent = t("route.directions");
      dirBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        navigateWalkingToPlace(item, coords);
      });
      actionsRow.appendChild(dirBtn);
    }

    const officialUrl = normalizeExternalUrl(item.enlace_reserva);
    if (officialUrl) {
      const linkEl = document.createElement("a");
      linkEl.className = "results-item-btn";
      linkEl.href = officialUrl;
      linkEl.target = "_blank";
      linkEl.rel = "noopener noreferrer";
      linkEl.textContent = getExternalLinkLabel(officialUrl, "Web oficial ↗", t("lodging.reviews"));
      linkEl.addEventListener("click", (ev) => {
        ev.stopPropagation();
      });
      actionsRow.appendChild(linkEl);
    }

    if (item?.capa === "alojamiento") {
      const bookingUrl = buildBookingSearchUrl(item);
      if (bookingUrl) {
        const bEl = document.createElement("a");
        bEl.className = "results-item-btn";
        bEl.href = bookingUrl;
        bEl.target = "_blank";
        bEl.rel = "noopener noreferrer";
        bEl.textContent = "Booking ↗";
        bEl.addEventListener("click", (ev) => ev.stopPropagation());
        actionsRow.appendChild(bEl);
      }
      const googleUrl = buildGoogleMapsSearchUrl(item);
      if (googleUrl) {
        const gEl = document.createElement("a");
        gEl.className = "results-item-btn";
        gEl.href = googleUrl;
        gEl.target = "_blank";
        gEl.rel = "noopener noreferrer";
        gEl.textContent = "Google ↗";
        gEl.addEventListener("click", (ev) => ev.stopPropagation());
        actionsRow.appendChild(gEl);
      }
    }

    if (wikiUrl) {
      const wikiEl = document.createElement("a");
      wikiEl.className = "results-item-btn results-item-btn--wiki";
      wikiEl.href = wikiUrl;
      wikiEl.target = "_blank";
      wikiEl.rel = "noopener noreferrer";
      wikiEl.textContent = "Wikipedia ↗";
      wikiEl.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        openWikiDrawer(item);
      });
      actionsRow.appendChild(wikiEl);
    }

    const conoscereUrl = getConoscereVeneziaUrl(item);
    if (conoscereUrl) {
      const cvEl = document.createElement("a");
      cvEl.className = "results-item-btn";
      cvEl.href = conoscereUrl;
      cvEl.target = "_blank";
      cvEl.rel = "noopener noreferrer";
      cvEl.textContent = "Conoscere Venezia ↗";
      cvEl.addEventListener("click", (ev) => {
        ev.stopPropagation();
      });
      actionsRow.appendChild(cvEl);
    }

    if (paoloPhoto) {
      if (paoloPhoto.commonsUrl) {
        const creditLink = document.createElement("a");
        creditLink.className = "results-item-btn";
        creditLink.href = paoloPhoto.commonsUrl;
        creditLink.target = "_blank";
        creditLink.rel = "noopener noreferrer";
        creditLink.textContent = `Foto: ${paoloPhoto.atribucion} ↗`;
        creditLink.addEventListener("click", (ev) => {
          ev.stopPropagation();
        });
        actionsRow.appendChild(creditLink);
      } else {
        const creditSpan = document.createElement("span");
        creditSpan.className = "results-item-meta";
        creditSpan.textContent = `Foto: ${paoloPhoto.atribucion}`;
        actionsRow.appendChild(creditSpan);
      }
    }

    const phoneVal = String(item.telefono || "").trim();
    if (phoneVal) {
      const telEl = document.createElement("a");
      telEl.className = "results-item-btn";
      telEl.href = `tel:${phoneVal.replace(/\s+/g, "")}`;
      telEl.textContent = `Tel: ${phoneVal}`;
      telEl.addEventListener("click", (ev) => ev.stopPropagation());
      actionsRow.appendChild(telEl);
    }

    const emailVal = String(item.email || "").trim();
    if (emailVal) {
      const mailEl = document.createElement("a");
      mailEl.className = "results-item-btn";
      mailEl.href = `mailto:${emailVal}`;
      mailEl.textContent = emailVal;
      mailEl.addEventListener("click", (ev) => ev.stopPropagation());
      actionsRow.appendChild(mailEl);
    }

    contentCol.appendChild(actionsRow);

    mainRow.appendChild(contentCol);
    li.appendChild(mainRow);

    li.addEventListener("mouseenter", () => {
      highlightResultMarker(item.id);
    });
    li.addEventListener("click", focusOnPlace);

    listElement.appendChild(li);
    }
  };

  const appendLoadMore = () => {
    const existing = listElement.querySelector(".results-load-more");
    if (existing) existing.remove();
    if (renderedCount >= items.length) return;
    const moreLi = document.createElement("li");
    moreLi.className = "results-load-more";
    const moreBtn = document.createElement("button");
    moreBtn.type = "button";
    moreBtn.className = "btn-secondary";
    moreBtn.style.width = "100%";
    const rem = items.length - renderedCount;
    moreBtn.textContent = `+ ${Math.min(LIST_PAGE_SIZE, rem)} (${rem})`;
    moreBtn.addEventListener("click", () => {
      const nextEnd = Math.min(items.length, renderedCount + LIST_PAGE_SIZE);
      renderBatch(renderedCount, nextEnd);
      renderedCount = nextEnd;
      appendLoadMore();
    });
    moreLi.appendChild(moreBtn);
    listElement.appendChild(moreLi);
  };

  renderedCount = Math.min(items.length, LIST_PAGE_SIZE);
  renderBatch(0, renderedCount);
  appendLoadMore();
}

function resolveCapasForQuery(filtroCapas) {
  if (!Array.isArray(filtroCapas) || !filtroCapas.includes("museos")) {
    return filtroCapas;
  }
  const set = new Set(filtroCapas.filter((c) => c !== "museos"));
  set.add("patrimonio");
  return Array.from(set);
}

function postFilterMuseumRows(rows, filtroCapas) {
  if (!Array.isArray(rows)) return [];
  const wantsMuseos = Array.isArray(filtroCapas) && filtroCapas.includes("museos");
  const wantsPatrimonio = Array.isArray(filtroCapas) && filtroCapas.includes("patrimonio");
  return rows
    .filter((r) => {
      if (!wantsMuseos || wantsPatrimonio) return true;
      if (r.capa !== "patrimonio") return true;
      return String(r.subtipo || "").toLowerCase().includes("museo");
    })
    .map((r) => {
      if (r.capa === "patrimonio" && String(r.subtipo || "").toLowerCase().includes("museo")) {
        return wantsMuseos || !Array.isArray(filtroCapas) ? { ...r, capa: "museos" } : r;
      }
      return r;
    });
}

/**
 * Ejecuta el radar alrededor de (lat, lon) y actualiza lista + capa de mapa.
 */
export async function runRadarSearch({
  lat = activePoint.lat,
  lon = activePoint.lon,
  radioMetros = RADAR_DEFAULTS.radiusMeters,
  filtroCapas = getEffectiveCapas(),
  filtroPublico = getEffectivePublico(),
  centerOnMatchedSearch = false,
} = {}) {
  activePoint = { lat, lon };
  const listElement = document.getElementById("radar-results");
  if (listElement) {
    listElement.innerHTML = `<li class="results-empty">${t("radar.loading")}</li>`;
  }

  try {
    const fullMap = isFullMapActive();
    lastFullMapActive = fullMap;
    syncFullMapButton();

    if (!Array.isArray(filtroCapas) || filtroCapas.includes("alojamiento")) {
      await ensureAirbnbReviewsLoaded();
    }

    const queryCapas = resolveCapasForQuery(filtroCapas);
    const { data, isDemo } = fullMap
      ? await fetchLugaresMapaCompleto({
          capas: queryCapas,
          subtipo: activeSubtipoFilter,
          publico: filtroPublico,
          lat,
          lon,
        })
      : await buscarLugaresCercanos({
          lat,
          lon,
          radioMetros,
          filtroCapas: queryCapas,
          filtroPublico,
        });
    updateDataModeBadge("radar", isDemo);
    const rawRows = postFilterMuseumRows(Array.isArray(data) ? data : [], filtroCapas);
    lastResults =
      !fullMap && activeSubtipoFilter
        ? rawRows.filter((r) => String(r.subtipo || "") === activeSubtipoFilter)
        : rawRows;
    renderRadarResults(lastResults, listElement);

    let pinnedPlace = null;
    let pulsingId = null;
    let pulseOrigin = false;

    if (activeSearchTarget) {
      let matched = findMatchingSearchedPlace(lastResults, activeSearchTarget);
      if (!matched) {
        const unfiltered = await buscarLugaresCercanos({
          lat: activeSearchTarget.lat,
          lon: activeSearchTarget.lon,
          radioMetros: 120,
          filtroCapas: null,
          filtroPublico: null,
        });
        matched = findMatchingSearchedPlace(
          Array.isArray(unfiltered?.data) ? unfiltered.data : [],
          activeSearchTarget
        );
      }
      if (matched) {
        activeSearchTarget.matchedItem = matched;
        pinnedPlace = matched;
        pulsingId = matched.id ?? null;
        if (centerOnMatchedSearch) {
          const mCoords = extractCoordinates(matched);
          if (mCoords) {
            flyToPoint(mCoords.lon, mCoords.lat, MAP_DEFAULTS.zoom);
          }
        }
        if (pulsingId !== null) {
          highlightResultCard(pulsingId, { scroll: centerOnMatchedSearch });
        }
      } else {
        pulseOrigin = true;
      }
    } else if (activeFocusItem) {
      pinnedPlace = activeFocusItem;
      pulsingId = activeFocusItem.id ?? null;
    }

    drawRadarOverlay({
      lat,
      lon,
      radiusMeters: radioMetros,
      places: lastResults,
      pinnedPlace,
      pulsingId,
      showRadiusCircle: !fullMap,
      pulseOrigin,
    });
    return lastResults;
  } catch (error) {
    console.warn("[radar] Error al consultar lugares cercanos:", error);
    if (listElement) {
      listElement.innerHTML = `<li class="results-empty">${t("radar.error")}</li>`;
    }
    return [];
  }
}

function getSliderRadius() {
  const slider = document.getElementById("radar-radius");
  return Number(slider?.value ?? RADAR_DEFAULTS.radiusMeters);
}

function bindLanguageSwitcher() {
  document.querySelectorAll(".lang-btn[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const lang = btn.getAttribute("data-lang");
      applyTranslations(lang);
      loadTideStatus();
      loadAlertsStatus();
      renderRadarResults(lastResults);
      refreshRadarOverlayPopups();
      refreshOpenPaterePopup();
      refreshOpenAltarPopup();
      refreshOpenTassiniPopup();
    });
  });
}

function bindMapToolbar() {
  const styleButtons = document.querySelectorAll("[data-map-style]");
  styleButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const styleKey = btn.getAttribute("data-map-style");
      setMapStyle(styleKey);
      styleButtons.forEach((b) =>
        b.classList.toggle("is-active", b === btn)
      );
    });
  });

  const fullMapBtn = document.getElementById("btn-full-map");
  fullMapBtn?.addEventListener("click", () => {
    manualFullMap = !manualFullMap;
    syncFullMapButton();
    if (manualFullMap && getMapZoom() >= 15.5) {
      zoomOutToFullVenice();
    } else if (!manualFullMap && getMapZoom() < 15.5) {
      recenterRialto();
    }
    runRadarSearch({
      lat: activePoint.lat,
      lon: activePoint.lon,
      radioMetros: getSliderRadius(),
    });
  });

  const recenterBtn = document.getElementById("btn-recenter-rialto");
  recenterBtn?.addEventListener("click", () => {
    manualFullMap = false;
    activeSearchTarget = null;
    activeFocusItem = null;
    recenterRialto();
    runRadarSearch({
      lat: DEFAULT_POINT.lat,
      lon: DEFAULT_POINT.lon,
      radioMetros: getSliderRadius(),
    });
  });

  const tiltBtn = document.getElementById("btn-toggle-3d");
  tiltBtn?.addEventListener("click", () => {
    const active = toggle3DTilt();
    tiltBtn.classList.toggle("is-active", active);
    tiltBtn.setAttribute("aria-pressed", String(active));
  });
}

function isInsideVeniceLagoon(lat, lon) {
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lon) &&
    lat >= 45.18 &&
    lat <= 45.60 &&
    lon >= 12.15 &&
    lon <= 12.60
  );
}

function showGeoOutsideBanner() {
  const banner = document.getElementById("geo-outside-banner");
  if (banner) banner.hidden = false;
}

function hideGeoOutsideBanner() {
  const banner = document.getElementById("geo-outside-banner");
  if (banner) banner.hidden = true;
}

function bindGeoOutsideBanner() {
  const rialtoBtn = document.getElementById("geo-rialto-btn");
  const pickBtn = document.getElementById("geo-pick-btn");

  rialtoBtn?.addEventListener("click", () => {
    try {
      sessionStorage.setItem("mv_geo_prompt_done", "1");
    } catch {}
    hideGeoOutsideBanner();
    recenterRialto();
    runRadarSearch({ ...DEFAULT_POINT, radioMetros: getSliderRadius() });
  });

  pickBtn?.addEventListener("click", () => {
    try {
      sessionStorage.setItem("mv_geo_prompt_done", "1");
    } catch {}
    const map = getMap();
    if (!map) return;
    hideGeoOutsideBanner();
    map.getCanvas().style.cursor = "crosshair";
    map.once("click", (e) => {
      map.getCanvas().style.cursor = "";
      const coords = { lat: e.lngLat.lat, lon: e.lngLat.lng };
      activeSearchTarget = null;
      activeFocusItem = null;
      flyToPoint(coords.lon, coords.lat, MAP_DEFAULTS.zoom);
      runRadarSearch({ ...coords, radioMetros: getSliderRadius() });
    });
  });
}

function checkInitialVeniceGeolocation() {
  try {
    if (sessionStorage.getItem("mv_geo_prompt_done") === "1") return;
  } catch {}
  if (!navigator.geolocation) {
    showGeoOutsideBanner();
    return;
  }
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude;
      const lon = pos.coords.longitude;
      if (isInsideVeniceLagoon(lat, lon)) {
        try {
          sessionStorage.setItem("mv_geo_prompt_done", "1");
        } catch {}
        hideGeoOutsideBanner();
        flyToPoint(lon, lat, MAP_DEFAULTS.zoom);
        runRadarSearch({ lat, lon, radioMetros: getSliderRadius() });
      } else {
        showGeoOutsideBanner();
      }
    },
    () => {
      showGeoOutsideBanner();
    },
    { timeout: 5000, maximumAge: 60000 }
  );
}

function bindRadarControls() {
  const slider = document.getElementById("radar-radius");
  const valueLabel = document.getElementById("radar-radius-value");
  const locateBtn = document.getElementById("radar-locate-btn");

  if (slider && valueLabel) {
    slider.min = String(RADAR_DEFAULTS.minMeters);
    slider.max = String(RADAR_DEFAULTS.maxMeters);
    slider.value = String(RADAR_DEFAULTS.radiusMeters);
    valueLabel.textContent = `${slider.value} m`;
    slider.addEventListener("input", () => {
      valueLabel.textContent = `${slider.value} m`;
      runRadarSearch({
        lat: activePoint.lat,
        lon: activePoint.lon,
        radioMetros: Number(slider.value),
      });
    });
  }

  if (locateBtn) {
    locateBtn.addEventListener("click", () => {
      activeSearchTarget = null;
      activeFocusItem = null;
      const radioMetros = getSliderRadius();
      if (!navigator.geolocation) {
        console.info(t("radar.geoFallback"));
        recenterRialto();
        runRadarSearch({ ...DEFAULT_POINT, radioMetros });
        return;
      }

      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const coords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
          if (isInsideVeniceLagoon(coords.lat, coords.lon)) {
            hideGeoOutsideBanner();
            flyToPoint(coords.lon, coords.lat, MAP_DEFAULTS.zoom);
            runRadarSearch({ ...coords, radioMetros });
          } else {
            recenterRialto();
            runRadarSearch({ ...DEFAULT_POINT, radioMetros });
            showGeoOutsideBanner();
          }
        },
        () => {
          console.info(t("radar.geoFallback"));
          recenterRialto();
          runRadarSearch({ ...DEFAULT_POINT, radioMetros });
          showGeoOutsideBanner();
        },
        { timeout: 6000 }
      );
    });
  }
}

let civiciCache = null;
let civiciPromise = null;

function ensureCiviciLoaded() {
  if (civiciCache) return Promise.resolve(civiciCache);
  if (civiciPromise) return civiciPromise;
  civiciPromise = fetch("./data/civici_venezia.json")
    .then((r) => (r.ok ? r.json() : {}))
    .then((data) => {
      civiciCache = data && typeof data === "object" ? data : {};
      return civiciCache;
    })
    .catch(() => {
      civiciCache = {};
      return civiciCache;
    });
  return civiciPromise;
}

async function searchCivici(query, limit = 6) {
  const raw = String(query || "").trim();
  const numMatch = raw.match(/\b(\d+[a-zA-Z]?)\b/);
  if (!numMatch) return [];
  const numQ = numMatch[1].toUpperCase();
  const textPart = raw
    .replace(numMatch[0], " ")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
  const terms = textPart.split(/\s+/).filter((w) => w.length >= 2);
  if (terms.length === 0) return [];

  const data = await ensureCiviciLoaded();
  const exact = [];
  const prefix = [];
  for (const [via, list] of Object.entries(data)) {
    const viaNorm = via
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
    if (!terms.every((t) => viaNorm.includes(t))) continue;
    for (const [civ, lat, lon] of list) {
      const cUpper = String(civ).toUpperCase();
      if (cUpper === numQ) {
        exact.push({ via, civ, lat, lon });
      } else if (cUpper.startsWith(numQ)) {
        prefix.push({ via, civ, lat, lon });
      }
      if (exact.length >= limit) break;
    }
    if (exact.length >= limit) break;
  }
  return [...exact, ...prefix].slice(0, limit);
}

function bindStreetSearch() {
  const input = document.getElementById("street-search-input");
  const resultsEl = document.getElementById("street-search-results");
  if (!input || !resultsEl) {
    return;
  }

  let debounceTimer = null;
  let activeController = null;

  const hideResults = () => {
    resultsEl.hidden = true;
    resultsEl.innerHTML = "";
  };

  const renderMessage = (msg) => {
    resultsEl.innerHTML = "";
    const li = document.createElement("li");
    li.className = "street-search-empty";
    li.textContent = msg;
    resultsEl.appendChild(li);
    resultsEl.hidden = false;
  };

  const queryNominatim = async (query) => {
    if (activeController) {
      activeController.abort();
    }
    activeController = new AbortController();
    renderMessage(t("search.searching"));

    const url =
      `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5` +
      `&viewbox=12.28,45.47,12.40,45.40&bounded=1&q=${encodeURIComponent(query)}`;

    try {
      const [dbSettled, civiciSettled, osmSettled] = await Promise.allSettled([
        buscarLugaresPorNombre(query, 6),
        searchCivici(query, 6),
        fetch(url, {
          signal: activeController.signal,
          headers: { Accept: "application/json" },
        }).then((r) => (r.ok ? r.json() : [])),
      ]);

      const dbItems =
        dbSettled.status === "fulfilled" && Array.isArray(dbSettled.value)
          ? dbSettled.value
          : [];
      const civiciItems =
        civiciSettled.status === "fulfilled" && Array.isArray(civiciSettled.value)
          ? civiciSettled.value
          : [];
      const osmItems =
        osmSettled.status === "fulfilled" && Array.isArray(osmSettled.value)
          ? osmSettled.value
          : [];

      if (dbItems.length === 0 && civiciItems.length === 0 && osmItems.length === 0) {
        renderMessage(t("search.empty"));
        return;
      }

      resultsEl.innerHTML = "";

      if (dbItems.length > 0) {
        const hdr = document.createElement("li");
        hdr.className = "street-search-section";
        hdr.textContent = "MiaVenice";
        resultsEl.appendChild(hdr);

        for (const item of dbItems) {
          const li = document.createElement("li");
          li.className = "street-search-item street-search-item--mv";
          const iconWrap = document.createElement("span");
          iconWrap.innerHTML = renderAppBadgeHtml(resolveIconKeyForItem(item), { size: 18, radius: 5 });
          li.appendChild(iconWrap);

          const textWrap = document.createElement("span");
          textWrap.className = "street-search-mv-text";
          const titleStrong = document.createElement("strong");
          titleStrong.textContent = item.nombre || "Lugar";
          textWrap.appendChild(titleStrong);
          const subLabel = [item.subtipo, item.sestiere_oficial].filter(Boolean).join(" · ");
          if (subLabel) {
            const subSmall = document.createElement("small");
            subSmall.textContent = ` ${subLabel}`;
            textWrap.appendChild(subSmall);
          }
          li.appendChild(textWrap);

          li.addEventListener("click", () => {
            const coords = extractCoordinates(item);
            input.value = item.nombre || "";
            hideResults();
            if (!coords) return;

            activeSearchTarget = null;
            activeFocusItem = item;
            const fullMap = isFullMapActive();
            drawRadarOverlay({
              lat: activePoint.lat,
              lon: activePoint.lon,
              radiusMeters: getSliderRadius(),
              places: lastResults,
              pinnedPlace: item,
              pulsingId: item.id ?? null,
              showRadiusCircle: !fullMap,
            });
            flyToPoint(coords.lon, coords.lat, MAP_DEFAULTS.zoom);
            openResultPopupById(item.id);
          });
          resultsEl.appendChild(li);
        }
      }

      if (civiciItems.length > 0) {
        const hdr = document.createElement("li");
        hdr.className = "street-search-section";
        hdr.textContent = "Civici / Portales";
        resultsEl.appendChild(hdr);

        for (const item of civiciItems) {
          const li = document.createElement("li");
          li.className = "street-search-item";
          li.textContent = `${item.via} · ${item.civ}`;
          li.addEventListener("click", () => {
            input.value = `${item.via} ${item.civ}`;
            hideResults();
            activeSearchTarget = null;
            activeFocusItem = null;
            flyToPoint(item.lon, item.lat, MAP_DEFAULTS.zoom);
            runRadarSearch({
              lat: item.lat,
              lon: item.lon,
              radioMetros: getSliderRadius(),
            });
          });
          resultsEl.appendChild(li);
        }
      }

      if (osmItems.length > 0) {
        const hdr = document.createElement("li");
        hdr.className = "street-search-section";
        hdr.textContent = "Calles / OpenStreetMap";
        resultsEl.appendChild(hdr);

        for (const item of osmItems) {
          const li = document.createElement("li");
          li.className = "street-search-item";
          li.textContent = item.display_name;
          li.addEventListener("click", () => {
            const lat = Number(item.lat);
            const lon = Number(item.lon);
            if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
              return;
            }
            const pickedName = item.name || item.display_name.split(",")[0];
            input.value = pickedName;
            hideResults();
            activeSearchTarget = {
              name: pickedName,
              lat,
              lon,
              matchedItem: null,
            };
            flyToPoint(lon, lat, MAP_DEFAULTS.zoom);
            runRadarSearch({
              lat,
              lon,
              radioMetros: getSliderRadius(),
              centerOnMatchedSearch: true,
            });
          });
          resultsEl.appendChild(li);
        }
      }

      resultsEl.hidden = false;
    } catch (error) {
      if (error.name !== "AbortError") {
        console.warn("[search] Error consultando buscador:", error.message);
        renderMessage(t("search.error"));
      }
    }
  };

  input.addEventListener("input", () => {
    const query = input.value.trim();
    clearTimeout(debounceTimer);
    if (query.length < 3) {
      hideResults();
      return;
    }
    debounceTimer = setTimeout(() => {
      queryNominatim(query);
    }, 350);
  });

  document.addEventListener("click", (event) => {
    if (!event.target.closest(".street-search")) {
      hideResults();
    }
  });
}

function closeDetailModal() {
  const modal = document.getElementById("detail-modal");
  if (!modal || modal.hidden) {
    return;
  }
  const bodyEl = document.getElementById("detail-modal-body");
  if (bodyEl) {
    bodyEl.querySelectorAll("img").forEach((img) => {
      img.onload = null;
      img.onerror = null;
      img.removeAttribute("src");
    });
    bodyEl.innerHTML = "";
  }
  const footerEl = document.getElementById("detail-modal-footer");
  if (footerEl) {
    footerEl.innerHTML = "";
  }
  modal.hidden = true;
  if (lastModalTrigger && typeof lastModalTrigger.focus === "function") {
    lastModalTrigger.focus();
  }
  lastModalTrigger = null;
}

function openDetailModal({ badge, title, bodyNodes = [], linkUrl, linkLabel }, triggerEl = null) {
  const modal = document.getElementById("detail-modal");
  const badgeEl = document.getElementById("detail-modal-badge");
  const titleEl = document.getElementById("detail-modal-title");
  const bodyEl = document.getElementById("detail-modal-body");
  const footerEl = document.getElementById("detail-modal-footer");
  if (!modal || !titleEl || !bodyEl || !footerEl) {
    return;
  }

  lastModalTrigger = triggerEl || document.activeElement;
  if (badgeEl) badgeEl.textContent = badge || "";
  titleEl.textContent = title || "";

  bodyEl.innerHTML = "";
  for (const node of bodyNodes) {
    bodyEl.appendChild(node);
  }

  footerEl.innerHTML = "";
  if (linkUrl) {
    const link = document.createElement("a");
    link.className = "detail-modal-link";
    link.href = linkUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = linkLabel || linkUrl;
    footerEl.appendChild(link);
  }

  modal.hidden = false;
  document.getElementById("detail-modal-close")?.focus();
}

function openTideModal(triggerEl) {
  const refStation =
    lastTidesData.find((r) =>
      String(r.estacion || r.stazione || "").toLowerCase().includes("salute")
    ) ||
    lastTidesData[0] ||
    null;

  const nodes = [];
  if (refStation) {
    const metaBox = document.createElement("div");
    metaBox.className = "detail-modal-meta";

    const levelNum = Number(refStation.nivel_cm ?? refStation.valore ?? refStation.altura_cm);
    const levelStr = Number.isFinite(levelNum)
      ? `${levelNum > 0 ? "+" : ""}${Math.round(levelNum)} cm`
      : "-- cm";
    const stationName = refStation.estacion || refStation.stazione || t("status.tideStation");
    const readingText = formatDateTime(refStation.fecha_lectura, { veniceLocalText: true });
    const syncText = formatDateTime(refStation.sincronizado_utc || refStation.fecha_hora);

    const lines = [
      `${stationName}: ${levelStr}`,
      readingText ? `${t("status.tideReading")}: ${readingText}` : null,
      syncText ? `${t("status.synced")}: ${syncText}` : null,
    ].filter(Boolean);

    for (const line of lines) {
      const div = document.createElement("div");
      div.textContent = line;
      metaBox.appendChild(div);
    }
    nodes.push(metaBox);
  }

  if (lastTidesData.length > 1) {
    const subTitle = document.createElement("h3");
    subTitle.className = "detail-modal-subtitle";
    subTitle.textContent = t("modal.stationsTitle");
    nodes.push(subTitle);

    const ul = document.createElement("ul");
    ul.className = "detail-modal-list";
    for (const st of lastTidesData) {
      const li = document.createElement("li");
      const nameSpan = document.createElement("span");
      nameSpan.textContent = st.estacion || st.stazione || st.id_estacion || "Estación";
      const valSpan = document.createElement("span");
      valSpan.className = "detail-modal-list-val";
      const num = Number(st.nivel_cm ?? st.valore ?? st.altura_cm);
      valSpan.textContent = Number.isFinite(num)
        ? `${num > 0 ? "+" : ""}${Math.round(num)} cm`
        : "--";
      li.appendChild(nameSpan);
      li.appendChild(valSpan);
      ul.appendChild(li);
    }
    nodes.push(ul);
  }

  const actionsWrap = document.createElement("div");
  actionsWrap.className = "detail-modal-actions";

  const chartBtn = document.createElement("button");
  chartBtn.type = "button";
  chartBtn.className = "detail-modal-secondary-btn";
  chartBtn.textContent = t("modal.chartBtn");
  chartBtn.setAttribute("aria-expanded", "false");
  actionsWrap.appendChild(chartBtn);
  nodes.push(actionsWrap);

  const chartContainer = document.createElement("div");
  chartContainer.className = "detail-modal-chart";
  chartContainer.hidden = true;
  nodes.push(chartContainer);

  let chartLoadedOnce = false;
  const renderChartFallback = () => {
    chartContainer.innerHTML = "";
    const fallback = document.createElement("div");
    fallback.className = "detail-modal-chart-fallback";

    const msg = document.createElement("span");
    msg.textContent = t("modal.chartError");
    fallback.appendChild(msg);

    const portalLink = document.createElement("a");
    portalLink.href = CPSM_PORTAL_URL;
    portalLink.target = "_blank";
    portalLink.rel = "noopener noreferrer";
    portalLink.textContent = t("modal.chartPortal");
    fallback.appendChild(portalLink);

    chartContainer.appendChild(fallback);
  };

  chartBtn.addEventListener("click", () => {
    const isOpening = chartContainer.hidden;
    chartContainer.hidden = !isOpening;
    chartBtn.classList.toggle("is-open", isOpening);
    chartBtn.setAttribute("aria-expanded", String(isOpening));
    chartBtn.textContent = isOpening ? t("modal.chartHideBtn") : t("modal.chartBtn");

    if (isOpening && !chartLoadedOnce) {
      chartLoadedOnce = true;
      if (!CPSM_CHART_URL) {
        renderChartFallback();
        return;
      }

      chartContainer.innerHTML = "";
      const statusEl = document.createElement("p");
      statusEl.className = "detail-modal-chart-status";
      statusEl.textContent = t("modal.chartLoading");
      chartContainer.appendChild(statusEl);

      const img = document.createElement("img");
      img.loading = "lazy";
      img.referrerPolicy = "no-referrer";
      img.alt = t("modal.tideTitle");
      img.hidden = true;

      img.onload = () => {
        statusEl.remove();
        img.hidden = false;
      };
      img.onerror = () => {
        renderChartFallback();
      };

      chartContainer.appendChild(img);
      img.src = CPSM_CHART_URL;
    }
  });

  openDetailModal(
    {
      badge: t("status.tide"),
      title: t("modal.tideTitle"),
      bodyNodes: nodes,
      linkUrl: refStation?.url || CPSM_PORTAL_URL,
      linkLabel: t("status.tideSource"),
    },
    triggerEl
  );
}

function openAlertsModal(triggerEl) {
  const activeAlert =
    lastAlertsData.find(
      (a) =>
        a.activa === true ||
        a.estado === "alerta" ||
        String(a.tipo_alerta || "").toUpperCase().includes("SCIOPERO")
    ) ||
    lastAlertsData[0] ||
    null;

  const nodes = [];
  if (activeAlert) {
    const metaBox = document.createElement("div");
    metaBox.className = "detail-modal-meta";

    const detectedText = formatDateTime(activeAlert.detectado_utc || activeAlert.created_at);
    const tipo = activeAlert.tipo_alerta || activeAlert.estado || "";
    const summary = decodeHtmlEntities(
      activeAlert.resumen || activeAlert.detalle || activeAlert.descripcion || ""
    );

    const lines = [
      tipo ? `Tipo: ${tipo}` : null,
      detectedText ? `${t("status.detected")}: ${detectedText}` : null,
    ].filter(Boolean);

    for (const line of lines) {
      const div = document.createElement("div");
      div.textContent = line;
      metaBox.appendChild(div);
    }
    nodes.push(metaBox);

    if (summary) {
      const p = document.createElement("p");
      p.textContent = summary;
      nodes.push(p);
    }
  }

  if (lastAlertsData.length > 1) {
    const subTitle = document.createElement("h3");
    subTitle.className = "detail-modal-subtitle";
    subTitle.textContent = t("modal.alertListTitle");
    nodes.push(subTitle);

    const ul = document.createElement("ul");
    ul.className = "detail-modal-list";
    for (const item of lastAlertsData.slice(0, 6)) {
      const li = document.createElement("li");
      const titleLink = document.createElement("a");
      titleLink.href = item.url || "https://actv.avmspa.it/it";
      titleLink.target = "_blank";
      titleLink.rel = "noopener noreferrer";
      titleLink.style.color = "inherit";
      titleLink.textContent = decodeHtmlEntities(item.titulo || item.estado || "Aviso");
      li.appendChild(titleLink);
      ul.appendChild(li);
    }
    nodes.push(ul);
  }

  openDetailModal(
    {
      badge: activeAlert?.tipo_alerta || t("status.alerts"),
      title: decodeHtmlEntities(activeAlert?.titulo || t("modal.alertTitle")),
      bodyNodes: nodes,
      linkUrl: activeAlert?.url || "https://actv.avmspa.it/it",
      linkLabel: t("status.alertSource"),
    },
    triggerEl
  );
}

function bindStatusCardModals() {
  const modal = document.getElementById("detail-modal");
  const tideCard = document.getElementById("tide-status");
  const alertsCard = document.getElementById("sciopero-status");

  const bindCard = (card, opener) => {
    if (!card) return;
    card.addEventListener("click", (event) => {
      if (event.target.closest(".status-link")) {
        return;
      }
      opener(card);
    });
    card.addEventListener("keydown", (event) => {
      if (event.target.closest(".status-link")) {
        return;
      }
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        opener(card);
      }
    });
  };

  bindCard(tideCard, openTideModal);
  bindCard(alertsCard, openAlertsModal);

  modal?.querySelectorAll("[data-modal-close]").forEach((el) => {
    el.addEventListener("click", closeDetailModal);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeDetailModal();
    }
  });
}

function syncLayerChipStates() {
  const chips = document.querySelectorAll("#layer-filter .layer-chip[data-capa]");
  const isAllActive = activeLayerFilters.size === 0;

  chips.forEach((chip) => {
    const capa = chip.dataset.capa || "";
    const active =
      capa === ""
        ? isAllActive
        : capa === "canales"
          ? isCanalesLayerActive
          : capa === "barrios"
            ? isBarriosLayerActive
          : capa === "patere"
            ? isPatereLayerActive
            : capa === "altars"
              ? isAltarsLayerActive
              : capa === "tassini_palacios"
                ? isTassiniPalaciosLayerActive
                : activeLayerFilters.has(capa);
    chip.classList.toggle("is-active", active);
    chip.setAttribute("aria-pressed", String(active));
  });
}

const TOURIST_ONLY_CAPAS = new Set(["alojamiento"]);
const NOIALTRI_ONLY_CAPAS = new Set([
  "asociaciones",
  "servicios_publicos",
  "ocio_local",
  "noialtri",
  "pozos",
  "patere",
  "altars",
  "tassini_palacios",
  "corti",
  "scuole",
  "campanili",
  "squeri",
  "relojes",
]);

function syncVenetianLayerChips() {
  const showVenetian = activePublicoFilter === "venecianos";
  const layerChips = document.querySelectorAll("#layer-filter .layer-chip[data-capa]");

  layerChips.forEach((chip) => {
    const capa = chip.dataset.capa || "";
    const isNoialtriOnly = chip.dataset.venetianOnly === "true" || NOIALTRI_ONLY_CAPAS.has(capa);
    const isTouristOnly = TOURIST_ONLY_CAPAS.has(capa);

    let hidden = false;
    if (showVenetian && isTouristOnly) hidden = true;
    if (!showVenetian && isNoialtriOnly) hidden = true;

    chip.hidden = hidden;
    if (hidden && capa) {
      activeLayerFilters.delete(capa);
      if (capa === "tassini_palacios") {
        isTassiniPalaciosLayerActive = false;
        setTassiniPalaciosLayerVisible(getMap(), false);
      } else if (capa === "patere") {
        isPatereLayerActive = false;
        setPatereLayerVisible(getMap(), false);
      } else if (capa === "altars") {
        isAltarsLayerActive = false;
        setAltarsLayerVisible(getMap(), false);
      }
    }
  });

  syncLayerChipStates();
}

function syncProfileUI() {
  if (document.body) {
    document.body.dataset.profile = activePublicoFilter || "alojamiento";
  }
  const badgeEl = document.getElementById("profile-status-badge");
  if (badgeEl) {
    const key =
      activePublicoFilter === "venecianos"
        ? "profile.badgeNoialtri"
        : "profile.badgeTourist";
    badgeEl.setAttribute("data-i18n", key);
    badgeEl.textContent = t(key);
  }
}

function bindProfileFilter() {
  const buttons = document.querySelectorAll("#profile-filter .profile-chip[data-publico]");
  if (!buttons.length) {
    return;
  }

  buttons.forEach((b) =>
    b.classList.toggle("is-active", (b.dataset.publico || "todos") === activePublicoFilter)
  );
  syncProfileUI();
  syncVenetianLayerChips();

  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      activePublicoFilter = btn.dataset.publico || "todos";
      try {
        localStorage.setItem(
          "miavenice_profile",
          activePublicoFilter === "venecianos" ? "noialtri" : "turista"
        );
      } catch {}
      buttons.forEach((b) => b.classList.toggle("is-active", b === btn));
      syncProfileUI();
      syncVenetianLayerChips();
      renderSublayerFilter();
      runRadarSearch({
        lat: activePoint.lat,
        lon: activePoint.lon,
        radioMetros: getSliderRadius(),
        filtroCapas: getEffectiveCapas(),
        filtroPublico: getEffectivePublico(),
      });
    });
  });
}

function decorateLayerChips() {
  const chips = document.querySelectorAll("#layer-filter .layer-chip[data-capa]");
  chips.forEach((chip) => {
    const capa = chip.dataset.capa || "";
    if (!capa || chip.querySelector(".mv-app-badge")) {
      return;
    }

    const i18nKey = chip.getAttribute("data-i18n");
    const labelText = chip.textContent;
    chip.removeAttribute("data-i18n");
    chip.textContent = "";

    const iconWrap = document.createElement("span");
    iconWrap.className = "layer-chip-icon";
    iconWrap.innerHTML = renderAppBadgeHtml(capa, { size: 18, radius: 5 });
    chip.appendChild(iconWrap);

    const labelSpan = document.createElement("span");
    if (i18nKey) {
      labelSpan.setAttribute("data-i18n", i18nKey);
    }
    labelSpan.textContent = labelText;
    chip.appendChild(labelSpan);
  });
}

function bindLayerFilters() {
  const chips = document.querySelectorAll("#layer-filter .layer-chip[data-capa]");
  if (!chips.length) {
    return;
  }

  decorateLayerChips();
  syncLayerChipStates();

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const capa = chip.dataset.capa || "";
      if (capa === "canales") {
        isCanalesLayerActive = !isCanalesLayerActive;
        syncLayerChipStates();
        setCanalesLayerVisible(getMap(), isCanalesLayerActive);
        return;
      }

      if (capa === "barrios") {
        isBarriosLayerActive = !isBarriosLayerActive;
        syncLayerChipStates();
        setBarriosLayerVisible(getMap(), isBarriosLayerActive);
        return;
      }

      if (capa === "patere") {
        isPatereLayerActive = !isPatereLayerActive;
        syncLayerChipStates();
        setPatereLayerVisible(getMap(), isPatereLayerActive);
        return;
      }

      if (capa === "altars") {
        isAltarsLayerActive = !isAltarsLayerActive;
        syncLayerChipStates();
        setAltarsLayerVisible(getMap(), isAltarsLayerActive);
        return;
      }

      if (capa === "tassini_palacios") {
        isTassiniPalaciosLayerActive = !isTassiniPalaciosLayerActive;
        syncLayerChipStates();
        setTassiniPalaciosLayerVisible(getMap(), isTassiniPalaciosLayerActive);
        return;
      }

      if (capa === "") {
        activeLayerFilters.clear();
      } else if (activeLayerFilters.has(capa)) {
        activeLayerFilters.delete(capa);
      } else {
        activeLayerFilters.add(capa);
      }

      syncLayerChipStates();
      renderSublayerFilter();
      runRadarSearch({
        lat: activePoint.lat,
        lon: activePoint.lon,
        radioMetros: getSliderRadius(),
        filtroCapas: getEffectiveCapas(),
        filtroPublico: getEffectivePublico(),
      });
    });
  });
}

function updateMobileTabCount(total) {
  const countBadge = document.getElementById("mobile-tab-count");
  if (countBadge) {
    countBadge.textContent = `(${total})`;
  }
}

function setMobileViewTab(tab) {
  const target = tab === "lista" ? "lista" : "mapa";
  const layout = document.querySelector(".app-layout");
  if (layout) {
    layout.classList.toggle("mobile-view-map", target === "mapa");
    layout.classList.toggle("mobile-view-list", target === "lista");
  }

  document.querySelectorAll("#mobile-view-tabs [data-mobile-tab]").forEach((btn) => {
    const isActive = btn.dataset.mobileTab === target;
    btn.classList.toggle("is-active", isActive);
    btn.setAttribute("aria-selected", String(isActive));
  });

  if (target === "mapa") {
    requestAnimationFrame(() => {
      setTimeout(() => {
        getMap()?.resize();
      }, 40);
    });
  }
}

function bindMobileViewTabs() {
  const tabButtons = document.querySelectorAll("#mobile-view-tabs [data-mobile-tab]");
  if (!tabButtons.length) {
    return;
  }
  setMobileViewTab("mapa");
  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      setMobileViewTab(btn.dataset.mobileTab);
    });
  });
}

export async function initRadarApp({ fixedCapa = null, includeStatusCards = true } = {}) {
  fixedLayerFilter = fixedCapa || null;
  activeLayerFilters.clear();
  if (!fixedLayerFilter) {
    activeLayerFilters.add("patrimonio");
    activeLayerFilters.add("puentes");
  }
  const urlParams = new URLSearchParams(window.location.search);
  const urlPerfil = (urlParams.get("perfil") || "").toLowerCase();
  let savedPerfil = "";
  try {
    savedPerfil = (localStorage.getItem("miavenice_profile") || "").toLowerCase();
  } catch {}
  const resolvedPerfil = urlPerfil === "noialtri" || urlPerfil === "turista"
    ? urlPerfil
    : savedPerfil === "noialtri" || savedPerfil === "turista"
      ? savedPerfil
      : "turista";
  if (urlPerfil === "noialtri" || urlPerfil === "turista") {
    try {
      localStorage.setItem("miavenice_profile", resolvedPerfil);
    } catch {}
  }

  activePublicoFilter =
    fixedCapa === "alojamiento"
      ? null
      : resolvedPerfil === "noialtri"
        ? "venecianos"
        : "todos";
  if (document.body) {
    document.body.dataset.profile =
      fixedCapa === "alojamiento" ? "alojamiento" : activePublicoFilter;
  }
  applyTranslations(getCurrentLang());
  initMap("map");
  bindMobileViewTabs();
  bindLanguageSwitcher();
  bindMapToolbar();
  bindRadarControls();
  bindStreetSearch();
  bindProfileFilter();
  bindLayerFilters();
  renderSublayerFilter();

  const banner = document.getElementById("walk-route-banner");
  const minRouteBtn = document.getElementById("walk-route-minimize");
  const reopenRouteBtn = document.getElementById("walk-route-reopen");
  const closeRouteBtn = document.getElementById("walk-route-close");
  const savedRoutesBtn = document.getElementById("btn-saved-routes");
  const savedRoutesMenu = document.getElementById("saved-routes-menu");

  renderSavedRoutesUI();

  savedRoutesBtn?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    if (!savedRoutesMenu) return;
    const willOpen = savedRoutesMenu.hidden;
    savedRoutesMenu.hidden = !willOpen;
    savedRoutesBtn.setAttribute("aria-expanded", String(willOpen));
  });

  document.addEventListener("click", (ev) => {
    if (savedRoutesMenu && !savedRoutesMenu.hidden && !ev.target.closest(".saved-routes-wrap")) {
      savedRoutesMenu.hidden = true;
      savedRoutesBtn?.setAttribute("aria-expanded", "false");
    }
  });

  minRouteBtn?.addEventListener("click", () => {
    if (banner) banner.hidden = true;
    if (reopenRouteBtn) reopenRouteBtn.hidden = false;
  });

  reopenRouteBtn?.addEventListener("click", () => {
    if (banner) banner.hidden = false;
    reopenRouteBtn.hidden = true;
  });

  closeRouteBtn?.addEventListener("click", () => {
    clearWalkingRouteOnMap(getMap());
    if (banner) banner.hidden = true;
    if (reopenRouteBtn) reopenRouteBtn.hidden = true;
  });

  onDirectionsRequest((item, coords) => {
    navigateWalkingToPlace(item, coords);
  });

  onOriginDragEnd(({ lat, lon }) => {
    activeSearchTarget = null;
    activeFocusItem = null;
    flyToPoint(lon, lat, MAP_DEFAULTS.zoom);
    runRadarSearch({
      lat,
      lon,
      radioMetros: getSliderRadius(),
      filtroCapas: getEffectiveCapas(),
      filtroPublico: getEffectivePublico(),
    });
  });

  onZoomChange(() => {
    const nowFull = isFullMapActive();
    syncFullMapButton();
    if (nowFull !== lastFullMapActive) {
      runRadarSearch({
        lat: activePoint.lat,
        lon: activePoint.lon,
        radioMetros: getSliderRadius(),
        filtroCapas: getEffectiveCapas(),
        filtroPublico: getEffectivePublico(),
      });
    }
  });

  onResultMarkerClick((item) => {
    activeSearchTarget = null;
    activeFocusItem = item;
    highlightResultCard(item.id, { scroll: true });
    pulseResultMarker(item.id);
    const coords = extractCoordinates(item);
    if (coords) {
      flyToPoint(coords.lon, coords.lat, MAP_DEFAULTS.zoom);
    }
  });

  if (includeStatusCards) {
    bindStatusCardModals();
    loadTideStatus();
    loadAlertsStatus();
  }

  const rawOLat = urlParams.get("origin_lat");
  const rawOLon = urlParams.get("origin_lon");
  const rawDLat = urlParams.get("dest_lat");
  const rawDLon = urlParams.get("dest_lon");
  const oLat = rawOLat !== null && rawOLat !== "" ? Number(rawOLat) : NaN;
  const oLon = rawOLon !== null && rawOLon !== "" ? Number(rawOLon) : NaN;
  const dLat = rawDLat !== null && rawDLat !== "" ? Number(rawDLat) : NaN;
  const dLon = rawDLon !== null && rawDLon !== "" ? Number(rawDLon) : NaN;
  const dName = urlParams.get("dest_name") || "";
  const dId = urlParams.get("dest_id") || null;

  const startPoint =
    Number.isFinite(oLat) && Number.isFinite(oLon)
      ? { lat: oLat, lon: oLon }
      : DEFAULT_POINT;

  if (!Number.isFinite(dLat) || !Number.isFinite(dLon)) {
    bindGeoOutsideBanner();
    checkInitialVeniceGeolocation();
  }

  await runRadarSearch({
    ...startPoint,
    radioMetros: getSliderRadius(),
    filtroCapas: getEffectiveCapas(),
    filtroPublico: getEffectivePublico(),
  });

  if (Number.isFinite(dLat) && Number.isFinite(dLon)) {
    const destItem = {
      id: dId,
      nombre: dName || "Destino",
      latitud: dLat,
      longitud: dLon,
    };
    navigateWalkingToPlace(destItem, { lat: dLat, lon: dLon });
  }
}

if (document.body?.dataset.page !== "alojamientos") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => initRadarApp());
  } else {
    initRadarApp();
  }
}
