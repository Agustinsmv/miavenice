/**
 * Mapa y filtros multiselección de servicios útiles (`./data/servicios_venecia.json`).
 */

import { MAP_DEFAULTS } from "./config.js";
import { applyTranslations, getCurrentLang, t } from "./i18n.js";
import "./helpModal.js";

const DEFAULT_ACTIVE_CATS = ["farmacias", "fuentes", "banos", "reciclaje"];
const USER_POS_STORAGE_KEY = "miavenice_servicios_user_pos";
const RADIUS_MODE_STORAGE_KEY = "miavenice_servicios_radius_100m";
const RADIUS_METERS = 100;
const DEFAULT_USER_POS = {
  lat: MAP_DEFAULTS.center[1],
  lon: MAP_DEFAULTS.center[0],
};

const CATEGORY_SPECS = {
  farmacias: { label: "Farmacias", color: "#8B1E24", short: "Rx" },
  fuentes: { label: "Fuentes de agua", color: "#1B7A8C", short: "H2O" },
  banos: { label: "Baños públicos", color: "#2C5282", short: "WC" },
  reciclaje: { label: "Reciclaje / Veritas", color: "#4D7C4D", short: "R" },
  puentes_accesibles: { label: "Puentes accesibles", color: "#3D5A73", short: "PA" },
  traghetti: { label: "Traghetti", color: "#1B4D5C", short: "TR" },
  vaporetto: { label: "Vaporetto", color: "#0F4C5C", short: "V" },
  correos: { label: "Correos", color: "#C59B27", short: "PT" },
  cajeros: { label: "Cajeros / Bancos", color: "#4A5568", short: "€" },
  lavanderias: { label: "Lavanderías", color: "#5B6E91", short: "L" },
  consignas: { label: "Consignas", color: "#7C5230", short: "B" },
  tabaccherie: { label: "Tabacos", color: "#6D213C", short: "T" },
  ambulatorios: { label: "Ambulatorios", color: "#B83227", short: "+" },
  info_turistica: { label: "Info turística", color: "#1F4E5F", short: "i" },
  buzones: { label: "Buzones", color: "#B7791F", short: "✉" },
  dae: { label: "Desfibriladores (DAE)", color: "#9B2C2C", short: "♥" },
  wifi: { label: "Wi-Fi público", color: "#2B6CB0", short: "W" },
};

const ZONE_LABELS = {
  centro_historico: "Centro histórico",
  islas: "Islas",
  tierra_firme: "Tierra firme",
};

const AUDIT_FLAG_LABELS = {
  generic_name: "Nombre genérico",
  missing_address: "Dirección incompleta",
  numeric_only_address: "Solo número cívico",
  missing_source: "Sin fuente declarada",
};

let leafletMap = null;
let routeLayerGroup = null;
let markersLayerGroup = null;
let userMarker = null;
let radiusCircle = null;
let activeRouteAbortController = null;
let activeRouteState = null;
let lastVisibleCount = 0;
let isPlaceMode = false;
let allServices = [];

function getCategoryLabel(catKey) {
  const key = `servicios.cat.${catKey}`;
  const translated = t(key);
  if (translated !== key) {
    return translated;
  }
  return CATEGORY_SPECS[catKey]?.label || catKey;
}

function getZoneLabel(zoneKey) {
  if (!zoneKey) {
    return "";
  }
  const key = `servicios.zone.${zoneKey}`;
  const translated = t(key);
  if (translated !== key) {
    return translated;
  }
  return ZONE_LABELS[zoneKey] || zoneKey;
}

function getAuditFlagLabel(flagKey) {
  const key = `servicios.audit.${flagKey}`;
  const translated = t(key);
  if (translated !== key) {
    return translated;
  }
  return AUDIT_FLAG_LABELS[flagKey] || flagKey;
}
const activeCategories = new Set(DEFAULT_ACTIVE_CATS);
let activeZona = "";
let onlyVerified = false;
let userPos = loadSavedUserPos();
let isRadius100Active = loadSavedRadiusMode();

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

function loadSavedUserPos() {
  try {
    const raw = localStorage.getItem(USER_POS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      const lat = Number(parsed?.lat);
      const lon = Number(parsed?.lon);
      if (Number.isFinite(lat) && Number.isFinite(lon)) {
        return { lat, lon };
      }
    }
  } catch {
    // Ignorar errores de almacenamiento
  }
  return { ...DEFAULT_USER_POS };
}

