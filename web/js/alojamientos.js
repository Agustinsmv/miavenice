/**
 * Vista de mapa completo y filtros multiselección para alojamientos de MiaVenice,
 * con la misma estética y controles que `servicios.html`.
 */

import { MAP_DEFAULTS, SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL } from "./config.js";
import { applyTranslations, getCurrentLang, t } from "./i18n.js";
import { buildBookingSearchUrl, buildGoogleMapsSearchUrl, ensureAirbnbReviewsLoaded, getExternalLinkLabel } from "./supabase.js";
import "./helpModal.js";

const DEFAULT_POS = {
  lat: MAP_DEFAULTS.center[1],
  lon: MAP_DEFAULTS.center[0],
};
const RADIUS_METERS = 100;

const SUBTIPO_SPECS = {
  Hotel: { key: "lodging.type.Hotel", color: "#1F4E5F", short: "H" },
  Hostal: { key: "lodging.type.Hostal", color: "#5B4B8A", short: "Hs" },
  Apartamento: { key: "lodging.type.Apartamento", color: "#9C4221", short: "Ap" },
  "B&B / Casa de huéspedes": { key: "lodging.type.BB", color: "#8B1E24", short: "B&B" },
  Camping: { key: "lodging.type.Camping", color: "#2F6B4F", short: "C" },
};

function getSubtipoLabel(key) {
  const spec = SUBTIPO_SPECS[key];
  return spec ? t(spec.key) : key;
}

const HISTORIC_SESTIERI = new Set([
  "san marco",
  "castello",
  "cannaregio",
  "dorsoduro",
  "san polo",
  "santa croce",
  "giudecca",
  "sant'elena",
  "centro storico",
]);

const ISLAND_NAMES = new Set([
  "murano",
  "burano",
  "lido",
  "lido di venezia",
  "torcello",
  "pellestrina",
  "mazzorbo",
  "san michele",
  "sant'erasmo",
  "vignole",
  "certosa",
]);

let leafletMap = null;
let canvasRenderer = null;
let markersLayerGroup = null;
let userMarker = null;
let radiusCircle = null;

let allAlojamientos = [];
const activeSubtipos = new Set(Object.keys(SUBTIPO_SPECS));
let activeZona = "";
let searchQuery = "";
let isRadius100Active = false;
let isPlaceMode = false;
let userPos = { ...DEFAULT_POS };

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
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

function classifyZona(row) {
  const s = String(row.sestiere_oficial || "").trim().toLowerCase();
  for (const h of HISTORIC_SESTIERI) {
    if (s.includes(h)) return "centro_historico";
  }
  for (const isl of ISLAND_NAMES) {
    if (s.includes(isl)) return "islas";
  }
  if (s.includes("mestre") || s.includes("marghera") || s.includes("chioggia") || s.includes("favaro") || s.includes("chirignago")) {
    return "tierra_firme";
  }
  // Fallback por coordenadas de Venecia centro histórico
  const lat = Number(row.latitud);
  const lon = Number(row.longitud);
  if (lat >= 45.424 && lat <= 45.449 && lon >= 12.305 && lon <= 12.366) {
    return "centro_historico";
  }
  if (lon < 12.295 && lat > 45.44) return "tierra_firme";
  return "islas";
}

function normalizeSubtipo(raw) {
  const s = String(raw || "").trim();
  if (SUBTIPO_SPECS[s]) return s;
  const sl = s.toLowerCase();
  if (sl.includes("camp")) return "Camping";
  if (sl.includes("hostal") || sl.includes("hostel")) return "Hostal";
  if (sl.includes("b&b") || sl.includes("bed") || sl.includes("guest") || sl.includes("huésped")) {
    return "B&B / Casa de huéspedes";
  }
  if (sl.includes("hotel") || sl.includes("albergo")) return "Hotel";
  return "Apartamento";
}

