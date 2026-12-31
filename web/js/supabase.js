/**
 * Cliente de solo lectura hacia Supabase (PostgREST + RPC) con fallback de demostración.
 *
 * Tablas públicas:
 * - mareas_tiempo_real (Punta della Salute)
 * - alertas_sciopero (AVM / ACTV)
 *
 * RPC PostGIS:
 * - buscar_lugares_cercanos
 */

import { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY } from "./config.js";

export const TABLES = Object.freeze({
  mareas: "mareas_tiempo_real",
  alertas: "alertas_sciopero",
  guias: "guias_oficiales",
  gtfsRoutes: "gtfs_routes",
  gtfsStops: "gtfs_stops",
});

// Datos de demostración cuando aún no hay publishable key o falla la red
const DEMO_TIDE = [
  {
    estacion: "Punta della Salute",
    nivel_cm: 68,
    tendencia: "Estable",
    fecha_hora: new Date().toISOString(),
  },
];

const DEMO_ALERTS = [
  {
    titulo: "AVM / ACTV: Servicio regular en Canal Grande",
    estado: "normal",
    detalle: "Líneas 1 y 2 operativas cada 10 min (datos demo)",
    activa: false,
  },
];

const DEMO_PLACES = [
  {
    id: "demo-1",
    nombre: "Rialto Mercato (ACTV)",
    categoria: "Parada Vaporetto",
    lat: 45.4391,
    lon: 12.3349,
  },
  {
    id: "demo-2",
    nombre: "Rialto Riva del Ferro (ACTV)",
    categoria: "Parada Vaporetto",
    lat: 45.4375,
    lon: 12.3357,
  },
  {
    id: "demo-3",
    nombre: "Traghetto Santa Sofia",
    categoria: "Traghetto",
    lat: 45.4407,
    lon: 12.3344,
  },
  {
    id: "demo-4",
    nombre: "Baño Público Veritas — San Bartolomeo",
    categoria: "Baños Veritas",
    lat: 45.4371,
    lon: 12.3372,
  },
  {
    id: "demo-5",
    nombre: "Puente de Rialto (Rampa accesible)",
    categoria: "Puente accesible",
    lat: 45.4380,
    lon: 12.3358,
  },
  {
    id: "demo-6",
    nombre: "San Silvestro (ACTV)",
    categoria: "Parada Vaporetto",
    lat: 45.4366,
    lon: 12.3338,
  },
  {
    id: "demo-7",
    nombre: "Ca' d'Oro (ACTV)",
    categoria: "Parada Vaporetto",
    lat: 45.4408,
    lon: 12.3333,
  },
];

