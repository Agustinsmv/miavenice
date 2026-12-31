/**
 * Inicialización y control del mapa con MapLibre GL JS para MiaVenice.
 * - Centrado por defecto en Rialto [12.3358, 45.4380], zoom 15
 * - Selector de estilos gratuitos (Editorial / Callejero / Satélite)
 * - Botón de recentrado en Rialto y toggle de inclinación 3D
 * - Capa GeoJSON del círculo del radar y marcadores de resultados
 */

import { MAP_DEFAULTS, MAP_STYLES } from "./config.js";
import { getCurrentLang, t } from "./i18n.js";
import { getCapaSpec, renderCapaSvg, resolveIconKeyForItem } from "./icons.js";
import { buildBookingSearchUrl, buildGoogleMapsSearchUrl, getExternalLinkLabel, getGtfsRoutes, getGtfsStops, normalizeExternalUrl } from "./supabase.js";
import {
  fetchWikiSummary,
  openWikiDrawer,
  refreshOpenWikiDrawer,
  resolveLocalizedWikiUrl,
} from "./wikiDrawer.js";
import { refreshCanalesLayerOnStyleLoad } from "./canalesLayer.js";
import { refreshWalkingRouteOnStyleLoad } from "./walkRouter.js";
import { buildNextDeparturesNode } from "./vaporettoHorarios.js";

const RADAR_SOURCE_ID = "radar-circle-source";
const RADAR_FILL_LAYER_ID = "radar-circle-fill";
const RADAR_LINE_LAYER_ID = "radar-circle-line";

let mapInstance = null;
let currentStyleKey = "street";
let is3DActive = false;
let originMarker = null;
let resultMarkers = [];
const resultMarkersById = new Map();
const popupWikiMeta = new WeakMap();
let activeResultPopup = null;
let activeResultPopupId = null;
let lastOverlayState = null;
const originDragListeners = [];
const resultClickListeners = [];
const zoomChangeListeners = [];
const directionsListeners = [];

// Embarcaderos de vaporetto dentro del radio del radar (carga perezosa)
let radarVaporettoMarkers = [];
let radarVaporettoLoaded = false;
let radarVaporettoPromise = null;
let radarVaporettoStops = [];
let radarVaporettoNeighbors = {};
const radarRoutesByShortName = new Map();
let radarVaporettoSeq = 0;

export function getLocalizedNotaHistorica(item) {
  const lang = getCurrentLang();
  const raw =
    lang === "it" || lang === "vec"
      ? item?.notas_historicas_it || item?.notas_historicas
      : lang === "en"
        ? item?.notas_historicas_en || item?.notas_historicas
        : item?.notas_historicas;
  const text = String(raw || "").trim();
  return text && text.toLowerCase() !== "no disponible" ? text : "";
}

export function getLocalizedWikipediaUrl(item) {
  return resolveLocalizedWikiUrl(item);
}

export function getConoscereVeneziaUrl(item) {
  const fuentes = Array.isArray(item?.fuentes_externas)
    ? item.fuentes_externas
    : [];
  const entry = fuentes.find(
    (f) =>
      f &&
      (f.tipo === "conoscerevenezia" ||
        String(f.url || "").toLowerCase().includes("conoscerevenezia.it"))
  );
  return normalizeExternalUrl(entry?.url);
}

export function getPaoloMontiPhoto(item) {
  const fuentes = Array.isArray(item?.fuentes_externas)
    ? item.fuentes_externas
    : [];
  const entry =
    fuentes.find((f) => f && f.tipo === "paolo_monti_beic") ||
    fuentes.find((f) => f && f.tipo === "wikimedia_commons");
  if (!entry) return null;
  const thumbUrl = normalizeExternalUrl(entry.thumb_url);
  if (!thumbUrl) return null;
  return {
    thumbUrl,
    commonsUrl: normalizeExternalUrl(entry.url),
    titulo: String(entry.titulo || "").trim(),
    atribucion: String(
      entry.atribucion ||
        (entry.tipo === "paolo_monti_beic"
          ? "Paolo Monti / BEIC (CC BY-SA 4.0)"
          : "Wikimedia Commons")
    ).trim(),
  };
}

function createCircleGeoJSON(lon, lat, radiusMeters, points = 64) {
  const coords = [];
  const earthRadius = 6371000;
  const latRad = (lat * Math.PI) / 180;

  for (let i = 0; i < points; i += 1) {
    const angle = (i / points) * 2 * Math.PI;
    const dLat = (radiusMeters * Math.cos(angle)) / earthRadius;
    const dLon =
      (radiusMeters * Math.sin(angle)) / (earthRadius * Math.cos(latRad));
    coords.push([
      lon + (dLon * 180) / Math.PI,
      lat + (dLat * 180) / Math.PI,
    ]);
  }
  coords.push([...coords[0]]);

  return {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        geometry: {
          type: "Polygon",
          coordinates: [coords],
        },
        properties: {},
      },
    ],
  };
}