async function fetchAlojamientosPage(offset, pageSize) {
  const params = new URLSearchParams({
    select: "id,nombre,subtipo,sestiere_oficial,direccion,latitud,longitud,enlace_reserva,telefono,email,notas_historicas",
    capa: "eq.alojamiento",
    order: "id.asc",
    limit: String(pageSize),
    offset: String(offset),
  });
  const resp = await fetch(`${SUPABASE_URL}/rest/v1/lugares?${params.toString()}`, {
    headers: {
      apikey: SUPABASE_PUBLISHABLE_KEY,
      Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
    },
  });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const batch = await resp.json();
  return Array.isArray(batch) ? batch : [];
}

async function fetchAllAlojamientos() {
  const rows = [];
  let offset = 0;
  const pageSize = 1000;
  const concurrency = 5;

  while (true) {
    const offsets = Array.from({ length: concurrency }, (_, i) => offset + i * pageSize);
    const batches = await Promise.all(offsets.map((off) => fetchAlojamientosPage(off, pageSize)));
    let finished = false;
    for (const batch of batches) {
      if (batch.length === 0) {
        finished = true;
        break;
      }
      rows.push(...batch);
      if (batch.length < pageSize) {
        finished = true;
        break;
      }
    }
    if (finished) break;
    offset += concurrency * pageSize;
  }

  return rows
    .filter((r) => Number.isFinite(Number(r.latitud)) && Number.isFinite(Number(r.longitud)))
    .map((r) => ({
      ...r,
      lat: Number(r.latitud),
      lon: Number(r.longitud),
      subtipoNorm: normalizeSubtipo(r.subtipo),
      zonaNorm: classifyZona(r),
    }));
}

function normalizeSearch(str) {
  return String(str ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function getFilteredItems({ ignoreCat = false, ignoreRadius = false } = {}) {
  const q = normalizeSearch(searchQuery);
  const terms = q ? q.split(/\s+/).filter(Boolean) : [];
  return allAlojamientos.filter((item) => {
    if (!ignoreCat && !activeSubtipos.has(item.subtipoNorm)) return false;
    if (activeZona && item.zonaNorm !== activeZona) return false;
    if (terms.length) {
      const hay = normalizeSearch(`${item.nombre || ""} ${item.direccion || ""} ${item.sestiere_oficial || ""}`);
      if (!terms.every((t) => hay.includes(t))) return false;
    }
    if (!ignoreRadius && isRadius100Active) {
      if (haversineMeters(userPos.lat, userPos.lon, item.lat, item.lon) > RADIUS_METERS) {
        return false;
      }
    }
    return true;
  });
}

function renderCategoryChips() {
  const container = document.getElementById("aloj-cat-filter");
  if (!container) return;

  const baseItems = getFilteredItems({ ignoreCat: true });
  const counts = {};
  for (const key of Object.keys(SUBTIPO_SPECS)) counts[key] = 0;
  for (const item of baseItems) {
    counts[item.subtipoNorm] = (counts[item.subtipoNorm] || 0) + 1;
  }

  container.innerHTML = Object.entries(SUBTIPO_SPECS)
    .map(([key, spec]) => {
      const active = activeSubtipos.has(key);
      const count = counts[key] || 0;
      const style = active
        ? `background:${spec.color};border-color:${spec.color};color:#fff;`
        : "";
      const dotStyle = active
        ? "background:#fff;"
        : `background:${spec.color};`;
      return `
        <button type="button" class="layer-chip${active ? " is-active" : ""}" data-subtipo="${escapeHtml(key)}" aria-pressed="${active}" style="${style}">
          <span class="aloj-chip-dot" style="${dotStyle}"></span>
          <span>${escapeHtml(getSubtipoLabel(key))} (${count})</span>
        </button>
      `;
    })
    .join("");

  container.querySelectorAll(".layer-chip[data-subtipo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-subtipo");
      if (!key) return;
      if (activeSubtipos.has(key)) activeSubtipos.delete(key);
      else activeSubtipos.add(key);
      renderAll();
    });
  });
}