function saveUserPos(pos) {
  userPos = { lat: pos.lat, lon: pos.lon };
  try {
    localStorage.setItem(USER_POS_STORAGE_KEY, JSON.stringify(userPos));
  } catch {
    // Ignorar errores de almacenamiento
  }
}

function loadSavedRadiusMode() {
  try {
    return localStorage.getItem(RADIUS_MODE_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function saveRadiusMode(active) {
  isRadius100Active = Boolean(active);
  try {
    localStorage.setItem(RADIUS_MODE_STORAGE_KEY, isRadius100Active ? "1" : "0");
  } catch {
    // Ignorar errores de almacenamiento
  }
}

function escapeHtml(raw) {
  return String(raw || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function syncUrlState() {
  if (!window.history?.replaceState) {
    return;
  }
  const params = new URLSearchParams();
  if (activeCategories.size > 0) {
    params.set("cats", Array.from(activeCategories).join(","));
  }
  if (activeZona) {
    params.set("zona", activeZona);
  }
  if (onlyVerified) {
    params.set("verified", "1");
  }
  const qs = params.toString();
  const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
  window.history.replaceState(null, "", nextUrl);
}

function readInitialFiltersFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const catsParam = params.get("cats");
  if (catsParam !== null) {
    activeCategories.clear();
    for (const c of catsParam.split(",")) {
      const clean = c.trim();
      if (clean && CATEGORY_SPECS[clean]) {
        activeCategories.add(clean);
      }
    }
  }
  const zonaParam = (params.get("zona") || "").trim();
  if (ZONE_LABELS[zonaParam]) {
    activeZona = zonaParam;
  }
  onlyVerified = params.get("verified") === "1";

  const toggle = document.getElementById("servicios-verified-toggle");
  if (toggle) {
    toggle.checked = onlyVerified;
  }
  document.querySelectorAll("#servicios-zona-filter .profile-chip[data-zona]").forEach((btn) => {
    btn.classList.toggle("is-active", (btn.dataset.zona || "") === activeZona);
  });
}

function getCategoryCountsForZone() {
  const counts = {};
  for (const key of Object.keys(CATEGORY_SPECS)) {
    counts[key] = 0;
  }
  for (const srv of allServices) {
    if (activeZona && srv.zona !== activeZona) {
      continue;
    }
    if (onlyVerified && !srv.verified) {
      continue;
    }
    if (
      isRadius100Active &&
      haversineMeters(userPos.lat, userPos.lon, Number(srv.lat), Number(srv.lon)) > RADIUS_METERS
    ) {
      continue;
    }
    if (counts[srv.categoria] !== undefined) {
      counts[srv.categoria] += 1;
    }
  }
  return counts;
}

function getGlobalTotalForCategory(catKey) {
  return allServices.filter((s) => s.categoria === catKey).length;
}

function renderCategoryChips() {
  const container = document.getElementById("servicios-cat-filter");
  if (!container) {
    return;
  }
  container.innerHTML = "";
  const zoneCounts = getCategoryCountsForZone();

  for (const [catKey, spec] of Object.entries(CATEGORY_SPECS)) {
    const globalTotal = getGlobalTotalForCategory(catKey);
    const count = zoneCounts[catKey] || 0;
    const isUnavailable = globalTotal === 0;
    const isActive = !isUnavailable && activeCategories.has(catKey);

    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = `layer-chip${isActive ? " is-active" : ""}${isUnavailable ? " is-unavailable" : ""}`;
    chip.dataset.cat = catKey;
    chip.disabled = isUnavailable;
    chip.setAttribute("aria-pressed", String(isActive));

    if (isActive) {
      chip.style.backgroundColor = spec.color;
      chip.style.borderColor = spec.color;
      chip.style.color = "#FAF7F2";
    }

    const dot = document.createElement("span");
    dot.className = "servicios-chip-dot";
    dot.style.backgroundColor = isUnavailable ? "#999999" : spec.color;
    chip.appendChild(dot);

    const label = getCategoryLabel(catKey);
    const text = document.createElement("span");
    text.textContent = isUnavailable
      ? `${label} (${t("servicios.pending")})`
      : `${label} (${count})`;
    chip.appendChild(text);

    if (!isUnavailable) {
      chip.addEventListener("click", () => {
        if (activeCategories.has(catKey)) {
          activeCategories.delete(catKey);
        } else {
          activeCategories.add(catKey);
        }
        clearRoute();
        syncUrlState();
        renderCategoryChips();
        renderMarkers();
      });
    }

    container.appendChild(chip);
  }
}

function createServicePopupElement(srv) {
  const spec = CATEGORY_SPECS[srv.categoria] || { label: srv.categoria, color: "#1B4D5C" };
  const wrap = document.createElement("div");
  wrap.className = "srv-popup";

  const top = document.createElement("div");
  top.className = "srv-popup-top";

  const badge = document.createElement("span");
  badge.className = "srv-popup-cat";
  badge.style.backgroundColor = spec.color;
  badge.textContent = getCategoryLabel(srv.categoria);
  top.appendChild(badge);

  const title = document.createElement("strong");
  title.textContent = srv.nombre || "Servicio";
  top.appendChild(title);
  wrap.appendChild(top);

  const metaLines = [];
  const zoneLabel = getZoneLabel(srv.zona);
  if (zoneLabel || srv.direccion) {
    metaLines.push([zoneLabel, srv.direccion].filter(Boolean).join(" · "));
  }
  if (srv.horario_nota) {
    metaLines.push(`${t("servicios.popup.hours")}: ${srv.horario_nota}`);
  }
  if (srv.fuente) {
    metaLines.push(`${t("servicios.popup.source")}: ${srv.fuente}`);
  }

  for (const line of metaLines) {
    const div = document.createElement("div");
    div.className = "srv-popup-meta";
    div.textContent = line;
    wrap.appendChild(div);
  }

  if (srv.meta && typeof srv.meta === "object") {
    const metaBox = document.createElement("div");
    metaBox.className = "srv-popup-extra";
    const extraLines = [];
    if (srv.meta.tarifa_eur !== undefined && srv.meta.tarifa_eur !== null) {
      extraLines.push(`${t("servicios.popup.fare")}: €${Number(srv.meta.tarifa_eur).toFixed(2)}`);
    }
    if (typeof srv.meta.accesible_pmr === "boolean") {
      extraLines.push(
        `${t("servicios.popup.pmr")}: ${srv.meta.accesible_pmr ? t("servicios.popup.yes") : t("servicios.popup.no")}`
      );
    }
    if (srv.meta.tipo_accesibilidad) {
      extraLines.push(`${t("servicios.popup.access")}: ${srv.meta.tipo_accesibilidad}`);
    }
    if (srv.meta.tarifa_visitante_eur !== undefined || srv.meta.tarifa_noialtri_eur !== undefined) {
      const vis = srv.meta.tarifa_visitante_eur !== undefined ? `€${Number(srv.meta.tarifa_visitante_eur).toFixed(2)}` : "—";
      const noi = srv.meta.tarifa_noialtri_eur !== undefined ? `€${Number(srv.meta.tarifa_noialtri_eur).toFixed(2)}` : "—";
      extraLines.push(`${t("servicios.popup.visitorFare")}: ${vis} · Noialtri: ${noi}`);
    }
    if (srv.meta.notas_marea) {
      extraLines.push(`${t("servicios.popup.tide")}: ${srv.meta.notas_marea}`);
    }
    if (srv.meta.notas) {
      extraLines.push(srv.meta.notas);
    }
    for (const extra of extraLines) {
      const el = document.createElement("div");
      el.textContent = extra;
      metaBox.appendChild(el);
    }
    if (extraLines.length > 0) {
      wrap.appendChild(metaBox);
    }
  }

  if (srv.verified === false && Array.isArray(srv.audit_flags) && srv.audit_flags.length > 0) {
    const warn = document.createElement("div");
    warn.className = "srv-popup-warn";
    const readable = srv.audit_flags.map((f) => getAuditFlagLabel(f)).join(", ");
    warn.textContent = `${t("servicios.popup.unverified")}: ${readable}`;
    wrap.appendChild(warn);
  }

  const actions = document.createElement("div");
  actions.className = "srv-popup-actions";

  const coordStr = `${srv.lat}, ${srv.lon}`;
  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "srv-popup-btn";
  copyBtn.textContent = t("servicios.popup.copyCoords");
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(coordStr);
      copyBtn.textContent = t("servicios.popup.copied");
      setTimeout(() => {
        copyBtn.textContent = t("servicios.popup.copyCoords");
      }, 1500);
    } catch {
      copyBtn.textContent = coordStr;
    }
  });
  actions.appendChild(copyBtn);

  const routeBtn = document.createElement("button");
  routeBtn.type = "button";
  routeBtn.className = "srv-popup-btn srv-popup-route-btn";
  routeBtn.textContent = t("servicios.popup.directions");
  routeBtn.addEventListener("click", () => {
    calculateWalkingRoute(srv);
  });
  actions.appendChild(routeBtn);

  const centerBtn = document.createElement("button");
  centerBtn.type = "button";
  centerBtn.className = "srv-popup-btn";
  centerBtn.textContent = t("servicios.popup.center");
  centerBtn.addEventListener("click", () => {
    leafletMap?.setView([srv.lat, srv.lon], 17);
  });
  actions.appendChild(centerBtn);

  if (srv.categoria === "vaporetto") {
    const rawId = String(srv.id || "");
    const stopId = rawId.startsWith("gtfs-stop-") ? rawId.slice("gtfs-stop-".length) : "";
    const linesLink = document.createElement("a");
    linesLink.className = "srv-popup-btn srv-popup-vaporetto-link";
    linesLink.href = stopId ? `vaporetto.html?stop=${encodeURIComponent(stopId)}` : "vaporetto.html";
    linesLink.target = "_blank";
    linesLink.rel = "noopener noreferrer";
    linesLink.textContent = t("servicios.popup.viewLines");
    actions.appendChild(linesLink);
  }

  wrap.appendChild(actions);
  return wrap;
}

function renderMarkers({ shouldFitBounds = true } = {}) {
  if (!markersLayerGroup || !window.L) {
    return;
  }
  leafletMap?.closePopup();
  markersLayerGroup.clearLayers();

  const visible = allServices.filter((srv) => {
    if (!activeCategories.has(srv.categoria)) {
      return false;
    }
    if (activeZona && srv.zona !== activeZona) {
      return false;
    }
    if (onlyVerified && !srv.verified) {
      return false;
    }
    const lat = Number(srv.lat);
    const lon = Number(srv.lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      return false;
    }
    if (isRadius100Active && haversineMeters(userPos.lat, userPos.lon, lat, lon) > RADIUS_METERS) {
      return false;
    }
    return true;
  });

  lastVisibleCount = visible.length;

  const countEl = document.getElementById("servicios-count");
  if (countEl) {
    countEl.textContent = String(visible.length);
  }

  syncRadiusBadge();

  const emptyEl = document.getElementById("servicios-empty");
  if (emptyEl) {
    emptyEl.hidden = visible.length > 0;
  }

  const bounds = window.L.latLngBounds([]);
  for (const srv of visible) {
    const spec = CATEGORY_SPECS[srv.categoria] || { color: "#1B4D5C", short: "•" };
    const icon = window.L.divIcon({
      className: "mv-srv-pin-wrap",
      html: `<span class="mv-srv-pin" style="background:${spec.color};">${escapeHtml(spec.short)}</span>`,
      iconSize: [24, 24],
      iconAnchor: [12, 12],
    });

    const marker = window.L.marker([srv.lat, srv.lon], { icon });
    marker._srvData = srv;
    marker.bindPopup(() => createServicePopupElement(srv), { maxWidth: 320 });
    marker.addTo(markersLayerGroup);
    bounds.extend([srv.lat, srv.lon]);
  }

  if (shouldFitBounds && visible.length > 0 && bounds.isValid() && leafletMap) {
    leafletMap.fitBounds(bounds, { padding: [36, 36], maxZoom: 16 });
  }
}

function initLeafletMap() {
  if (!window.L) {
    return;
  }
  leafletMap = window.L.map("servicios-map", {
    center: [MAP_DEFAULTS.center[1], MAP_DEFAULTS.center[0]],
    zoom: 15,
    minZoom: 10,
    maxZoom: 18,
  });

  window.L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, DeLorme, NAVTEQ, TomTom",
      maxZoom: 18,
    }
  ).addTo(leafletMap);

  if (!leafletMap.getPane("routePane")) {
    const routePane = leafletMap.createPane("routePane");
    routePane.style.zIndex = "450";
  }
  routeLayerGroup = window.L.layerGroup().addTo(leafletMap);
  markersLayerGroup = window.L.layerGroup().addTo(leafletMap);
  initUserMarkerAndCircle();
}