function ensureRadarLayers(fromStyleLoad = false) {
  if (!mapInstance) {
    return;
  }
  if (!fromStyleLoad && !mapInstance.getStyle()) {
    return;
  }

  if (!mapInstance.getSource(RADAR_SOURCE_ID)) {
    mapInstance.addSource(RADAR_SOURCE_ID, {
      type: "geojson",
      data: { type: "FeatureCollection", features: [] },
    });
  }

  if (!mapInstance.getLayer(RADAR_FILL_LAYER_ID)) {
    mapInstance.addLayer({
      id: RADAR_FILL_LAYER_ID,
      type: "fill",
      source: RADAR_SOURCE_ID,
      paint: {
        "fill-color": "#144d5d",
        "fill-opacity": 0.14,
      },
    });
  }

  if (!mapInstance.getLayer(RADAR_LINE_LAYER_ID)) {
    mapInstance.addLayer({
      id: RADAR_LINE_LAYER_ID,
      type: "line",
      source: RADAR_SOURCE_ID,
      paint: {
        "line-color": "#7b1e2b",
        "line-width": 2.5,
        "line-opacity": 0.85,
      },
    });
  }

  // Asegura que el relleno y el borde queden siempre por encima de las capas raster/referencia
  mapInstance.moveLayer(RADAR_FILL_LAYER_ID);
  mapInstance.moveLayer(RADAR_LINE_LAYER_ID);
}

function closeAllResultPopups() {
  if (activeResultPopup) {
    activeResultPopup.remove();
    activeResultPopup = null;
    activeResultPopupId = null;
  }
}

export function createCapaMarkerElement(capa, isHighlighted = false) {
  const spec = getCapaSpec(capa);
  const el = document.createElement("div");
  el.className = `mv-marker-pin${isHighlighted ? " is-highlighted" : ""}`;
  el.style.backgroundColor = spec.bg;
  el.style.borderColor = spec.border;
  el.innerHTML = renderCapaSvg(capa, { size: isHighlighted ? 18 : 15 });
  return el;
}

export function highlightResultMarker(id) {
  for (const marker of resultMarkers) {
    const el = marker.getElement();
    el.classList.remove("is-highlighted");
    if (!el.classList.contains("is-pulsing")) {
      el.style.zIndex = "";
    }
  }
  if (id === undefined || id === null) {
    return;
  }
  const entry = resultMarkersById.get(String(id));
  if (entry) {
    const el = entry.marker.getElement();
    el.classList.add("is-highlighted");
    if (!el.classList.contains("is-pulsing")) {
      el.style.zIndex = "15";
    }
  }
}

export function pulseResultMarker(id) {
  for (const marker of resultMarkers) {
    const el = marker.getElement();
    el.classList.remove("is-pulsing");
    if (!el.classList.contains("is-highlighted")) {
      el.style.zIndex = "";
    }
  }
  if (lastOverlayState) {
    lastOverlayState.pulsingId = id ?? null;
  }
  if (id === undefined || id === null) {
    return;
  }
  const entry = resultMarkersById.get(String(id));
  if (entry) {
    const el = entry.marker.getElement();
    el.classList.add("is-pulsing");
    el.style.zIndex = "25";
  }
}

export function centerMapForMobilePopup(lngLat) {
  if (!mapInstance || !lngLat) {
    return;
  }
  if (window.matchMedia("(max-width: 768px)").matches) {
    mapInstance.easeTo({
      center: lngLat,
      offset: [0, 85],
      duration: 240,
    });
  }
}

function ensurePopupInView(popup) {
  if (!popup || !mapInstance || !popup.isOpen?.()) {
    return;
  }
  if (mapInstance.isMoving?.()) {
    mapInstance.once("moveend", () => ensurePopupInView(popup));
    return;
  }
  const el = popup.getElement?.();
  const container = mapInstance.getContainer?.();
  if (!el || !container) {
    return;
  }
  const mapRect = container.getBoundingClientRect();
  const popRect = el.getBoundingClientRect();
  if (popRect.width === 0 || popRect.height === 0) {
    return;
  }
  const pad = 16;
  let dx = 0;
  let dy = 0;
  if (popRect.bottom > mapRect.bottom - pad) {
    dy = popRect.bottom - (mapRect.bottom - pad);
  } else if (popRect.top < mapRect.top + pad) {
    dy = popRect.top - (mapRect.top + pad);
  }
  if (popRect.right > mapRect.right - pad) {
    dx = popRect.right - (mapRect.right - pad);
  } else if (popRect.left < mapRect.left + pad) {
    dx = popRect.left - (mapRect.left + pad);
  }
  if (Math.abs(dx) > 2 || Math.abs(dy) > 2) {
    mapInstance.panBy([dx, dy], { duration: 240 });
  }
}