function buildPopupHtml(item) {
  const spec = SUBTIPO_SPECS[item.subtipoNorm] || SUBTIPO_SPECS.Apartamento;
  const dist = isRadius100Active
    ? ` · ${Math.round(haversineMeters(userPos.lat, userPos.lon, item.lat, item.lon))} m`
    : "";

  const links = [];
  if (item.enlace_reserva && String(item.enlace_reserva).startsWith("http")) {
    const label = getExternalLinkLabel(item.enlace_reserva, "Web ↗", t("lodging.reviews"));
    links.push(
      `<a class="aloj-pop-btn" href="${escapeHtml(item.enlace_reserva)}" target="_blank" rel="noopener noreferrer">${label}</a>`
    );
  }
  const bookingUrl = buildBookingSearchUrl(item);
  if (bookingUrl) {
    links.push(
      `<a class="aloj-pop-btn" href="${escapeHtml(bookingUrl)}" target="_blank" rel="noopener noreferrer">Booking ↗</a>`
    );
  }
  const googleUrl = buildGoogleMapsSearchUrl(item);
  if (googleUrl) {
    links.push(
      `<a class="aloj-pop-btn" href="${escapeHtml(googleUrl)}" target="_blank" rel="noopener noreferrer">Google ↗</a>`
    );
  }
  if (item.telefono) {
    links.push(
      `<a class="aloj-pop-btn" href="tel:${escapeHtml(item.telefono)}">Tel</a>`
    );
  }
  if (item.email) {
    links.push(
      `<a class="aloj-pop-btn" href="mailto:${escapeHtml(item.email)}">Email</a>`
    );
  }

  const censoLine =
    item.notas_historicas && String(item.notas_historicas).includes("Censo oficial")
      ? `<div class="aloj-pop-censo">${escapeHtml(
          String(item.notas_historicas)
            .split("\n")
            .find((l) => l.includes("Censo oficial")) || ""
        )}</div>`
      : "";

  return `
    <div class="marea-popup" data-aloj-id="${escapeHtml(item.id)}">
      <strong>${escapeHtml(item.nombre || "Alojamiento")}</strong>
      <div class="marea-popup-meta">
        <span style="display:inline-block;padding:1px 6px;border-radius:999px;background:${spec.color};color:#fff;font-weight:700;font-size:0.68rem;">${escapeHtml(getSubtipoLabel(item.subtipoNorm))}</span>
        ${item.sestiere_oficial ? " · " + escapeHtml(item.sestiere_oficial) : ""}${dist}
      </div>
      ${item.direccion ? `<div class="marea-popup-meta">${escapeHtml(item.direccion)}</div>` : ""}
      ${censoLine}
      <div class="aloj-pop-actions">
        <button type="button" class="aloj-pop-btn aloj-pop-route-btn" data-route-id="${escapeHtml(item.id)}">${escapeHtml(t("lodging.directions"))}</button>
        ${links.join("")}
      </div>
    </div>
  `;
}

function openIntermodalRouteToAlojamiento(item) {
  if (!item) return;
  const qs = new URLSearchParams({
    origin_lat: String(userPos.lat),
    origin_lon: String(userPos.lon),
    dest_lat: String(item.lat),
    dest_lon: String(item.lon),
    dest_name: item.nombre || "Alojamiento",
  });
  if (item.id != null) {
    qs.set("dest_id", String(item.id));
  }
  window.location.href = `mapa.html?${qs.toString()}`;
}

const MAX_RENDERED_MARKERS = 800;
let markersById = new Map();
let lastFilteredItems = [];

function sampleForViewport(items) {
  let visible = items;
  if (!isRadius100Active && leafletMap) {
    try {
      const bounds = leafletMap.getBounds().pad(0.18);
      visible = items.filter((it) => bounds.contains([it.lat, it.lon]));
    } catch {}
  }
  if (visible.length <= MAX_RENDERED_MARKERS) return visible;

  // Priorizar hoteles, hostales y campings y muestrear uniformemente apartamentos/B&B en vistas generales
  const priority = [];
  const rest = [];
  for (const it of visible) {
    if (it.subtipoNorm === "Hotel" || it.subtipoNorm === "Hostal" || it.subtipoNorm === "Camping") {
      priority.push(it);
    } else {
      rest.push(it);
    }
  }
  const out = priority.slice(0, MAX_RENDERED_MARKERS);
  const remaining = MAX_RENDERED_MARKERS - out.length;
  if (remaining > 0 && rest.length > 0) {
    const step = rest.length / remaining;
    for (let i = 0; i < remaining; i += 1) {
      out.push(rest[Math.floor(i * step)]);
    }
  }
  return out;
}

