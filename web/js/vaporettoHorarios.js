/**
 * Consulta ligera de próximas salidas de vaporetto por `stop_id` desde `./data/vaporetto_horarios.json`.
 */

import { getCurrentLang } from "./i18n.js";

let horariosCache = null;
let horariosPromise = null;

const LABELS = {
  es: {
    title: "Próximas salidas",
    loading: "Cargando salidas...",
    now: "ahora",
    inMin: (m) => `en ${m} min`,
    tomorrow: "(mañana)",
    days: { wk: "L-V", sa: "Sáb", su: "Dom" },
  },
  it: {
    title: "Prossime partenze",
    loading: "Caricamento partenze...",
    now: "ora",
    inMin: (m) => `tra ${m} min`,
    tomorrow: "(domani)",
    days: { wk: "Lun-Ven", sa: "Sab", su: "Dom" },
  },
  en: {
    title: "Next departures",
    loading: "Loading departures...",
    now: "now",
    inMin: (m) => `in ${m} min`,
    tomorrow: "(tomorrow)",
    days: { wk: "Mon-Fri", sa: "Sat", su: "Sun" },
  },
  vec: {
    title: "Pròsime parténse",
    loading: "Cargamento parténse...",
    now: "dèso",
    inMin: (m) => `tra ${m} min`,
    tomorrow: "(domàn)",
    days: { wk: "Łun-Ven", sa: "Sàb", su: "Dom" },
  },
};

export async function ensureVaporettoHorariosLoaded() {
  if (horariosCache) return horariosCache;
  if (horariosPromise) return horariosPromise;

  horariosPromise = fetch("./data/vaporetto_horarios.json")
    .then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    })
    .then((data) => {
      horariosCache = data?.stops || {};
      return horariosCache;
    })
    .catch((err) => {
      console.warn("[vaporettoHorarios] Error cargando horarios:", err.message);
      horariosCache = {};
      return horariosCache;
    })
    .finally(() => {
      horariosPromise = null;
    });

  return horariosPromise;
}

function getVeniceNowInfo() {
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/Rome",
      weekday: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).formatToParts(new Date());
    const map = {};
    for (const p of parts) map[p.type] = p.value;
    const wd = (map.weekday || "").toLowerCase();
    const bucket = wd.startsWith("sat") ? "sa" : wd.startsWith("sun") ? "su" : "wk";
    const h = Number(map.hour) % 24;
    const m = Number(map.minute);
    return { bucket, nowMin: h * 60 + m };
  } catch {
    const d = new Date();
    const day = d.getDay();
    const bucket = day === 6 ? "sa" : day === 0 ? "su" : "wk";
    return { bucket, nowMin: d.getHours() * 60 + d.getMinutes() };
  }
}

function formatMinToHHMM(totalMin) {
  const norm = ((totalMin % 1440) + 1440) % 1440;
  const h = String(Math.floor(norm / 60)).padStart(2, "0");
  const m = String(norm % 60).padStart(2, "0");
  return `${h}:${m}`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Construye un elemento DOM con las próximas salidas para un `stopId`.
 * Si el JSON aún no está en caché, lo carga de forma asíncrona y rellena el bloque al instante.
 */
export function buildNextDeparturesNode(stopId) {
  const wrap = document.createElement("div");
  wrap.className = "vaporetto-horarios-box";
  const sid = String(stopId || "").trim();
  if (!sid) return wrap;

  const ui = LABELS[getCurrentLang()] || LABELS.es;

  const renderInto = (stopsMap) => {
    const stopData = stopsMap?.[sid];
    if (!stopData) {
      wrap.innerHTML = "";
      return;
    }

    const { bucket, nowMin } = getVeniceNowInfo();
    const entries = stopData[bucket] || stopData.wk || [];
    if (!entries.length) {
      wrap.innerHTML = "";
      return;
    }

    const rowsHtml = [];
    for (const [line, headsign, mins] of entries) {
      if (!Array.isArray(mins) || !mins.length) continue;
      let upcoming = mins.filter((t) => t >= nowMin).slice(0, 2);
      let isTomorrow = false;
      if (!upcoming.length) {
        upcoming = mins.slice(0, 2);
        isTomorrow = true;
      }
      const timesText = upcoming
        .map((t, idx) => {
          const hhmm = formatMinToHHMM(t);
          if (idx === 0 && !isTomorrow) {
            const diff = t - nowMin;
            const rel = diff === 0 ? ui.now : ui.inMin(diff);
            return `<b>${hhmm}</b> <span class="vh-rel">(${rel})</span>`;
          }
          return hhmm;
        })
        .join(" · ");

      rowsHtml.push(`
        <div class="vaporetto-horario-row">
          <span class="vh-line">${escapeHtml(line)}</span>
          <span class="vh-head" title="${escapeHtml(headsign)}">→ ${escapeHtml(headsign)}</span>
          <span class="vh-times">${timesText}${isTomorrow ? ` <small>${ui.tomorrow}</small>` : ""}</span>
        </div>
      `);
    }

    if (!rowsHtml.length) {
      wrap.innerHTML = "";
      return;
    }

    const dayLabel = ui.days[bucket] || ui.days.wk;
    wrap.innerHTML = `
      <div class="vaporetto-horarios-title">${ui.title} (${dayLabel} · GTFS)</div>
      <div class="vaporetto-horarios-list">${rowsHtml.join("")}</div>
    `;
  };

  if (horariosCache) {
    renderInto(horariosCache);
  } else {
    wrap.innerHTML = `<div class="vaporetto-horarios-loading">${ui.loading}</div>`;
    ensureVaporettoHorariosLoaded().then(renderInto);
  }

  return wrap;
}