function openPopupAt(popup, coords, id) {
  if (!popup || !coords || !mapInstance) {
    return;
  }
  closeAllResultPopups();
  highlightResultMarker(id);
  centerMapForMobilePopup([coords.lon, coords.lat]);
  popup.setLngLat([coords.lon, coords.lat]).addTo(mapInstance);
  activeResultPopup = popup;
  activeResultPopupId = id ?? null;
  console.info("[map] openResultPopup", id, coords.lon, coords.lat, popup.isOpen());
  requestAnimationFrame(() => ensurePopupInView(popup));

  const meta = popupWikiMeta.get(popup);
  if (meta?.wikiUrl && !meta.popupNode.querySelector(".map-popup-thumb")) {
    fetchWikiSummary(meta.wikiUrl).then((summary) => {
      if (!summary?.thumbnailUrl || meta.popupNode.querySelector(".map-popup-thumb")) {
        return;
      }
      const imgEl = document.createElement("img");
      imgEl.className = "map-popup-thumb";
      imgEl.src = summary.thumbnailUrl;
      imgEl.alt = summary.title || meta.name || "";
      imgEl.loading = "lazy";
      imgEl.addEventListener("load", () => {
        requestAnimationFrame(() => ensurePopupInView(popup));
      });
      meta.popupNode.prepend(imgEl);
      requestAnimationFrame(() => ensurePopupInView(popup));
    });
  }
}

function clearResultMarkers() {
  closeAllResultPopups();
  for (const marker of resultMarkers) {
    marker.remove();
  }
  resultMarkers = [];
  resultMarkersById.clear();
}

function clearRadarVaporettoMarkers() {
  for (const marker of radarVaporettoMarkers) {
    marker.remove();
  }
  radarVaporettoMarkers = [];
}