function formatRouteDistance(meters) {
  if (!Number.isFinite(meters)) {
    return "";
  }
  return meters >= 1000 ? `${(meters / 1000).toFixed(2)} km` : `${Math.round(meters)} m`;
}

function syncRadiusBadge() {
  const radiusBadge = document.getElementById("servicios-radius-badge");
  if (!radiusBadge) {
    return;
  }
  radiusBadge.hidden = !isRadius100Active;
  if (isRadius100Active) {
    radiusBadge.textContent = `${t("servicios.radiusBadge")}: ${lastVisibleCount}`;
  }
}

function formatWalkingMinutes(seconds, fallbackMeters) {
  const unit = t("servicios.walkMin");
  if (Number.isFinite(seconds) && seconds > 0) {
    return `${Math.max(1, Math.round(seconds / 60))} ${unit}`;
  }
  if (Number.isFinite(fallbackMeters) && fallbackMeters >= 0) {
    return `~${Math.max(1, Math.round(fallbackMeters / 75))} ${unit}`;
  }
  return "";
}

function updateRouteBar({ dest = "", metrics = "", visible = false, isFallback = false } = {}) {
  const bar = document.getElementById("servicios-route-bar");
  const destEl = document.getElementById("servicios-route-dest");
  const metricsEl = document.getElementById("servicios-route-metrics");
  if (!bar || !destEl || !metricsEl) {
    return;
  }
  destEl.textContent = dest;
  metricsEl.textContent = metrics;
  bar.classList.toggle("is-fallback", Boolean(isFallback));
  bar.hidden = !visible;
}