function renderMapMarkers(items) {
  if (!markersLayerGroup || !window.L) return;
  markersLayerGroup.clearLayers();
  markersById.clear();

  const emptyEl = document.getElementById("aloj-empty");
  if (emptyEl) emptyEl.hidden = items.length > 0;

  const toDraw = sampleForViewport(items);

  for (const item of toDraw) {
    const spec = SUBTIPO_SPECS[item.subtipoNorm] || SUBTIPO_SPECS.Apartamento;
    const marker = window.L.circleMarker([item.lat, item.lon], {
      renderer: canvasRenderer,
      radius: isRadius100Active ? 7 : 5,
      color: "#ffffff",
      weight: 1.2,
      fillColor: spec.color,
      fillOpacity: 0.9,
    });
    marker.bindPopup(() => buildPopupHtml(item), { maxWidth: 290 });
    marker.on("popupopen", (ev) => {
      const el = ev.popup?.getElement?.();
      const btn = el?.querySelector(".aloj-pop-route-btn");
      if (btn) {
        btn.addEventListener("click", () => openIntermodalRouteToAlojamiento(item));
      }
    });
    marker.addTo(markersLayerGroup);
    if (item.id != null) markersById.set(String(item.id), marker);
  }
}

function focusAlojamiento(item) {
  if (!item || !leafletMap) return;
  const resultsEl = document.getElementById("aloj-search-results");
  if (resultsEl) resultsEl.hidden = true;

  let needsRender = false;
  if (isRadius100Active) {
    isRadius100Active = false;
    needsRender = true;
  }
  if (!activeSubtipos.has(item.subtipoNorm)) {
    activeSubtipos.add(item.subtipoNorm);
    needsRender = true;
  }
  if (activeZona && item.zonaNorm !== activeZona) {
    activeZona = "";
    document.querySelectorAll("#aloj-zona-filter .profile-chip").forEach((b) => {
      b.classList.toggle("is-active", (b.getAttribute("data-zona") || "") === "");
    });
    needsRender = true;
  }
  if (needsRender) {
    renderAll();
    if (resultsEl) resultsEl.hidden = true;
  }

  leafletMap.setView([item.lat, item.lon], 17, { animate: true });
  const marker = markersById.get(String(item.id));
  if (marker) {
    setTimeout(() => marker.openPopup(), 220);
  } else {
    const p = window.L.popup({ maxWidth: 290 })
      .setLatLng([item.lat, item.lon])
      .setContent(buildPopupHtml(item))
      .openOn(leafletMap);
    const el = p.getElement?.();
    el?.querySelector(".aloj-pop-route-btn")?.addEventListener("click", () =>
      openIntermodalRouteToAlojamiento(item)
    );
  }
}

function renderSearchDropdown(items) {
  const resultsEl = document.getElementById("aloj-search-results");
  if (!resultsEl) return;
  const q = normalizeSearch(searchQuery);
  if (q.length < 2) {
    resultsEl.hidden = true;
    resultsEl.innerHTML = "";
    return;
  }

  // Priorizar coincidencias exactas/inicio en el nombre
  const ranked = [...items]
    .sort((a, b) => {
      const an = normalizeSearch(a.nombre);
      const bn = normalizeSearch(b.nombre);
      const aStarts = an.startsWith(q) ? 0 : an.includes(q) ? 1 : 2;
      const bStarts = bn.startsWith(q) ? 0 : bn.includes(q) ? 1 : 2;
      if (aStarts !== bStarts) return aStarts - bStarts;
      return an.localeCompare(bn);
    })
    .slice(0, 12);

  if (!ranked.length) {
    resultsEl.innerHTML = `<div class="aloj-search-empty">${escapeHtml(t("lodging.noMatches"))}</div>`;
    resultsEl.hidden = false;
    return;
  }

  resultsEl.innerHTML = ranked
    .map((item) => {
      const spec = SUBTIPO_SPECS[item.subtipoNorm] || SUBTIPO_SPECS.Apartamento;
      return `
        <button type="button" class="aloj-search-item" data-id="${escapeHtml(item.id)}" role="option">
          <span class="aloj-search-dot" style="background:${spec.color}"></span>
          <span class="aloj-search-text">
            <strong>${escapeHtml(item.nombre)}</strong>
            <small>${escapeHtml(getSubtipoLabel(item.subtipoNorm))}${item.sestiere_oficial ? " · " + escapeHtml(item.sestiere_oficial) : ""}</small>
          </span>
        </button>
      `;
    })
    .join("");

  resultsEl.hidden = false;
  resultsEl.querySelectorAll(".aloj-search-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-id");
      const found = ranked.find((x) => String(x.id) === String(id));
      if (found) focusAlojamiento(found);
    });
  });
}