function haversineMeters(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function normalizeHexColor(raw) {
  const clean = String(raw || "").trim().replace(/^#/, "");
  if (/^[0-9a-fA-F]{6}$/.test(clean)) return clean.toUpperCase();
  if (/^[0-9a-fA-F]{3}$/.test(clean)) {
    return clean.split("").map((c) => c + c).join("").toUpperCase();
  }
  return "1B4D5C";
}

function isLightHex(hex6) {
  const r = parseInt(hex6.slice(0, 2), 16);
  const g = parseInt(hex6.slice(2, 4), 16);
  const b = parseInt(hex6.slice(4, 6), 16);
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.72;
}

function parseLineasActivas(raw) {
  if (Array.isArray(raw)) {
    return raw.map((l) => String(l || "").trim()).filter(Boolean);
  }
  if (typeof raw === "string") {
    return raw.split(/[,;|]+/).map((l) => l.trim()).filter(Boolean);
  }
  return [];
}

async function ensureRadarVaporettoLoaded() {
  if (radarVaporettoLoaded) return;
  if (!radarVaporettoPromise) {
    radarVaporettoPromise = Promise.all([
      getGtfsRoutes(),
      getGtfsStops(),
      fetch("./data/vaporetto_neighbors.json")
        .then((res) => (res.ok ? res.json() : {}))
        .catch(() => ({})),
    ])
      .then(([routes, stops, neighbors]) => {
        radarRoutesByShortName.clear();
        for (const r of Array.isArray(routes) ? routes : []) {
          const key = String(r.route_short_name || "").trim().toUpperCase();
          if (key && !radarRoutesByShortName.has(key)) {
            radarRoutesByShortName.set(key, r);
          }
        }
        radarVaporettoStops = Array.isArray(stops) ? stops : [];
        radarVaporettoNeighbors = neighbors && typeof neighbors === "object" ? neighbors : {};
        radarVaporettoLoaded = true;
      })
      .catch((err) => {
        radarVaporettoPromise = null;
        throw err;
      });
  }
  return radarVaporettoPromise;
}

function buildVaporettoStopPopupNode(stop) {
  const lines = parseLineasActivas(stop.lineas_activas);
  const popupNode = document.createElement("div");
  const titleEl = document.createElement("strong");
  titleEl.textContent = stop.stop_name || "Embarcadero";
  popupNode.appendChild(titleEl);

  if (lines.length > 0) {
    const linesWrap = document.createElement("div");
    linesWrap.className = "vaporetto-popup-rows";
    const stopIdStr = String(stop.stop_id || "").trim();
    const stopNameStr = stop.stop_name || "Embarcadero";

    for (const lineName of lines) {
      const route = radarRoutesByShortName.get(lineName.toUpperCase());
      const hex = normalizeHexColor(route?.route_color);
      const light = isLightHex(hex);

      const rowEl = document.createElement("div");
      rowEl.className = "vaporetto-popup-route-row";

      const badge = document.createElement("span");
      badge.className = "vaporetto-line-badge";
      badge.textContent = lineName;
      badge.style.backgroundColor = `#${hex}`;
      badge.style.color = light ? "#1F2421" : "#FFFFFF";
      badge.style.borderColor = light ? "#1F2421" : `#${hex}`;
      if (route?.route_long_name) {
        badge.title = route.route_long_name;
      }
      rowEl.appendChild(badge);

      const routeId = route?.route_id || "";
      const routeNeighbors = routeId ? radarVaporettoNeighbors[routeId] : null;
      const neighborInfo =
        (routeNeighbors && stopIdStr ? routeNeighbors[stopIdStr] : null) ||
        (routeNeighbors
          ? Object.values(routeNeighbors).find(
              (n) =>
                String(n.stop_name || "").trim().toLowerCase() ===
                stopNameStr.trim().toLowerCase()
            )
          : null);

      const prevName = neighborInfo?.prev_name || "—";
      const nextName = neighborInfo?.next_name || "—";
      const prevId = neighborInfo?.prev_id || "";
      const nextId = neighborInfo?.next_id || "";

      const strip = document.createElement("span");
      strip.className = "vaporetto-neighbors-strip";

      const prevSpan = document.createElement("span");
      prevSpan.className = "vaporetto-neighbor-text";
      prevSpan.textContent = prevName;
      strip.appendChild(prevSpan);

      const sep1 = document.createElement("span");
      sep1.className = "vaporetto-neighbor-sep";
      sep1.textContent = "|";
      strip.appendChild(sep1);

      const stopLink = document.createElement("a");
      stopLink.className = "vaporetto-stop-link";
      stopLink.textContent = stopNameStr;
      const qs = new URLSearchParams();
      if (routeId) qs.set("route", routeId);
      else qs.set("line", lineName);
      if (stopIdStr) qs.set("stop", stopIdStr);
      if (prevId) qs.set("prev", prevId);
      if (nextId) qs.set("next", nextId);
      stopLink.href = `vaporetto.html?${qs.toString()}`;
      strip.appendChild(stopLink);

      const sep2 = document.createElement("span");
      sep2.className = "vaporetto-neighbor-sep";
      sep2.textContent = "|";
      strip.appendChild(sep2);

      const nextSpan = document.createElement("span");
      nextSpan.className = "vaporetto-neighbor-text";
      nextSpan.textContent = nextName;
      strip.appendChild(nextSpan);

      rowEl.appendChild(strip);
      linesWrap.appendChild(rowEl);
    }
    popupNode.appendChild(linesWrap);
  }
  const stopIdForHorarios = String(stop?.stop_id || "").trim();
  if (stopIdForHorarios) {
    popupNode.appendChild(buildNextDeparturesNode(stopIdForHorarios));
  }
  return popupNode;
}

export async function openVaporettoStopPopupById(stopId, fallbackCoords = null) {
  if (!mapInstance || !window.maplibregl) return;
  try {
    await ensureRadarVaporettoLoaded();
  } catch (err) {
    console.warn("[map] Error cargando paradas vaporetto:", err.message);
    return;
  }
  const sid = String(stopId || "").trim();
  const stop = radarVaporettoStops.find((s) => String(s.stop_id || "").trim() === sid);
  if (!stop) return;
  const sLat = Number(stop.latitud ?? fallbackCoords?.lat);
  const sLon = Number(stop.longitud ?? fallbackCoords?.lon);
  if (!Number.isFinite(sLat) || !Number.isFinite(sLon)) return;

  const popup = new window.maplibregl.Popup({
    offset: [0, -14],
    closeOnClick: false,
    maxWidth: "none",
  }).setDOMContent(buildVaporettoStopPopupNode(stop));

  closeAllResultPopups();
  centerMapForMobilePopup([sLon, sLat]);
  popup.setLngLat([sLon, sLat]).addTo(mapInstance);
  activeResultPopup = popup;
  requestAnimationFrame(() => ensurePopupInView(popup));
}

async function renderRadarVaporettoStops({ lat, lon, radiusMeters }) {
  const seq = ++radarVaporettoSeq;
  clearRadarVaporettoMarkers();
  if (!mapInstance || !window.maplibregl || !Number.isFinite(radiusMeters) || radiusMeters <= 0) {
    return;
  }

  try {
    await ensureRadarVaporettoLoaded();
  } catch (err) {
    console.warn("[map] Error cargando paradas vaporetto para radar:", err.message);
    return;
  }

  if (seq !== radarVaporettoSeq || !mapInstance) {
    return;
  }

  for (const stop of radarVaporettoStops) {
    const sLat = Number(stop.latitud);
    const sLon = Number(stop.longitud);
    if (!Number.isFinite(sLat) || !Number.isFinite(sLon)) {
      continue;
    }
    if (haversineMeters(lat, lon, sLat, sLon) > radiusMeters) {
      continue;
    }

    const popup = new window.maplibregl.Popup({
      offset: [0, -14],
      closeOnClick: false,
      maxWidth: "none",
    }).setDOMContent(buildVaporettoStopPopupNode(stop));

    const markerEl = document.createElement("div");
    markerEl.className = "mv-vaporetto-pin";
    markerEl.title = stop.stop_name || "Vaporetto";
    markerEl.innerHTML =
      '<span class="mv-vaporetto-dot"></span><span class="mv-vaporetto-badge">V</span>';

    const marker = new window.maplibregl.Marker({
      element: markerEl,
      anchor: "center",
    })
      .setLngLat([sLon, sLat])
      .addTo(mapInstance);

    markerEl.addEventListener("click", (event) => {
      event.stopPropagation();
      closeAllResultPopups();
      centerMapForMobilePopup([sLon, sLat]);
      popup.setLngLat([sLon, sLat]).addTo(mapInstance);
      activeResultPopup = popup;
    });

    radarVaporettoMarkers.push(marker);
  }
}

/**
 * Inicializa MapLibre GL JS en el contenedor indicado.
 */
export function initMap(containerId = "map") {
  const container = document.getElementById(containerId);
  if (!container || !window.maplibregl) {
    return null;
  }

  mapInstance = new window.maplibregl.Map({
    container: containerId,
    style: MAP_STYLES[currentStyleKey],
    center: MAP_DEFAULTS.center,
    zoom: MAP_DEFAULTS.zoom,
    minZoom: MAP_DEFAULTS.minZoom,
    maxZoom: MAP_DEFAULTS.maxZoom,
    pitch: 0,
    bearing: 0,
  });

  mapInstance.addControl(new window.maplibregl.NavigationControl(), "bottom-right");

  mapInstance.on("style.load", () => {
    ensureRadarLayers(true);
    if (lastOverlayState) {
      drawRadarOverlay(lastOverlayState, true);
    }
    refreshCanalesLayerOnStyleLoad(mapInstance);
    refreshWalkingRouteOnStyleLoad(mapInstance);
  });

  mapInstance.on("zoomend", () => {
    const z = mapInstance.getZoom();
    for (const cb of zoomChangeListeners) {
      cb(z);
    }
  });

  return mapInstance;
}

export function onZoomChange(callback) {
  if (typeof callback === "function") {
    zoomChangeListeners.push(callback);
  }
}

export function getMapZoom() {
  return mapInstance ? mapInstance.getZoom() : MAP_DEFAULTS.zoom;
}

export function zoomOutToFullVenice() {
  if (!mapInstance) {
    return;
  }
  mapInstance.easeTo({
    center: MAP_DEFAULTS.center,
    zoom: 13.8,
    duration: 600,
  });
}

/**
 * Suscribe un callback al soltar el marcador granate arrastrable (dragend).
 */
export function onOriginDragEnd(callback) {
  if (typeof callback === "function") {
    originDragListeners.push(callback);
  }
}

/**
 * Suscribe un callback al hacer clic en un marcador azul de resultado.
 */
export function onResultMarkerClick(callback) {
  if (typeof callback === "function") {
    resultClickListeners.push(callback);
  }
}

export function onDirectionsRequest(callback) {
  if (typeof callback === "function") {
    directionsListeners.push(callback);
  }
}

/**
 * Abre el popup del marcador asociado al `id` indicado y cierra los demás.
 */
export function openResultPopupById(id) {
  if (id === undefined || id === null || !mapInstance) {
    return;
  }
  const entry = resultMarkersById.get(String(id));
  if (!entry) {
    return;
  }
  openPopupAt(entry.popup, entry.coords, id);
}

/**
 * Cambia el estilo base del mapa (editorial | street | satellite).
 */
export function setMapStyle(styleKey) {
  if (!mapInstance || !MAP_STYLES[styleKey] || styleKey === currentStyleKey) {
    return;
  }
  currentStyleKey = styleKey;
  mapInstance.setStyle(MAP_STYLES[styleKey]);
}

/**
 * Centra suavemente el mapa en Rialto.
 */
export function recenterRialto() {
  if (!mapInstance) {
    return;
  }
  mapInstance.easeTo({
    center: MAP_DEFAULTS.center,
    zoom: MAP_DEFAULTS.zoom,
    pitch: is3DActive ? MAP_DEFAULTS.pitch3D : 0,
    bearing: is3DActive ? MAP_DEFAULTS.bearing3D : 0,
    duration: 700,
  });
}

/**
 * Alterna la inclinación 3D de la cámara.
 */
export function toggle3DTilt() {
  is3DActive = !is3DActive;
  if (mapInstance) {
    mapInstance.easeTo({
      pitch: is3DActive ? MAP_DEFAULTS.pitch3D : 0,
      bearing: is3DActive ? MAP_DEFAULTS.bearing3D : 0,
      duration: 500,
    });
  }
  return is3DActive;
}

/**
 * Mueve la vista hacia unas coordenadas concretas.
 */
export function flyToPoint(lon, lat, zoom = MAP_DEFAULTS.zoom) {
  if (!mapInstance) {
    return;
  }
  const desiredZoom = Number.isFinite(zoom)
    ? Math.max(mapInstance.getZoom(), zoom)
    : mapInstance.getZoom();
  const clampedZoom = Math.min(
    MAP_DEFAULTS.maxZoom,
    Math.max(MAP_DEFAULTS.minZoom, desiredZoom)
  );
  mapInstance.easeTo({
    center: [lon, lat],
    zoom: clampedZoom,
    duration: 600,
  });
}

/**
 * Extrae { lat, lon } de un registro devuelto por Supabase / PostGIS.
 * Soporta lat/lon, latitud/longitud, latitude/longitude y GeoJSON geom.coordinates.
 */
export function extractCoordinates(item) {
  if (!item || typeof item !== "object") {
    return null;
  }

  let lat = item.lat ?? item.latitud ?? item.latitude;
  let lon = item.lon ?? item.lng ?? item.longitud ?? item.longitude;

  if (
    (lat === undefined || lon === undefined) &&
    item.geom &&
    Array.isArray(item.geom.coordinates) &&
    item.geom.coordinates.length >= 2
  ) {
    lon = item.geom.coordinates[0];
    lat = item.geom.coordinates[1];
  }

  const numLat = Number(lat);
  const numLon = Number(lon);
  if (!Number.isFinite(numLat) || !Number.isFinite(numLon)) {
    return null;
  }
  return { lat: numLat, lon: numLon };
}

/**
 * Dibuja el círculo del radar y los marcadores de resultados en el mapa.
 */
export function drawRadarOverlay(
  {
    lat,
    lon,
    radiusMeters,
    places = [],
    pinnedPlace = null,
    pulsingId = null,
    showRadiusCircle = true,
    pulseOrigin = false,
  },
  fromStyleLoad = false
) {
  lastOverlayState = {
    lat,
    lon,
    radiusMeters,
    places,
    pinnedPlace,
    pulsingId,
    showRadiusCircle,
    pulseOrigin,
  };
  if (!mapInstance || !window.maplibregl) {
    return;
  }

  ensureRadarLayers(fromStyleLoad);
  const source = mapInstance.getSource(RADAR_SOURCE_ID);
  if (source) {
    source.setData(
      showRadiusCircle
        ? createCircleGeoJSON(lon, lat, radiusMeters)
        : { type: "FeatureCollection", features: [] }
    );
  }

  // Marcador de origen del radar (arrastrable)
  if (!originMarker) {
    originMarker = new window.maplibregl.Marker({
      color: "#8B1E24",
      draggable: true,
    })
      .setLngLat([lon, lat])
      .addTo(mapInstance);

    originMarker.on("dragend", () => {
      const lngLat = originMarker.getLngLat();
      const radius = lastOverlayState?.radiusMeters ?? 100;
      const sourceEl = mapInstance.getSource(RADAR_SOURCE_ID);
      if (sourceEl) {
        sourceEl.setData(createCircleGeoJSON(lngLat.lng, lngLat.lat, radius));
      }
      for (const cb of originDragListeners) {
        cb({ lat: lngLat.lat, lon: lngLat.lng });
      }
    });
  } else {
    originMarker.setLngLat([lon, lat]);
  }
  originMarker.getElement()?.classList.toggle("mv-origin-pulsing", Boolean(pulseOrigin));

  // Marcadores de lugares encontrados (incluyendo lugar buscado aunque su capa esté filtrada)
  clearResultMarkers();
  const renderPlaces = Array.isArray(places) ? [...places] : [];
  if (
    pinnedPlace &&
    !renderPlaces.some((p) => String(p?.id ?? "") === String(pinnedPlace.id ?? ""))
  ) {
    renderPlaces.push(pinnedPlace);
  }

  for (const item of renderPlaces) {
    const coords = extractCoordinates(item);
    if (!coords) {
      continue;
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
        return text.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
      }
      return text;
    };

    const name = item.nombre || item.name || item.stop_name || "Lugar";
    const subtipo =
      item.subtipo && item.subtipo !== "No disponible" ? item.subtipo : "";
    const category = [formatCapaLabel(item.categoria || item.category || item.capa || ""), subtipo]
      .filter(Boolean)
      .join(" · ");
    const sestiere = item.sestiere_oficial || "";
    const address = item.direccion || "";
    const dist =
      typeof item.distancia_metros === "number"
        ? `${Math.round(item.distancia_metros)} m`
        : "";

    const popupNode = document.createElement("div");
    const titleEl = document.createElement("strong");
    titleEl.textContent = name;
    popupNode.appendChild(titleEl);

    if (category) {
      const catEl = document.createElement("div");
      catEl.textContent = category;
      popupNode.appendChild(catEl);
    }

    if (address) {
      const addrEl = document.createElement("div");
      addrEl.textContent = address;
      popupNode.appendChild(addrEl);
    }

    if (sestiere || dist) {
      const metaEl = document.createElement("div");
      metaEl.textContent = [sestiere, dist].filter(Boolean).join(" · ");
      popupNode.appendChild(metaEl);
    }

    const horarioText = String(item.horario || "").trim();
    if (horarioText && horarioText.toLowerCase() !== "no disponible") {
      const hourEl = document.createElement("div");
      hourEl.className = "map-popup-meta";
      hourEl.textContent = `Horario: ${horarioText}`;
      popupNode.appendChild(hourEl);
    }

    const notesText = getLocalizedNotaHistorica(item);
    if (notesText) {
      const notesEl = document.createElement("p");
      notesEl.className = "map-popup-notes";
      notesEl.textContent = notesText;
      popupNode.appendChild(notesEl);
    }

    const wikiUrl = getLocalizedWikipediaUrl(item);
    const paoloPhoto = !wikiUrl ? getPaoloMontiPhoto(item) : null;
    if (paoloPhoto) {
      const imgEl = document.createElement("img");
      imgEl.className = "map-popup-thumb";
      imgEl.src = paoloPhoto.thumbUrl;
      imgEl.alt = name;
      imgEl.loading = "lazy";
      popupNode.prepend(imgEl);
    }

    const actionsRow = document.createElement("div");
    actionsRow.className = "map-popup-actions";

    const dirBtn = document.createElement("button");
    dirBtn.type = "button";
    dirBtn.className = "map-popup-btn map-popup-btn--route";
    dirBtn.textContent = t("route.directions");
    dirBtn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      closeAllResultPopups();
      for (const cb of directionsListeners) {
        cb(item, coords);
      }
    });
    actionsRow.appendChild(dirBtn);

    const officialUrl = normalizeExternalUrl(item.enlace_reserva);
    if (officialUrl) {
      const linkEl = document.createElement("a");
      linkEl.className = "map-popup-btn";
      linkEl.href = officialUrl;
      linkEl.target = "_blank";
      linkEl.rel = "noopener noreferrer";
      linkEl.textContent = getExternalLinkLabel(officialUrl, "Web oficial ↗", t("lodging.reviews"));
      actionsRow.appendChild(linkEl);
    }

    if (item?.capa === "alojamiento") {
      const bookingUrl = buildBookingSearchUrl(item);
      if (bookingUrl) {
        const bEl = document.createElement("a");
        bEl.className = "map-popup-btn";
        bEl.href = bookingUrl;
        bEl.target = "_blank";
        bEl.rel = "noopener noreferrer";
        bEl.textContent = "Booking ↗";
        actionsRow.appendChild(bEl);
      }
      const googleUrl = buildGoogleMapsSearchUrl(item);
      if (googleUrl) {
        const gEl = document.createElement("a");
        gEl.className = "map-popup-btn";
        gEl.href = googleUrl;
        gEl.target = "_blank";
        gEl.rel = "noopener noreferrer";
        gEl.textContent = "Google ↗";
        actionsRow.appendChild(gEl);
      }
    }

    if (wikiUrl) {
      const wikiEl = document.createElement("a");
      wikiEl.className = "map-popup-btn map-popup-btn--wiki";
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
      cvEl.className = "map-popup-btn";
      cvEl.href = conoscereUrl;
      cvEl.target = "_blank";
      cvEl.rel = "noopener noreferrer";
      cvEl.textContent = "Conoscere Venezia ↗";
      actionsRow.appendChild(cvEl);
    }

    if (paoloPhoto) {
      if (paoloPhoto.commonsUrl) {
        const creditLink = document.createElement("a");
        creditLink.className = "map-popup-btn";
        creditLink.href = paoloPhoto.commonsUrl;
        creditLink.target = "_blank";
        creditLink.rel = "noopener noreferrer";
        creditLink.textContent = `Foto: ${paoloPhoto.atribucion} ↗`;
        actionsRow.appendChild(creditLink);
      } else {
        const creditSpan = document.createElement("span");
        creditSpan.className = "map-popup-meta";
        creditSpan.textContent = `Foto: ${paoloPhoto.atribucion}`;
        actionsRow.appendChild(creditSpan);
      }
    }

    const phoneVal = String(item.telefono || "").trim();
    if (phoneVal) {
      const telEl = document.createElement("a");
      telEl.className = "map-popup-btn";
      telEl.href = `tel:${phoneVal.replace(/\s+/g, "")}`;
      telEl.textContent = `Tel: ${phoneVal}`;
      actionsRow.appendChild(telEl);
    }

    const emailVal = String(item.email || "").trim();
    if (emailVal) {
      const mailEl = document.createElement("a");
      mailEl.className = "map-popup-btn";
      mailEl.href = `mailto:${emailVal}`;
      mailEl.textContent = emailVal;
      actionsRow.appendChild(mailEl);
    }

    if (actionsRow.childNodes.length > 0) {
      popupNode.appendChild(actionsRow);
    }

    const popup = new window.maplibregl.Popup({
      offset: 28,
      closeOnClick: true,
    }).setDOMContent(popupNode);

    if (wikiUrl) {
      popupWikiMeta.set(popup, { popupNode, wikiUrl, name });
    }

    const isPulsing =
      pulsingId !== null &&
      pulsingId !== undefined &&
      String(item.id) === String(pulsingId);
    const markerEl = createCapaMarkerElement(resolveIconKeyForItem(item), isPulsing);
    if (isPulsing) {
      markerEl.classList.add("is-pulsing");
      markerEl.style.zIndex = "25";
    }
    markerEl.title = name;

    const marker = new window.maplibregl.Marker({
      element: markerEl,
      anchor: "center",
    })
      .setLngLat([coords.lon, coords.lat])
      .addTo(mapInstance);

    markerEl.addEventListener("mouseenter", () => {
      if (!markerEl.classList.contains("is-pulsing")) {
        markerEl.style.zIndex = "12";
      }
    });
    markerEl.addEventListener("mouseleave", () => {
      if (
        !markerEl.classList.contains("is-highlighted") &&
        !markerEl.classList.contains("is-pulsing")
      ) {
        markerEl.style.zIndex = "";
      }
    });

    markerEl.addEventListener("click", (event) => {
      event.stopPropagation();
      openPopupAt(popup, coords, item.id);
      for (const cb of resultClickListeners) {
        cb(item);
      }
    });

    resultMarkers.push(marker);
    if (item.id !== undefined && item.id !== null) {
      resultMarkersById.set(String(item.id), { marker, popup, coords });
    }
  }

  renderRadarVaporettoStops({ lat, lon, radiusMeters });
}