function renderActiveRouteBar() {
  if (!activeRouteState) {
    return;
  }
  const { directMeters, item } = activeRouteState;
  const distStr = formatRouteDistance(directMeters);
  const timeStr = formatWalkingMinutes(null, directMeters);
  updateRouteBar({
    dest: item?.nombre || t("servicios.destFallback"),
    metrics: `${distStr} · ${timeStr} (${t("servicios.routeFallback")})`,
    visible: true,
    isFallback: true,
  });
}

function clearRoute() {
  if (activeRouteAbortController) {
    activeRouteAbortController.abort();
    activeRouteAbortController = null;
  }
  activeRouteState = null;
  routeLayerGroup?.clearLayers();
  updateRouteBar({ visible: false });
}

function ensureRouteLayer() {
  if (!leafletMap || !window.L) {
    return false;
  }
  if (!leafletMap.getPane("routePane")) {
    const routePane = leafletMap.createPane("routePane");
    routePane.style.zIndex = "450";
  }
  if (!routeLayerGroup) {
    routeLayerGroup = window.L.layerGroup().addTo(leafletMap);
  } else if (!leafletMap.hasLayer(routeLayerGroup)) {
    routeLayerGroup.addTo(leafletMap);
  }
  return true;
}

function syncPlaceModeUI() {
  const placeBtn = document.getElementById("servicios-place-btn");
  if (placeBtn) {
    placeBtn.classList.toggle("is-active", isPlaceMode);
    placeBtn.setAttribute("aria-pressed", String(isPlaceMode));
    placeBtn.textContent = isPlaceMode ? t("servicios.placeBtnActive") : t("servicios.placeBtn");
  }
  const mapEl = document.getElementById("servicios-map");
  if (mapEl) {
    mapEl.classList.toggle("servicios-map-placing", isPlaceMode);
  }
}