function renderRadiusOverlay() {
  if (!leafletMap || !window.L) return;
  if (userMarker) {
    userMarker.remove();
    userMarker = null;
  }
  if (radiusCircle) {
    radiusCircle.remove();
    radiusCircle = null;
  }

  const badge = document.getElementById("aloj-radius-badge");
  const rBtn = document.getElementById("aloj-radius-btn");
  if (rBtn) {
    rBtn.classList.toggle("is-active", isRadius100Active);
    rBtn.setAttribute("aria-pressed", String(isRadius100Active));
  }

  if (!userMarker) {
    userMarker = window.L.circleMarker([userPos.lat, userPos.lon], {
      radius: 7,
      color: "#ffffff",
      weight: 2,
      fillColor: "#8b1e24",
      fillOpacity: 1,
    }).addTo(leafletMap);
  } else {
    userMarker.setLatLng([userPos.lat, userPos.lon]);
  }

  if (!isRadius100Active) {
    if (badge) badge.hidden = true;
    return;
  }

  radiusCircle = window.L.circle([userPos.lat, userPos.lon], {
    radius: RADIUS_METERS,
    color: "#8b1e24",
    weight: 1.5,
    fillColor: "#8b1e24",
    fillOpacity: 0.08,
  }).addTo(leafletMap);

  if (badge) {
    badge.hidden = false;
    badge.textContent = `${t("lodging.radiusLabel")} (${userPos.lat.toFixed(4)}, ${userPos.lon.toFixed(4)})`;
  }
}

function renderAll() {
  renderCategoryChips();
  const items = getFilteredItems();
  lastFilteredItems = items;
  const countEl = document.getElementById("aloj-count");
  if (countEl) countEl.textContent = String(items.length);
  renderRadiusOverlay();
  renderMapMarkers(items);
  // El buscador por nombre busca SIEMPRE en toda la base de datos (sin límite de radio, zona ni subtipo)
  const q = normalizeSearch(searchQuery);
  if (q.length >= 2) {
    const terms = q.split(/\s+/).filter(Boolean);
    const globalMatches = allAlojamientos.filter((item) => {
      const hay = normalizeSearch(`${item.nombre || ""} ${item.direccion || ""} ${item.sestiere_oficial || ""}`);
      return terms.every((t) => hay.includes(t));
    });
    renderSearchDropdown(globalMatches);
  } else {
    renderSearchDropdown([]);
  }
}

function initMap() {
  leafletMap = window.L.map("aloj-map", {
    center: [DEFAULT_POS.lat, DEFAULT_POS.lon],
    zoom: 14,
    minZoom: 11,
    maxZoom: 19,
    preferCanvas: true,
  });

  canvasRenderer = window.L.canvas({ padding: 0.5 });

  let moveTimer = null;
  leafletMap.on("moveend zoomend", () => {
    if (isRadius100Active || !lastFilteredItems.length) return;
    clearTimeout(moveTimer);
    moveTimer = setTimeout(() => {
      renderMapMarkers(lastFilteredItems);
    }, 90);
  });
  setTimeout(() => leafletMap?.invalidateSize(), 150);

  window.L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri",
      maxZoom: 19,
    }
  ).addTo(leafletMap);

  markersLayerGroup = window.L.layerGroup().addTo(leafletMap);

  leafletMap.on("click", (e) => {
    if (!isPlaceMode) return;
    userPos = { lat: e.latlng.lat, lon: e.latlng.lng };
    isPlaceMode = false;
    isRadius100Active = true;
    const placeBtn = document.getElementById("aloj-place-btn");
    if (placeBtn) {
      placeBtn.classList.remove("is-active");
      placeBtn.setAttribute("aria-pressed", "false");
    }
    leafletMap.getContainer().style.cursor = "";
    renderAll();
  });
}