export function refreshRadarOverlayPopups() {
  const prevOpenId = activeResultPopup?.isOpen?.() ? activeResultPopupId : null;
  if (lastOverlayState) {
    drawRadarOverlay(lastOverlayState);
    if (prevOpenId !== null) {
      openResultPopupById(prevOpenId);
    }
  }
  refreshOpenWikiDrawer();
}

export function getMap() {
  return mapInstance;
}

let cachedFloodZones = null;
let floodEventsBound = false;

/**
 * Muestra zonas clave potencialmente afectadas en el mapa principal solo cuando
 * la marea actual >= 80 cm ZMPS. Por debajo de 80 cm limpia la capa para no saturar.
 */
export async function renderFloodAlertZones(tideCm) {
  if (!mapInstance) return { affected: 0, borderline: 0 };

  const sourceId = "flood-alert-zones-src";
  const layerId = "flood-alert-zones-layer";
  const level = Number(tideCm);

  const clearLayer = () => {
    if (mapInstance.getSource(sourceId)) {
      mapInstance.getSource(sourceId).setData({ type: "FeatureCollection", features: [] });
    }
  };

  if (!Number.isFinite(level) || level < 80) {
    clearLayer();
    return { affected: 0, borderline: 0 };
  }

  try {
    if (!cachedFloodZones) {
      const resp = await fetch("./data/cotas_venecia.json");
      if (!resp.ok) return { affected: 0, borderline: 0 };
      const json = await resp.json();
      cachedFloodZones = Array.isArray(json.puntos) ? json.puntos : [];
    }
  } catch {
    return { affected: 0, borderline: 0 };
  }

  const features = [];
  let affected = 0;
  let borderline = 0;

  for (const z of cachedFloodZones) {
    const margin = Number(z.cota_zmps_cm) - level;
    if (margin > 15) continue;
    const isFlood = margin <= 0;
    if (isFlood) affected += 1;
    else borderline += 1;

    features.push({
      type: "Feature",
      geometry: { type: "Point", coordinates: [z.lon, z.lat] },
      properties: {
        nombre: z.nombre,
        sestiere: z.sestiere || z.tipo || "",
        cota_zmps_cm: z.cota_zmps_cm,
        margin,
        estado: isFlood ? "flood" : "warn",
      },
    });
  }

  const geojson = { type: "FeatureCollection", features };

  const applyToMap = () => {
    if (mapInstance.getSource(sourceId)) {
      mapInstance.getSource(sourceId).setData(geojson);
    } else {
      mapInstance.addSource(sourceId, { type: "geojson", data: geojson });
      mapInstance.addLayer({
        id: layerId,
        type: "circle",
        source: sourceId,
        paint: {
          "circle-radius": ["case", ["==", ["get", "estado"], "flood"], 13, 10],
          "circle-color": ["case", ["==", ["get", "estado"], "flood"], "#c82333", "#e68a00"],
          "circle-opacity": 0.28,
          "circle-stroke-width": 2,
          "circle-stroke-color": ["case", ["==", ["get", "estado"], "flood"], "#9b1c24", "#b35c00"],
        },
      });
    }

    if (!floodEventsBound) {
      floodEventsBound = true;
      mapInstance.on("mouseenter", layerId, () => {
        mapInstance.getCanvas().style.cursor = "pointer";
      });
      mapInstance.on("mouseleave", layerId, () => {
        mapInstance.getCanvas().style.cursor = "";
      });
      mapInstance.on("click", layerId, (e) => {
        const feat = e.features?.[0];
        if (!feat) return;
        const p = feat.properties;
        const coords = feat.geometry.coordinates.slice();
        const marginNum = Number(p.margin);
        const statusTxt =
          marginNum <= 0
            ? `Posible agua (~${Math.abs(marginNum)} cm)`
            : `Al límite (+${marginNum} cm sobre agua)`;

        new maplibregl.Popup({ closeButton: true, maxWidth: "260px" })
          .setLngLat(coords)
          .setHTML(`
            <div class="marea-popup">
              <strong>⚠ ${escapeHtml(p.nombre)}</strong>
              <div class="marea-popup-meta">${escapeHtml(p.sestiere)} · Cota orientativa +${p.cota_zmps_cm} cm</div>
              <div>${statusTxt}</div>
              <div style="margin-top:6px;"><a href="mareas.html" style="color:#8b1e24;font-weight:600;">Abrir simulador de mareas ↗</a></div>
            </div>
          `)
          .addTo(mapInstance);
      });
    }
  };

  if (mapInstance.isStyleLoaded()) {
    applyToMap();
  } else {
    mapInstance.once("load", applyToMap);
  }

  return { affected, borderline };
}
