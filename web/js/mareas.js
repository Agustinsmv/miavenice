import { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY } from "./config.js";
import { applyTranslations, getCurrentLang } from "./i18n.js";
import "./helpModal.js";

const VENICE_CENTER = [45.4375, 12.3355];

// Escala oficial orientativa CPSM (% de superficie peatonal de Venecia afectada por marea ZMPS)
const CPSM_SCALE = [
  [0, 0],
  [70, 0],
  [80, 1],
  [90, 2],
  [100, 5],
  [110, 12],
  [120, 28],
  [130, 46],
  [140, 59],
  [150, 70],
  [160, 77],
  [170, 85],
];

const state = {
  map: null,
  stationsLayer: null,
  zonesLayer: null,
  streetLayer: null,
  streetCanvas: null,
  stations: [],
  zones: [],
  streetPts: [],
  liveSaluteCm: 22,
  simCm: 22,
  zoneMarkers: new Map(),
  lastForecastRaw: null,
};

function getMareaTxt(key, ...args) {
  const lang = getCurrentLang();
  const dict = {
    es: {
      levelNow: "Nivel actual",
      cpsmRead: "Lectura CPSM",
      stationId: "ID estación",
      estElev: "Cota orientativa",
      simLabel: "Simulación",
      floodTag: (m) => `Posible agua (~${m} cm)`,
      warnTag: (m) => `Al límite (+${m} cm sobre agua)`,
      dryTag: (m) => `Transitable (+${m} cm sobre agua)`,
      cotaShort: "cota",
      sumNormal: "Marea ordinaria: circulación peatonal normal en toda la ciudad.",
      sumMid: (a, w) => `${a} zonas clave afectadas y ${w} al límite. Pasarelas operativas en temporada hasta +120 cm.`,
      sumHigh: (a, w) => `${a} zonas clave afectadas (${w} al límite). Supera la cota máxima estándar de pasarelas (+120 cm).`,
      peak: (cm, lbl) => `Máx ${cm >= 0 ? "+" : ""}${cm} cm (${lbl})`,
      stationsActive: "estaciones activas",
    },
    it: {
      levelNow: "Livello attuale",
      cpsmRead: "Lettura CPSM",
      stationId: "ID stazione",
      estElev: "Quota indicativa",
      simLabel: "Simulazione",
      floodTag: (m) => `Possibile acqua (~${m} cm)`,
      warnTag: (m) => `Al limite (+${m} cm sull'acqua)`,
      dryTag: (m) => `Percorribile (+${m} cm sull'acqua)`,
      cotaShort: "quota",
      sumNormal: "Marea ordinaria: circolazione pedonale normale in tutta la città.",
      sumMid: (a, w) => `${a} zone chiave allagabili e ${w} al limite. Passerelle attive in stagione fino a +120 cm.`,
      sumHigh: (a, w) => `${a} zone chiave allagabili (${w} al limite). Supera la quota standard delle passerelle (+120 cm).`,
      peak: (cm, lbl) => `Max ${cm >= 0 ? "+" : ""}${cm} cm (${lbl})`,
      stationsActive: "stazioni attive",
    },
    en: {
      levelNow: "Current level",
      cpsmRead: "CPSM reading",
      stationId: "Station ID",
      estElev: "Indicative elevation",
      simLabel: "Simulation",
      floodTag: (m) => `Possible water (~${m} cm)`,
      warnTag: (m) => `Borderline (+${m} cm above water)`,
      dryTag: (m) => `Passable (+${m} cm above water)`,
      cotaShort: "elev.",
      sumNormal: "Normal tide: pedestrian circulation is dry across the city.",
      sumMid: (a, w) => `${a} key areas affected and ${w} borderline. Raised walkways operate seasonally up to +120 cm.`,
      sumHigh: (a, w) => `${a} key areas affected (${w} borderline). Exceeds standard raised walkway height (+120 cm).`,
      peak: (cm, lbl) => `Peak ${cm >= 0 ? "+" : ""}${cm} cm (${lbl})`,
      stationsActive: "active stations",
    },
    vec: {
      levelNow: "Łivèo de dèso",
      cpsmRead: "Łetura CPSM",
      stationId: "ID stasion",
      estElev: "Cuòta indicativa",
      simLabel: "Simułasion",
      floodTag: (m) => `Posìbiłe àcua (~${m} cm)`,
      warnTag: (m) => `Al łìmite (+${m} cm sora l'àcua)`,
      dryTag: (m) => `Parcorìbiłe (+${m} cm sora l'àcua)`,
      cotaShort: "cuòta",
      sumNormal: "Marea ordenària: sircolasion pedonałe normałe in tuta ła sità.",
      sumMid: (a, w) => `${a} zone ciave ałagàbiłi e ${w} al łìmite. Paserełe ative in stajon fin a +120 cm.`,
      sumHigh: (a, w) => `${a} zone ciave ałagàbiłi (${w} al łìmite). Sùpara ła cuòta stàndard de łe paserełe (+120 cm).`,
      peak: (cm, lbl) => `Màs ${cm >= 0 ? "+" : ""}${cm} cm (${lbl})`,
      stationsActive: "stasion ative",
    },
  }[lang] || {};
  const val = dict[key];
  return typeof val === "function" ? val(...args) : val ?? key;
}