function bindEvents() {
  document.querySelectorAll("#aloj-zona-filter .profile-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeZona = btn.getAttribute("data-zona") || "";
      document.querySelectorAll("#aloj-zona-filter .profile-chip").forEach((b) => {
        b.classList.toggle("is-active", b === btn);
      });
      renderAll();
    });
  });

  const searchInput = document.getElementById("aloj-search-input");
  searchInput?.addEventListener("input", (e) => {
    searchQuery = e.target.value || "";
    renderAll();
  });
  searchInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const firstBtn = document.querySelector("#aloj-search-results .aloj-search-item");
      firstBtn?.click();
    } else if (e.key === "Escape") {
      const resultsEl = document.getElementById("aloj-search-results");
      if (resultsEl) resultsEl.hidden = true;
    }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest?.(".aloj-search-wrap")) {
      const resultsEl = document.getElementById("aloj-search-results");
      if (resultsEl) resultsEl.hidden = true;
    }
  });

  document.getElementById("aloj-radius-btn")?.addEventListener("click", () => {
    isRadius100Active = !isRadius100Active;
    renderAll();
    if (isRadius100Active && leafletMap) {
      leafletMap.setView([userPos.lat, userPos.lon], 17, { animate: true });
    }
  });

  document.getElementById("aloj-place-btn")?.addEventListener("click", (e) => {
    isPlaceMode = !isPlaceMode;
    e.currentTarget.classList.toggle("is-active", isPlaceMode);
    e.currentTarget.setAttribute("aria-pressed", String(isPlaceMode));
    if (leafletMap) {
      leafletMap.getContainer().style.cursor = isPlaceMode ? "crosshair" : "";
    }
  });

  document.getElementById("aloj-gps-btn")?.addEventListener("click", () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      userPos = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      isRadius100Active = true;
      renderAll();
      leafletMap?.setView([userPos.lat, userPos.lon], 17, { animate: true });
    });
  });

  document.getElementById("aloj-fullmap-btn")?.addEventListener("click", () => {
    isRadius100Active = false;
    renderAll();
    leafletMap?.setView([DEFAULT_POS.lat, DEFAULT_POS.lon], 13, { animate: true });
  });

  document.getElementById("aloj-clear-btn")?.addEventListener("click", () => {
    activeZona = "";
    searchQuery = "";
    isRadius100Active = false;
    Object.keys(SUBTIPO_SPECS).forEach((k) => activeSubtipos.add(k));
    const searchEl = document.getElementById("aloj-search-input");
    if (searchEl) searchEl.value = "";
    document.querySelectorAll("#aloj-zona-filter .profile-chip").forEach((b) => {
      b.classList.toggle("is-active", (b.getAttribute("data-zona") || "") === "");
    });
    renderAll();
    leafletMap?.setView([DEFAULT_POS.lat, DEFAULT_POS.lon], 14, { animate: true });
  });

  document.querySelectorAll(".lang-btn[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTranslations(btn.dataset.lang);
      renderAll();
    });
  });
}

async function boot() {
  applyTranslations(getCurrentLang());
  initMap();
  bindEvents();

  const countEl = document.getElementById("aloj-count");
  if (countEl) countEl.textContent = "Cargando...";

  try {
    const [loaded] = await Promise.all([
      fetchAllAlojamientos(),
      ensureAirbnbReviewsLoaded(),
    ]);
    allAlojamientos = loaded;
    renderAll();
  } catch (err) {
    console.error("[alojamientos] Error cargando alojamientos:", err);
    if (countEl) countEl.textContent = "0";
  }
}

document.addEventListener("DOMContentLoaded", boot);