function setPlaceMode(enabled) {
  isPlaceMode = Boolean(enabled);
  syncPlaceModeUI();
}

function moveUserPosition(lat, lon) {
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
    return;
  }
  saveUserPos({ lat, lon });
  userMarker?.setLatLng([userPos.lat, userPos.lon]);
  syncRadiusCircle();
  if (isRadius100Active) {
    renderCategoryChips();
    renderMarkers({ shouldFitBounds: false });
  }
  if (activeRouteState?.item) {
    const item = activeRouteState.item;
    const origin = { lat: Number(userPos.lat), lon: Number(userPos.lon) };
    const dest = { lat: Number(item.lat), lon: Number(item.lon) };
    if (Number.isFinite(dest.lat) && Number.isFinite(dest.lon)) {
      routeLayerGroup?.clearLayers();
      drawFallbackRoute(origin, dest, item, { shouldFitBounds: false });
    }
  }
}

function drawFallbackRoute(origin, dest, item, { shouldFitBounds = true } = {}) {
  if (!ensureRouteLayer()) {
    return;
  }
  const directMeters = haversineMeters(origin.lat, origin.lon, dest.lat, dest.lon);
  console.log("[servicios] drawFallbackRoute", {
    origin,
    dest,
    destName: item?.nombre || t("servicios.destFallback"),
    directMeters: Math.round(directMeters),
    hasRoutePane: Boolean(leafletMap?.getPane("routePane")),
    hasRouteLayerGroup: Boolean(leafletMap?.hasLayer(routeLayerGroup)),
  });

  const fallbackLine = window.L.polyline(
    [
      [origin.lat, origin.lon],
      [dest.lat, dest.lon],
    ],
    {
      pane: "routePane",
      color: "#8B1E24",
      weight: 4,
      opacity: 0.9,
      dashArray: "6 8",
    }
  ).addTo(routeLayerGroup);
  fallbackLine.bringToFront();

  if (shouldFitBounds && leafletMap) {
    const bounds = fallbackLine.getBounds();
    bounds.extend([origin.lat, origin.lon]);
    bounds.extend([dest.lat, dest.lon]);
    if (bounds.isValid()) {
      leafletMap.fitBounds(bounds, { padding: [52, 52], maxZoom: 19 });
    }
  }
  activeRouteState = { directMeters, item };
  renderActiveRouteBar();
}