function interpolateCpsmPct(cm) {
  if (cm <= CPSM_SCALE[0][0]) return 0;
  for (let i = 1; i < CPSM_SCALE.length; i += 1) {
    const [x0, y0] = CPSM_SCALE[i - 1];
    const [x1, y1] = CPSM_SCALE[i];
    if (cm <= x1) {
      const ratio = (cm - x0) / (x1 - x0);
      return Math.round(y0 + ratio * (y1 - y0));
    }
  }
  return CPSM_SCALE[CPSM_SCALE.length - 1][1];
}

function classifyTideLevel(cm) {
  const lang = getCurrentLang();
  if (cm >= 140) {
    return {
      cls: "is-extreme",
      label: lang === "it" ? "Eccezionale" : lang === "en" ? "Exceptional" : "Excepcional",
      color: "#7a1118",
    };
  }
  if (cm >= 110) {
    return {
      cls: "is-high",
      label: lang === "it" ? "Molto sostenuta" : lang === "en" ? "Very high" : "Muy sostenida",
      color: "#b42318",
    };
  }
  if (cm >= 80) {
    return {
      cls: "is-warn",
      label: lang === "it" ? "Attenzione" : lang === "en" ? "Attention" : "Atención",
      color: "#c96a12",
    };
  }
  return {
    cls: "is-normal",
    label: lang === "it" ? "Normale" : lang === "en" ? "Normal" : "Normal",
    color: "#1b5e63",
  };
}