export function normalizeExternalUrl(raw) {
  if (!raw) {
    return null;
  }
  const val = String(raw).trim();
  if (!val || ["no disponible", "n/a", "null", "none", "-"].includes(val.toLowerCase())) {
    return null;
  }
  if (/^https?:\/\//i.test(val)) {
    return val.replace(/^https?:\/\//i, (m) => m.toLowerCase());
  }
  if (/^www\./i.test(val)) {
    return `https://${val.toLowerCase()}`;
  }
  return null;
}

let airbnbReviewsCache = null;
let airbnbReviewsPromise = null;

export function ensureAirbnbReviewsLoaded() {
  if (airbnbReviewsCache) return Promise.resolve(airbnbReviewsCache);
  if (airbnbReviewsPromise) return airbnbReviewsPromise;
  airbnbReviewsPromise = fetch("./data/airbnb_reviews.json")
    .then((r) => (r.ok ? r.json() : {}))
    .then((data) => {
      airbnbReviewsCache = data && typeof data === "object" ? data : {};
      return airbnbReviewsCache;
    })
    .catch(() => {
      airbnbReviewsCache = {};
      return airbnbReviewsCache;
    });
  return airbnbReviewsPromise;
}

export function getAirbnbReviewsCount(url) {
  if (!airbnbReviewsCache || !url) return null;
  const match = String(url).match(/airbnb\.[^/]+\/rooms\/(\d+)/i);
  if (!match) return null;
  const count = airbnbReviewsCache[match[1]];
  return typeof count === "number" && count > 0 ? count : null;
}

export function getExternalLinkLabel(url, defaultLabel = "Web oficial ↗", reviewsWord = null) {
  const normalized = normalizeExternalUrl(url);
  if (!normalized) return defaultLabel;
  try {
    const host = new URL(normalized).hostname.toLowerCase();
    if (host.includes("airbnb.")) {
      const count = reviewsWord ? getAirbnbReviewsCount(normalized) : null;
      return count ? `Airbnb (${count} ${reviewsWord}) ↗` : "Airbnb ↗";
    }
    if (host.includes("booking.")) return "Booking ↗";
  } catch {}
  return defaultLabel;
}

export function buildBookingSearchUrl(item) {
  const name = String(item?.nombre || "").trim();
  if (!name) return null;
  const place = item?.isla && !/venezia/i.test(item.isla) ? item.isla : "Venezia";
  return `https://www.booking.com/searchresults.html?ss=${encodeURIComponent(`${name} ${place}`)}`;
}

export function buildGoogleMapsSearchUrl(item) {
  const name = String(item?.nombre || "").trim();
  if (!name) return null;
  const place = item?.isla && !/venezia/i.test(item.isla) ? item.isla : "Venezia";
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${name} ${place}`)}`;
}

export function isPlaceholderKey() {
  return (
    !SUPABASE_PUBLISHABLE_KEY ||
    SUPABASE_PUBLISHABLE_KEY.startsWith("REEMPLAZAR_")
  );
}

function buildHeaders(extra = {}) {
  return {
    apikey: SUPABASE_PUBLISHABLE_KEY,
    Authorization: `Bearer ${SUPABASE_PUBLISHABLE_KEY}`,
    "Content-Type": "application/json",
    ...extra,
  };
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

async function selectTable(table, query = "select=*") {
  const endpoint = `/rest/v1/${encodeURIComponent(table)}`;
  const url = `${SUPABASE_URL}${endpoint}?${query}`;
  const response = await fetch(url, {
    method: "GET",
    headers: buildHeaders(),
  });

  console.info(`[supabase] GET ${endpoint} -> HTTP ${response.status}`);

  if (!response.ok) {
    throw new Error(`Supabase GET ${table} failed (${response.status})`);
  }

  return response.json();
}

async function callRpc(fnName, params = {}) {
  const endpoint = `/rest/v1/rpc/${encodeURIComponent(fnName)}`;
  const url = `${SUPABASE_URL}${endpoint}`;
  const response = await fetch(url, {
    method: "POST",
    headers: buildHeaders(),
    body: JSON.stringify(params),
  });

  console.info(`[supabase] POST ${endpoint} -> HTTP ${response.status}`);

  if (!response.ok) {
    throw new Error(`Supabase RPC ${fnName} failed (${response.status})`);
  }

  return response.json();
}

/**
 * Obtiene la última lectura de marea (Punta della Salute).
 */
export async function fetchMareasTiempoReal(limit = 5) {
  if (isPlaceholderKey()) {
    return { data: DEMO_TIDE, isDemo: true };
  }

  try {
    let data = await selectTable(
      TABLES.mareas,
      `select=*&estacion=ilike.*Salute*&order=fecha_lectura.desc&limit=${limit}`
    );
    if (!Array.isArray(data) || data.length === 0) {
      data = await selectTable(
        TABLES.mareas,
        `select=*&order=fecha_lectura.desc&limit=${limit}`
      );
    }
    if (!Array.isArray(data) || data.length === 0) {
      console.warn("[supabase] mareas_tiempo_real devolvió 0 filas; usando demo.");
      return { data: DEMO_TIDE, isDemo: true };
    }
    return { data, isDemo: false };
  } catch (error) {
    console.warn("[supabase] Fallback demo para mareas:", error.message);
    return { data: DEMO_TIDE, isDemo: true };
  }
}

/**
 * Obtiene alertas activas o recientes de AVM / sciopero.
 */
export async function fetchAlertasSciopero(limit = 10) {
  if (isPlaceholderKey()) {
    return { data: DEMO_ALERTS, isDemo: true };
  }

  try {
    const data = await selectTable(
      TABLES.alertas,
      `select=*&order=detectado_utc.desc&limit=${limit}`
    );
    return { data, isDemo: false };
  } catch (error) {
    console.warn("[supabase] Fallback demo para alertas:", error.message);
    return { data: DEMO_ALERTS, isDemo: true };
  }
}

/**
 * Invoca la función RPC PostGIS `buscar_lugares_cercanos`.
 * Si la clave es placeholder o falla la red, calcula resultados demo por distancia real.
 */
export async function buscarLugaresCercanos({
  lat,
  lon,
  radioMetros = 500,
  filtroCapas = null,
  filtroPublico = null,
}) {
  const demoFallback = () => {
    const filtered = DEMO_PLACES.map((p) => ({
      ...p,
      distancia_metros: Math.round(haversineMeters(lat, lon, p.lat, p.lon)),
    }))
      .filter((p) => p.distancia_metros <= radioMetros)
      .sort((a, b) => a.distancia_metros - b.distancia_metros);

    return { data: filtered, isDemo: true };
  };

  if (isPlaceholderKey()) {
    return demoFallback();
  }

  try {
    const payload = {
      lat,
      lon,
      radio_metros: radioMetros,
      filtro_capas:
        Array.isArray(filtroCapas) && filtroCapas.length > 0
          ? filtroCapas
          : null,
      filtro_publico: filtroPublico || null,
    };
    const data = await callRpc("buscar_lugares_cercanos", payload);
    return { data, isDemo: false };
  } catch (error) {
    console.warn("[supabase] Fallback demo para radar:", error.message);
    return demoFallback();
  }
}

/**
 * Consulta todos los lugares de las capas seleccionadas (modo Mapa completo / zoom lejano).
 */
export async function fetchLugaresMapaCompleto({
  capas = null,
  subtipo = null,
  publico = "todos",
  limit = 450,
  lat = 45.438,
  lon = 12.3358,
} = {}) {
  if (isPlaceholderKey()) {
    return { data: [], isDemo: true };
  }

  const cols = [
    "id",
    "nombre",
    "capa",
    "subtipo",
    "sestiere_oficial",
    "direccion",
    "horario",
    "latitud",
    "longitud",
    "enlace_reserva",
    "telefono",
    "email",
    "notas_historicas",
    "notas_historicas_en",
    "notas_historicas_it",
    "wikipedia_es",
    "wikipedia_en",
    "wikipedia_it",
    "fuentes_externas",
  ].join(",");

  const params = [`select=${cols}`, `limit=${limit}`, "order=id.asc"];
  if (Array.isArray(capas) && capas.length > 0) {
    params.push(`capa=in.(${capas.join(",")})`);
  } else if (publico === "todos") {
    params.push("capa=neq.alojamiento");
  }
  if (subtipo) {
    params.push(`subtipo=eq.${encodeURIComponent(subtipo)}`);
  }
  if (publico === "venecianos") {
    params.push("publico_objetivo=in.(venecianos,todos)");
  }

  const rows = await selectTable("lugares", params.join("&"));
  const enriched = rows
    .map((r) => {
      const rLat = Number(r.latitud);
      const rLon = Number(r.longitud);
      const dist =
        Number.isFinite(rLat) && Number.isFinite(rLon)
          ? Math.round(haversineMeters(lat, lon, rLat, rLon))
          : null;
      return { ...r, distancia_metros: dist };
    })
    .sort((a, b) => (a.distancia_metros ?? 999999) - (b.distancia_metros ?? 999999));

  return { data: enriched, isDemo: false };
}

/**
 * Busca lugares por nombre directamente en `public.lugares` (priorizando patrimonio/puntos cívicos).
 */
export async function buscarLugaresPorNombre(query, limit = 6) {
  const clean = String(query || "")
    .replace(/[*(),]/g, " ")
    .trim();
  if (isPlaceholderKey() || clean.length < 2) {
    return [];
  }

  const cols = [
    "id",
    "nombre",
    "capa",
    "subtipo",
    "sestiere_oficial",
    "direccion",
    "horario",
    "latitud",
    "longitud",
    "enlace_reserva",
    "telefono",
    "email",
    "notas_historicas",
    "notas_historicas_en",
    "notas_historicas_it",
    "wikipedia_es",
    "wikipedia_en",
    "wikipedia_it",
    "fuentes_externas",
  ].join(",");

  const pattern = encodeURIComponent(`*${clean}*`);
  const rows = await selectTable(
    "lugares",
    `select=${cols}&nombre=ilike.${pattern}&limit=20&order=id.asc`
  );

  const low = clean.toLowerCase();
  return (Array.isArray(rows) ? rows : [])
    .slice()
    .sort((a, b) => {
      const aAloj = a.capa === "alojamiento" ? 1 : 0;
      const bAloj = b.capa === "alojamiento" ? 1 : 0;
      if (aAloj !== bAloj) return aAloj - bAloj;
      const aStarts = String(a.nombre || "").toLowerCase().startsWith(low) ? 0 : 1;
      const bStarts = String(b.nombre || "").toLowerCase().startsWith(low) ? 0 : 1;
      return aStarts - bStarts;
    })
    .slice(0, limit);
}

/**
 * Consulta el directorio de guías oficiales desde `public.guias_oficiales`.
 */
export async function getGuiasOficiales() {
  if (isPlaceholderKey()) {
    throw new Error("Falta configurar SUPABASE_PUBLISHABLE_KEY en config.js");
  }

  return selectTable(
    TABLES.guias,
    "select=id,codigo_burv,nombre,idiomas,provincias,email,whatsapp,verificado,fuente&order=nombre.asc"
  );
}

/**
 * Consulta las líneas de vaporetto (`public.gtfs_routes`) sin columnas geométricas.
 */
export async function getGtfsRoutes() {
  if (isPlaceholderKey()) {
    throw new Error("Falta configurar SUPABASE_PUBLISHABLE_KEY en config.js");
  }

  return selectTable(
    TABLES.gtfsRoutes,
    "select=route_id,route_short_name,route_long_name,route_color&order=route_short_name.asc"
  );
}

/**
 * Consulta los embarcaderos de vaporetto (`public.gtfs_stops`) sin columnas geométricas.
 */
export async function getGtfsStops() {
  if (isPlaceholderKey()) {
    throw new Error("Falta configurar SUPABASE_PUBLISHABLE_KEY en config.js");
  }

  return selectTable(
    TABLES.gtfsStops,
    "select=stop_id,stop_name,latitud,longitud,lineas_activas&order=stop_name.asc"
  );
}