function calculateWalkingRoute(srv) {
  if (!ensureRouteLayer()) {
    return;
  }
  const origin = { lat: Number(userPos.lat), lon: Number(userPos.lon) };
  const dest = { lat: Number(srv.lat), lon: Number(srv.lon) };
  if (
    !Number.isFinite(origin.lat) ||
    !Number.isFinite(origin.lon) ||
    !Number.isFinite(dest.lat) ||
    !Number.isFinite(dest.lon)
  ) {
    console.warn("[servicios] Coordenadas inválidas para calcular ruta:", { origin, dest, srv });
    return;
  }

  console.log("[servicios] calculateWalkingRoute (Opción B - línea recta)", {
    origin,
    dest,
    destName: srv.nombre || t("servicios.destFallback"),
  });

  clearRoute();
  leafletMap.closePopup();
  drawFallbackRoute(origin, dest, srv);
}

function syncRadiusCircle() {
  if (!leafletMap || !window.L) {
    return;
  }
  if (isRadius100Active) {
    if (!radiusCircle) {
      radiusCircle = window.L.circle([userPos.lat, userPos.lon], {
        radius: RADIUS_METERS,
        color: "#8B1E24",
        weight: 2,
        opacity: 0.85,
        fillColor: "#1B4D5C",
        fillOpacity: 0.14,
      }).addTo(leafletMap);
    } else {
      radiusCircle.setLatLng([userPos.lat, userPos.lon]);
    }
  } else if (radiusCircle) {
    radiusCircle.remove();
    radiusCircle = null;
  }
}

function syncRadiusControlsUI() {
  const radiusBtn = document.getElementById("servicios-radius-btn");
  if (radiusBtn) {
    radiusBtn.classList.toggle("is-active", isRadius100Active);
    radiusBtn.setAttribute("aria-pressed", String(isRadius100Active));
  }
}

function initUserMarkerAndCircle() {
  if (!leafletMap || !window.L) {
    return;
  }
  const userIcon = window.L.divIcon({
    className: "mv-user-pin-wrap",
    html: '<span class="mv-user-pin" title="Mi posición (arrástrame)"></span>',
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });

  userMarker = window.L.marker([userPos.lat, userPos.lon], {
    draggable: true,
    icon: userIcon,
    zIndexOffset: 500,
  }).addTo(leafletMap);

  userMarker.on("dragend", () => {
    const ll = userMarker.getLatLng();
    moveUserPosition(ll.lat, ll.lng);
  });

  // Pulsación larga (Android) / clic derecho en escritorio para mover el marcador cómodamente
  leafletMap.on("contextmenu", (e) => {
    if (e?.latlng) {
      moveUserPosition(e.latlng.lat, e.latlng.lng);
    }
  });

  // Modo explícito "Colocar aquí" con un toque
  leafletMap.on("click", (e) => {
    if (isPlaceMode && e?.latlng) {
      moveUserPosition(e.latlng.lat, e.latlng.lng);
      setPlaceMode(false);
    }
  });

  syncRadiusCircle();
  syncRadiusControlsUI();
  syncPlaceModeUI();
}