function zoneStatus(cotaCm, tideCm) {
  const margin = cotaCm - tideCm;
  if (margin <= 0) {
    return { status: "flood", color: "#9b1c24", fill: "#c82333", margin };
  }
  if (margin <= 15) {
    return { status: "warn", color: "#b35c00", fill: "#e68a00", margin };
  }
  return { status: "dry", color: "#145357", fill: "#1f7a7f", margin };
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function fetchAllStations() {
  const url = `${SUPABASE_URL}/rest/v1/mareas_tiempo_real?select=*&order=fecha_lectura.desc`;
  const resp = await fetch(url, {
    headers: {
      apikey: SUPABASE_PUBLISHABLE_KEY,
      Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
    },
  });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return resp.json();
}

async function fetchZones() {
  const resp = await fetch("./data/cotas_venecia.json");
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  const data = await resp.json();
  return Array.isArray(data.puntos) ? data.puntos : [];
}

async function fetchOpenMeteoForecast() {
  const url =
    "https://marine-api.open-meteo.com/v1/marine?latitude=45.4385&longitude=12.3322&hourly=sea_level_height_msl&timezone=Europe%2FRome&forecast_days=2";
  const resp = await fetch(url);
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return resp.json();
}

function getVeniceCurrentIsoHour() {
  try {
    const parts = new Intl.DateTimeFormat("sv-SE", {
      timeZone: "Europe/Rome",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      hour12: false,
    }).formatToParts(new Date());
    const m = {};
    for (const p of parts) m[p.type] = p.value;
    return `${m.year}-${m.month}-${m.day}T${m.hour}:00`;
  } catch {
    return new Date().toISOString().slice(0, 13) + ":00";
  }
}

function renderForecastChart(rawData) {
  state.lastForecastRaw = rawData;
  const chartEl = document.getElementById("mareas-forecast-chart");
  const peakEl = document.getElementById("mareas-forecast-peak");
  if (!chartEl) return;

  const times = rawData?.hourly?.time;
  const heights = rawData?.hourly?.sea_level_height_msl;
  if (!Array.isArray(times) || !Array.isArray(heights) || !times.length) {
    chartEl.textContent = "Previsión no disponible.";
    return;
  }

  const nowIso = getVeniceCurrentIsoHour();
  let startIdx = times.findIndex((t) => t >= nowIso);
  if (startIdx < 0) startIdx = 0;

  const baseVal = heights[startIdx];
  const offsetCm = Number.isFinite(baseVal) ? state.liveSaluteCm - baseVal * 100 : 24;

  const points = [];
  for (let i = startIdx; i < times.length; i += 1) {
    const v = heights[i];
    if (!Number.isFinite(v)) continue;
    const cm = Math.round(v * 100 + offsetCm);
    const label = times[i].slice(11, 16);
    const day = times[i].slice(8, 10);
    points.push({ iso: times[i], label, day, cm });
  }

  if (!points.length) {
    chartEl.textContent = "Previsión no disponible.";
    return;
  }

  const peak = points.reduce((best, p) => (p.cm > best.cm ? p : best), points[0]);
  if (peakEl) {
    peakEl.textContent = getMareaTxt("peak", peak.cm, peak.label);
    peakEl.style.color = classifyTideLevel(peak.cm).color;
  }

  const minY = Math.min(0, ...points.map((p) => p.cm)) - 10;
  const maxY = Math.max(100, ...points.map((p) => p.cm)) + 15;
  const W = 320;
  const H = 104;
  const padL = 26;
  const padR = 8;
  const padT = 10;
  const padB = 18;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const toX = (idx) => padL + (idx / Math.max(1, points.length - 1)) * plotW;
  const toY = (cm) => padT + (1 - (cm - minY) / Math.max(1, maxY - minY)) * plotH;

  const pathD = points
    .map((p, idx) => `${idx === 0 ? "M" : "L"}${toX(idx).toFixed(1)},${toY(p.cm).toFixed(1)}`)
    .join(" ");

  const y80 = toY(80);
  const warnLine =
    y80 >= padT && y80 <= H - padB
      ? `<line x1="${padL}" y1="${y80.toFixed(1)}" x2="${W - padR}" y2="${y80.toFixed(1)}" stroke="#c96a12" stroke-dasharray="3 3" stroke-width="1"/>
         <text x="2" y="${(y80 + 3).toFixed(1)}" font-size="8" fill="#c96a12">+80</text>`
      : "";

  const dots = points
    .map((p, idx) => {
      const x = toX(idx).toFixed(1);
      const y = toY(p.cm).toFixed(1);
      const col = classifyTideLevel(p.cm).color;
      return `<circle class="mf-dot" data-idx="${idx}" cx="${x}" cy="${y}" r="${p === peak ? 4 : 2.6}" fill="${col}"><title>${p.day} ${p.label}: ${p.cm >= 0 ? "+" : ""}${p.cm} cm</title></circle>`;
    })
    .join("");

  const xLabels = [0, Math.floor(points.length / 2), points.length - 1]
    .filter((v, i, arr) => arr.indexOf(v) === i)
    .map((idx) => {
      const p = points[idx];
      return `<text x="${toX(idx).toFixed(1)}" y="${H - 4}" text-anchor="middle" font-size="8.5" fill="#5b554c">${p.label}</text>`;
    })
    .join("");

  chartEl.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" class="mareas-svg" role="img" aria-label="Previsión horaria orientativa">
      ${warnLine}
      <path d="${pathD}" fill="none" stroke="#1b5e63" stroke-width="2" stroke-linejoin="round"/>
      ${dots}
      ${xLabels}
    </svg>
  `;

  chartEl.querySelectorAll(".mf-dot").forEach((el) => {
    el.addEventListener("click", () => {
      const p = points[Number(el.getAttribute("data-idx"))];
      if (!p) return;
      updateSimValue(Math.max(0, p.cm));
    });
  });
}

function renderStations() {
  if (!state.stationsLayer) return;
  state.stationsLayer.clearLayers();
  const show = document.getElementById("chk-stations")?.checked !== false;
  if (!show) return;

  state.stations.forEach((st) => {
    const lat = Number(st.latitud);
    const lon = Number(st.longitud);
    const cm = Number(st.nivel_cm);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || !Number.isFinite(cm)) return;

    const info = classifyTideLevel(cm);
    const icon = L.divIcon({
      className: "marea-station-pin",
      html: `<div class="marea-station-badge" style="border-color:${info.color};background:${info.color}">${cm >= 0 ? "+" : ""}${Math.round(cm)}</div>`,
      iconSize: [42, 24],
      iconAnchor: [21, 12],
    });

    const marker = L.marker([lat, lon], { icon, zIndexOffset: 600 });
    marker.bindPopup(`
      <div class="marea-popup">
        <strong>${escapeHtml(st.estacion)}</strong>
        <div>${getMareaTxt("levelNow")}: <b>${cm >= 0 ? "+" : ""}${cm.toFixed(1)} cm</b> ZMPS (${escapeHtml(info.label)})</div>
        <div class="marea-popup-meta">${getMareaTxt("cpsmRead")}: ${escapeHtml(st.fecha_lectura || "—")}</div>
        <div class="marea-popup-meta">${getMareaTxt("stationId")}: ${escapeHtml(st.id_estacion || "—")}</div>
      </div>
    `);
    marker.addTo(state.stationsLayer);
  });
}

function renderZones() {
  if (!state.zonesLayer) return;
  state.zonesLayer.clearLayers();
  state.zoneMarkers.clear();

  const show = document.getElementById("chk-zones")?.checked !== false;
  const tideCm = state.simCm;

  const listEl = document.getElementById("mareas-zones-list");
  const countEl = document.getElementById("mareas-affected-count");

  const sorted = [...state.zones].sort((a, b) => a.cota_zmps_cm - b.cota_zmps_cm);
  let affectedCount = 0;
  let warnCount = 0;

  const listItems = [];

  sorted.forEach((z) => {
    const res = zoneStatus(z.cota_zmps_cm, tideCm);
    if (res.status === "flood") affectedCount += 1;
    else if (res.status === "warn") warnCount += 1;

    if (show) {
      const radius = res.status === "flood" ? 9 : res.status === "warn" ? 8 : 6.5;
      const circle = L.circleMarker([z.lat, z.lon], {
        radius,
        color: res.color,
        weight: 2,
        fillColor: res.fill,
        fillOpacity: res.status === "flood" ? 0.85 : 0.65,
      });

      const marginTxt =
        res.margin <= 0
          ? `<span class="marea-tag is-flood">${getMareaTxt("floodTag", Math.abs(res.margin))}</span>`
          : res.margin <= 15
            ? `<span class="marea-tag is-warn">${getMareaTxt("warnTag", res.margin)}</span>`
            : `<span class="marea-tag is-dry">${getMareaTxt("dryTag", res.margin)}</span>`;

      circle.bindPopup(`
        <div class="marea-popup">
          <strong>${escapeHtml(z.nombre)}</strong>
          <div class="marea-popup-meta">${escapeHtml(z.tipo)}${z.sestiere ? " · " + escapeHtml(z.sestiere) : ""}</div>
          <div>${getMareaTxt("estElev")}: <b>+${z.cota_zmps_cm} cm</b> ZMPS (${z.quota_mslm.toFixed(2)} m s.l.m.)</div>
          <div>${getMareaTxt("simLabel")} (${tideCm >= 0 ? "+" : ""}${tideCm} cm): ${marginTxt}</div>
        </div>
      `);
      circle.addTo(state.zonesLayer);
      state.zoneMarkers.set(z.id, circle);
    }

    const badgeText =
      res.margin <= 0
        ? `-${Math.abs(res.margin)} cm`
        : `+${res.margin} cm`;

    listItems.push(`
      <button type="button" class="marea-zone-row is-${res.status}" data-zone-id="${escapeHtml(z.id)}">
        <span class="marea-zone-name">
          <strong>${escapeHtml(z.nombre)}</strong>
          <small>${escapeHtml(z.sestiere || z.tipo)} · ${getMareaTxt("cotaShort")} +${z.cota_zmps_cm} cm</small>
        </span>
        <span class="marea-zone-badge is-${res.status}">${badgeText}</span>
      </button>
    `);
  });

  if (countEl) countEl.textContent = `${affectedCount}/${sorted.length}`;
  renderStreetPoints();
  if (listEl) {
    listEl.innerHTML = listItems.join("");
    listEl.querySelectorAll(".marea-zone-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-zone-id");
        const z = state.zones.find((item) => String(item.id) === String(id));
        if (!z || !state.map) return;
        state.map.setView([z.lat, z.lon], 16, { animate: true });
        const marker = state.zoneMarkers.get(z.id);
        if (marker) marker.openPopup();
      });
    });
  }

  // Actualizar resumen e indicador CPSM
  const pct = interpolateCpsmPct(tideCm);
  const pctEl = document.getElementById("mareas-cpsm-pct");
  const barEl = document.getElementById("mareas-cpsm-bar");
  const sumEl = document.getElementById("mareas-sim-summary");

  if (pctEl) pctEl.textContent = `${pct}%`;
  if (barEl) {
    barEl.style.width = `${Math.min(100, pct)}%`;
    barEl.style.background = classifyTideLevel(tideCm).color;
  }
  if (sumEl) {
    if (tideCm < 80) {
      sumEl.textContent = getMareaTxt("sumNormal");
    } else if (tideCm <= 120) {
      sumEl.textContent = getMareaTxt("sumMid", affectedCount, warnCount);
    } else {
      sumEl.textContent = getMareaTxt("sumHigh", affectedCount, warnCount);
    }
  }
}

function updateSimValue(cm) {
  state.simCm = Math.max(0, Math.min(165, Math.round(Number(cm) || 0)));
  const slider = document.getElementById("mareas-slider");
  const valEl = document.getElementById("mareas-sim-val");
  if (slider) slider.value = String(state.simCm);
  if (valEl) {
    const info = classifyTideLevel(state.simCm);
    valEl.textContent = `${state.simCm >= 0 ? "+" : ""}${state.simCm} cm`;
    valEl.style.color = info.color;
  }
  document.querySelectorAll(".mareas-preset-btn").forEach((b) => {
    b.classList.toggle("is-active", Number(b.dataset.cm) === state.simCm);
  });
  renderZones();
}

function updateLiveHeader() {
  const salute =
    state.stations.find((s) => /salute.*canal\s*grande/i.test(s.estacion || "")) ||
    state.stations.find((s) => /salute/i.test(s.estacion || "")) ||
    state.stations[0];

  const valEl = document.getElementById("mareas-live-val");
  const badgeEl = document.getElementById("mareas-live-badge");
  const metaEl = document.getElementById("mareas-live-meta");

  if (!salute) {
    if (metaEl) metaEl.textContent = "Sin lecturas disponibles en este momento.";
    return;
  }

  const cm = Math.round(Number(salute.nivel_cm) || 0);
  state.liveSaluteCm = cm;
  const info = classifyTideLevel(cm);

  if (valEl) valEl.textContent = `${cm >= 0 ? "+" : ""}${cm} cm`;
  if (badgeEl) {
    badgeEl.textContent = info.label;
    badgeEl.className = `mareas-level-badge ${info.cls}`;
  }
  if (metaEl) {
    metaEl.textContent = `${salute.estacion} · ${salute.fecha_lectura || ""} · ${state.stations.length} ${getMareaTxt("stationsActive")}`;
  }
}

function initMap() {
  state.map = L.map("mareas-map", {
    center: VENICE_CENTER,
    zoom: 14,
    minZoom: 11,
    maxZoom: 18,
  });

  L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri",
      maxZoom: 18,
    }
  ).addTo(state.map);

  state.streetCanvas = L.canvas({ padding: 0.5 });
  state.streetLayer = L.layerGroup().addTo(state.map);
  state.zonesLayer = L.layerGroup().addTo(state.map);
  state.stationsLayer = L.layerGroup().addTo(state.map);

  let moveTimer = null;
  state.map.on("moveend zoomend", () => {
    clearTimeout(moveTimer);
    moveTimer = setTimeout(renderStreetPoints, 90);
  });
}

function renderStreetPoints() {
  if (!state.streetLayer || !state.map) return;
  state.streetLayer.clearLayers();
  const show = document.getElementById("chk-street-pts")?.checked !== false;
  if (!show || !state.streetPts.length) return;

  const tideCm = state.simCm;
  const zoom = state.map.getZoom();
  let visible = state.streetPts;
  try {
    const bounds = state.map.getBounds().pad(0.15);
    visible = state.streetPts.filter(([lat, lon]) => bounds.contains([lat, lon]));
  } catch {}

  const flood = [];
  const warn = [];
  const dry = [];
  for (const pt of visible) {
    const margin = pt[2] - tideCm;
    if (margin <= 0) flood.push(pt);
    else if (margin <= 15) warn.push(pt);
    else if (zoom >= 16) dry.push(pt);
  }

  const MAX_PTS = 700;
  const pick = [];
  const pushSample = (arr, limit) => {
    if (arr.length <= limit) {
      pick.push(...arr);
      return;
    }
    const step = arr.length / limit;
    for (let i = 0; i < limit; i += 1) pick.push(arr[Math.floor(i * step)]);
  };

  pushSample(flood, MAX_PTS);
  if (pick.length < MAX_PTS) pushSample(warn, MAX_PTS - pick.length);
  if (pick.length < MAX_PTS) pushSample(dry, MAX_PTS - pick.length);

  for (const [lat, lon, zmps] of pick) {
    const res = zoneStatus(zmps, tideCm);
    const marker = L.circleMarker([lat, lon], {
      renderer: state.streetCanvas,
      radius: res.status === "dry" ? 3 : 4.5,
      color: res.color,
      weight: 1,
      fillColor: res.fill,
      fillOpacity: res.status === "dry" ? 0.55 : 0.88,
    });
    const marginTxt =
      res.margin <= 0
        ? `<span class="marea-tag is-flood">${getMareaTxt("floodTag", Math.abs(res.margin))}</span>`
        : res.margin <= 15
          ? `<span class="marea-tag is-warn">${getMareaTxt("warnTag", res.margin)}</span>`
          : `<span class="marea-tag is-dry">${getMareaTxt("dryTag", res.margin)}</span>`;
    marker.bindPopup(`
      <div class="marea-popup">
        <strong>PT_QUO (${lat.toFixed(5)}, ${lon.toFixed(5)})</strong>
        <div>${getMareaTxt("estElev")}: <b>+${zmps} cm</b> ZMPS</div>
        <div>${getMareaTxt("simLabel")} (${tideCm >= 0 ? "+" : ""}${tideCm} cm): ${marginTxt}</div>
      </div>
    `);
    marker.addTo(state.streetLayer);
  }
}

function bindEvents() {
  const slider = document.getElementById("mareas-slider");
  if (slider) {
    slider.addEventListener("input", (e) => updateSimValue(e.target.value));
  }

  document.querySelectorAll(".mareas-preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => updateSimValue(btn.dataset.cm));
  });

  document.getElementById("btn-sync-live")?.addEventListener("click", () => {
    updateSimValue(state.liveSaluteCm);
  });

  document.getElementById("chk-stations")?.addEventListener("change", renderStations);
  document.getElementById("chk-zones")?.addEventListener("change", renderZones);
  document.getElementById("chk-street-pts")?.addEventListener("change", renderStreetPoints);

  document.querySelectorAll(".lang-btn[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTranslations(btn.dataset.lang);
      updateLiveHeader();
      renderStations();
      renderZones();
      if (state.lastForecastRaw) renderForecastChart(state.lastForecastRaw);
    });
  });
}

async function boot() {
  applyTranslations(getCurrentLang());
  initMap();
  bindEvents();

  try {
    const [stations, zones, streetPts] = await Promise.all([
      fetchAllStations(),
      fetchZones(),
      fetch("./data/cotas_calles_venezia.json")
        .then((r) => (r.ok ? r.json() : []))
        .catch(() => []),
    ]);
    state.stations = stations;
    state.zones = zones;
    state.streetPts = Array.isArray(streetPts) ? streetPts : [];
    updateLiveHeader();
    renderStations();
    updateSimValue(state.liveSaluteCm);

    fetchOpenMeteoForecast()
      .then(renderForecastChart)
      .catch((err) => {
        console.warn("[mareas] Error cargando previsión Open-Meteo:", err);
        const el = document.getElementById("mareas-forecast-chart");
        if (el) el.textContent = "Previsión temporalmente no disponible.";
      });
  } catch (err) {
    console.error("[mareas] Error cargando datos:", err);
  }
}

document.addEventListener("DOMContentLoaded", boot);
