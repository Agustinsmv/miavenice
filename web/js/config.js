/**
 * Configuración pública del cliente web MiaVenice.
 *
 * IMPORTANTE:
 * - Usa únicamente la clave pública (publishable / anon key) protegida por RLS.
 * - NUNCA pongas aquí claves privadas (service_role), contraseñas ni cadenas `postgresql://`.
 */

export const SUPABASE_URL = "https://mknzipucvymxccboxabt.supabase.co";

// Reemplazar por la publishable key del proyecto en Supabase (Settings -> API)
export const SUPABASE_PUBLISHABLE_KEY = "sb_publishable_FVBG3CIDPOXX-uZ8D_mpBQ_NMQD5juW";

export const MAP_DEFAULTS = {
  // Formato MapLibre GL JS: [longitud, latitud] — Puente de Rialto
  center: [12.3358, 45.4380],
  zoom: 18,
  minZoom: 12,
  maxZoom: 18,
  pitch3D: 45,
  bearing3D: -15,
};

export const RADAR_DEFAULTS = {
  radiusMeters: 100,
  minMeters: 10,
  maxMeters: 2000,
};

/**
 * Estilos gratuitos de MapLibre GL JS sin necesidad de API key (Esri ArcGIS REST).
 */
export const MAP_STYLES = {
  editorial: {
    version: 8,
    sources: {
      "esri-topo-fallback": {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        minzoom: 0,
        maxzoom: 17,
        attribution: "Tiles &copy; Esri",
      },
      "esri-gray-base": {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        minzoom: 0,
        maxzoom: 16,
        attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
      },
      "esri-gray-ref": {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        minzoom: 0,
        maxzoom: 15,
      },
    },
    layers: [
      {
        id: "esri-topo-fallback-layer",
        type: "raster",
        source: "esri-topo-fallback",
      },
      {
        id: "esri-gray-base-layer",
        type: "raster",
        source: "esri-gray-base",
      },
      {
        id: "esri-gray-ref-layer",
        type: "raster",
        source: "esri-gray-ref",
      },
    ],
  },
  street: {
    version: 8,
    sources: {
      "esri-street": {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        minzoom: 0,
        maxzoom: 18,
        attribution: "Tiles &copy; Esri &mdash; Source: Esri, DeLorme, NAVTEQ, TomTom",
      },
    },
    layers: [
      {
        id: "esri-street-layer",
        type: "raster",
        source: "esri-street",
      },
    ],
  },
  satellite: {
    version: 8,
    sources: {
      "esri-satellite": {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        ],
        tileSize: 256,
        minzoom: 0,
        maxzoom: 18,
        attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
      },
    },
    layers: [
      {
        id: "esri-satellite-layer",
        type: "raster",
        source: "esri-satellite",
      },
    ],
  },
};