function bindControls() {
  document.querySelectorAll("#servicios-zona-filter .profile-chip[data-zona]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeZona = btn.dataset.zona || "";
      document.querySelectorAll("#servicios-zona-filter .profile-chip[data-zona]").forEach((b) => {
        b.classList.toggle("is-active", b === btn);
      });
      clearRoute();
      syncUrlState();
      renderCategoryChips();
      renderMarkers();
    });
  });

  const verifiedToggle = document.getElementById("servicios-verified-toggle");
  verifiedToggle?.addEventListener("change", () => {
    onlyVerified = Boolean(verifiedToggle.checked);
    clearRoute();
    syncUrlState();
    renderCategoryChips();
    renderMarkers();
  });

  const radiusBtn = document.getElementById("servicios-radius-btn");
  radiusBtn?.addEventListener("click", () => {
    saveRadiusMode(true);
    syncRadiusControlsUI();
    syncRadiusCircle();
    leafletMap?.setView([userPos.lat, userPos.lon], 17);
    renderCategoryChips();
    renderMarkers({ shouldFitBounds: false });
  });

  const placeBtn = document.getElementById("servicios-place-btn");
  placeBtn?.addEventListener("click", () => {
    setPlaceMode(!isPlaceMode);
  });

  const gpsBtn = document.getElementById("servicios-gps-btn");
  gpsBtn?.addEventListener("click", () => {
    if (!navigator.geolocation) {
      console.info("[servicios] Geolocalización no soportada en este navegador.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        saveRadiusMode(true);
        syncRadiusControlsUI();
        moveUserPosition(pos.coords.latitude, pos.coords.longitude);
        leafletMap?.setView([userPos.lat, userPos.lon], 17);
      },
      (err) => {
        console.info("[servicios] GPS no disponible o denegado:", err.message);
      },
      { timeout: 6000 }
    );
  });

  const fullMapBtn = document.getElementById("servicios-fullmap-btn");
  fullMapBtn?.addEventListener("click", () => {
    clearRoute();
    saveRadiusMode(false);
    syncRadiusControlsUI();
    syncRadiusCircle();
    renderCategoryChips();
    renderMarkers({ shouldFitBounds: true });
  });

  const clearRouteBtn = document.getElementById("servicios-clear-route-btn");
  clearRouteBtn?.addEventListener("click", () => {
    clearRoute();
  });

  const clearBtn = document.getElementById("servicios-clear-btn");
  clearBtn?.addEventListener("click", () => {
    clearRoute();
    activeCategories.clear();
    for (const c of DEFAULT_ACTIVE_CATS) {
      activeCategories.add(c);
    }
    activeZona = "";
    onlyVerified = false;
    if (verifiedToggle) verifiedToggle.checked = false;
    document.querySelectorAll("#servicios-zona-filter .profile-chip[data-zona]").forEach((b) => {
      b.classList.toggle("is-active", (b.dataset.zona || "") === "");
    });
    syncUrlState();
    renderCategoryChips();
    renderMarkers();
  });

  document.querySelectorAll(".lang-btn[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTranslations(btn.getAttribute("data-lang"));
      renderCategoryChips();
      syncRadiusBadge();
      syncPlaceModeUI();
      renderActiveRouteBar();
      markersLayerGroup?.eachLayer((layer) => {
        if (layer.isPopupOpen?.() && layer._srvData) {
          layer.setPopupContent(createServicePopupElement(layer._srvData));
        }
      });
    });
  });
}

async function initServiciosPage() {
  applyTranslations(getCurrentLang());
  initLeafletMap();
  readInitialFiltersFromUrl();
  bindControls();

  try {
    const resp = await fetch("./data/servicios_venecia.json");
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    const data = await resp.json();
    allServices = Array.isArray(data) ? data : [];
    renderCategoryChips();
    if (isRadius100Active && leafletMap) {
      leafletMap.setView([userPos.lat, userPos.lon], 17);
      renderMarkers({ shouldFitBounds: false });
    } else if (activeZona) {
      renderMarkers({ shouldFitBounds: true });
    } else {
      renderMarkers({ shouldFitBounds: false });
    }
  } catch (err) {
    console.warn("[servicios] Error cargando servicios_venecia.json:", err.message);
    const emptyEl = document.getElementById("servicios-empty");
    if (emptyEl) {
      emptyEl.textContent = t("servicios.loadError");
      emptyEl.hidden = false;
    }
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initServiciosPage);
} else {
  initServiciosPage();
}
