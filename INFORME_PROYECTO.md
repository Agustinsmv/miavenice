# Informe Exhaustivo del Proyecto MiaVenice

**Fecha de generación:** 2026-12-22  
**Workspace:** `C:\MiaVenice`  
**Total de servicios unificados (`servicios_venecia.json`):** 1.179 registros en 17 categorías

---

## 1. Arquitectura General del Repositorio

Se organizó el proyecto **MiaVenice** respetando intactos todos los scripts Python de ETL y carpetas de CSV heredadas en la raíz (`datoscsv/`, `CSV/`, `csv_10_5/`, `vaporeto/`, etc.), separando la nueva plataforma en cuatro bloques principales:

| Carpeta / Archivo | Propósito |
|---|---|
| `web/` | Frontend público estático (HTML + CSS + ES Modules JS, listo para `python -m http.server 8000`, Cloudflare Pages o Vercel). |
| `scripts/` | Pipelines de ingesta, consolidación, enriquecimiento desde Supabase, extracción Overpass/OSM, exportación GTFS y automatización en vivo. |
| `database/` | Respaldo del esquema PostgreSQL + PostGIS + RLS (`schema_supabase.sql`). |
| `app/` | Espacio reservado para la futura aplicación móvil en Flutter (`app/README.md`). |
| `.gitignore` / `README.md` | Reglas de exclusión para secretos (`.env`, `scripts/.env`) y datos brutos locales, más guía rápida de arranque. |

---

## 2. Identidad Visual, Internacionalización y Configuración Base

- **Paleta editorial veneciana (`web/css/styles.css`)**: variables CSS con granate veneciano (`--venetian: #8B1E24`), pergamino (`--parchment: #FAF7F2`), piedra cálida (`--stonewarm: #E8E1D5`), laguna (`--lagoon: #1B4D5C`), oro suave (`--goldsoft: #C59B27`) y tinta (`--ink: #1F2421`).
- **Iconografía unificada (`web/js/icons.js`)**: especificación `CAPA_ICON_SPECS`, `getCapaSpec()`, `renderCapaSvg()` y `renderAppBadgeHtml()` para las capas cívicas y alojamientos.
- **Internacionalización (`web/js/i18n.js`)**: diccionario completo en **ES / IT / EN** (`SUPPORTED_LANGS = ["es", "it", "en"]`), con `t()`, `applyTranslations()` y `getCurrentLang()`, cubriendo cabecera, navegación, radar, buscador, modales, capas, perfiles, vaporetto y servicios útiles.
- **Configuración y cliente Supabase (`web/js/config.js`, `web/js/supabase.js`)**:
  - Configuración de `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `MAP_DEFAULTS` (centro en Rialto `[12.3358, 45.4380]`, `minZoom: 12`, `maxZoom: 18`), `RADAR_DEFAULTS` (`minMeters: 10`, `radiusMeters: 100`, `maxMeters: 2000`) y estilos raster gratuitos sin API key (`editorial`, `street` por defecto y `satellite`).
  - Lectura REST pública hacia `mareas_tiempo_real`, `alertas_sciopero`, `guias_oficiales`, `gtfs_routes`, `gtfs_stops` y la RPC PostGIS `buscar_lugares_cercanos`.

---

## 3. Mapa Cívico Principal (`index.html`, `js/map.js`, `js/radar.js`)

1. **Mapa interactivo con MapLibre GL JS**:
   - Selector de estilos (*Callejero* por defecto, *Editorial* y *Satélite*) con límites de zoom que evitan teselas vacías, control 3D y botón de recentrado en Rialto.
   - Marcador granate del usuario **arrastrable** (`draggable: true`), que centra el mapa y relanza el radar al soltarlo (`dragend`).
   - Buscador callejero integrado con **Nominatim (OpenStreetMap)** acotado al bounding box de Venecia y con *debounce*.
   - Botón **Buscar cerca de mí** con geolocalización HTML5 y fallback seguro a Rialto.

2. **Radar PostGIS y Perfiles**:
   - Slider de radio de **10 m a 2.000 m** (inicio en **100 m**), con círculo de alto contraste conservado en cambios de estilo.
   - Selector de perfil **Turista** (`todos`) vs **Noialtri** (`venecianos`), adaptando la visibilidad de capas exclusivas (`asociaciones`, `noialtri`, `servicios_publicos`, `ocio_local`) y el acento visual en el panel lateral (`body[data-profile="venecianos"]`).
   - Filtro **multiselección** (`Set` + `filtro_capas` en `buscar_lugares_cercanos`) para todas las capas cívicas: `patrimonio`, `campi`, `puentes`, `comercio_turismo`, `gastronomia`, `agua`, `transporte_privado`, `asociaciones`, `noialtri`, `servicios_publicos`, `ocio_local`.
   - Sincronización bidireccional entre marcadores del mapa y tarjetas de la lista lateral (popup sobre el mapa + `scrollIntoView` + resaltado estilo cristal `.is-selected`).

3. **Panel en vivo de Mareas y Alertas AVM/ACTV**:
   - Tarjetas interactivas `#tide-status` y `#sciopero-status` con fecha/hora de lectura, última sincronización y enlaces externos a fuentes oficiales.
   - Modal accesible `#detail-modal` con el listado completo de estaciones de marea, detalle de alertas y carga bajo demanda del gráfico CPSM con enlace de respaldo al portal del Comune di Venezia.

4. **Integración de embarcaderos de Vaporetto en el radar**:
   - Cuando el radar está activo, muestra los embarcaderos dentro del radio con popup extendido (`chip de línea | parada anterior | parada actual | parada siguiente`) alimentado por `vaporetto_neighbors.json`, con enlace directo al modo corredor en `vaporetto.html`.

---

## 4. Vistas Especializadas

### 4.1. Alojamientos (`alojamientos.html`, `js/alojamientos.js`)
- Página independiente separada del mapa cívico que reutiliza `radar.js` fijando `filtro_capas: ["alojamiento"]` sin tarjetas de mareas ni alertas.

### 4.2. Guías Oficiales (`guias.html`, `js/guias.js`)
- Directorio turístico conectado a `public.guias_oficiales` de Supabase (`codigo_burv`, sello *Albo Regionale*, provincias, idiomas, copia rápida de email y botón directo a WhatsApp cuando existe número válido).
- Búsqueda en vivo por nombre o código BURV combinable con filtro multiselección de idiomas.

### 4.3. Red de Vaporetto (`vaporetto.html`, `js/vaporetto.js`, `scripts/exportar_vaporetto_gtfs.py`)
- **Exportación GTFS desde `C:\MiaVenice\vaporeto\`**:
  - `web/data/vaporetto_shapes.json` (737 KB): trazados reales de líneas.
  - `web/data/vaporetto_neighbors.json` (45 KB): vecinos `prev` / `next` por `route_id` y `stop_id`.
  - `web/data/vaporetto_corridors.json` (401 KB): subpolilíneas exactas por corredor (`route_id -> stop_id`) recortadas sobre `shapes.txt`.
- **Interfaz Leaflet dedicada**:
  - Chips ordenados de forma natural (`1`, `2`, `2/`, `3`, `4.1`, `4.2`, ..., `N`, `NLN`, `NMU`) con su `route_color` oficial y contraste automático en colores claros.
  - **Modo corredor** al llegar con `?route=...&stop=...` (o `?stop=...`): muestra únicamente el tramo exacto del corredor y permite navegar embarcadero a embarcadero con apertura automática del popup destino y actualización de URL mediante `history.replaceState`.

---

## 5. Automatización en Vivo hacia Supabase (`scripts/inyector_supabase.py`)

- Script Python con `--dry-run`, `User-Agent`, manejo de errores por fuente y `upsert` vía PostgREST (`Prefer: resolution=merge-duplicates`) usando `scripts/.env` (`SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY`).
- Actualiza `public.mareas_tiempo_real` (datos CPSM / `dati.venezia.it`) y `public.alertas_sciopero` (avisos ACTV/AVM).
- Wrapper PowerShell `scripts/ejecutar_inyector.ps1` para ejecución independiente del directorio y automatización cada 15 minutos en el Programador de tareas de Windows (`MiaVenice_InyectorSupabase`).

---

## 6. Mapa y Catálogo de Servicios Útiles (`servicios.html`, `js/servicios.js`, `web/data/servicios_venecia.json`)

### 6.1. Pipeline de datos en 4 etapas

1. **Consolidación local (`scripts/consolidar_servicios.py`)**:
   - Unificó y depuró los CSV locales (`MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv`, `Venecia_Servicios_Publicos.csv`), validó coordenadas dentro del Comune, clasificó por `zona` (`centro_historico`, `islas`, `tierra_firme`), extrajo horarios de Veritas cuando existían y marcó `verified: false` + `audit_flags` en anomalías → **825 servicios iniciales**.

2. **Enriquecimiento desde Supabase (`scripts/enriquecer_servicios_supabase.py`)**:
   - Cruzó `banos_veritas` (12 filas, umbral espacial ajustado a `<= 70 m`, fusionando los pares duplicados y dejando **57** baños en total) e incorporó `puentes_accesibles` (**15**) y `traghetti` (**7**) con metadatos prácticos (`tarifa_eur`, `accesible_pmr`, `tipo_accesibilidad`, `tarifa_visitante_eur`, `tarifa_noialtri_eur`, `notas_marea`) → **853 servicios**.

3. **Cobertura de huecos vía Overpass API / OSM (`scripts/extraer_huecos_overpass.py`)**:
   - Extracción acotada al bounding box `(45.15, 12.15, 45.60, 12.60)` con rotación de 6 espejos Overpass, progreso parcial en `scripts/out/cache_<categoria>.json`, soporte `--resume`, `--from-draft`, `--insecure` (fallback SSL en Windows) y `--merge` idempotente (`<= 20 m`).
   - Criba conservadora: de 297 candidatos `wifi`, se conservaron **14** redes públicas/cívicas y se apartaron **283** establecimientos comerciales/hostelería en `scripts/out/wifi_cuarentena_osm.json`; se excluyó 1 entrada ajena en `info_turistica` (`Regione Campania`).
   - Añadidos **174** nuevos registros (`buzones`: 89, `dae`: 52, `info_turistica`: 19, `wifi`: 14) → **1.027 servicios**.

4. **Ingesta GTFS de Vaporetto (`scripts/agregar_vaporetto_servicios.py`)**:
   - Ingesta idempotente desde `C:\MiaVenice\vaporeto\stops.txt` con IDs `gtfs-stop-<stop_id>`, `categoria: "vaporetto"`, `subtipo: "embarcadero"`, `verified: true` y `fuente: "ACTV / GTFS oficial"`.
   - Añadidas **152** paradas (`centro_historico`: 100, `islas`: 49, `tierra_firme`: 3) → **1.179 servicios totales**.

### 6.2. Conteo Final por Categoría en `servicios_venecia.json`

| Categoría | Total | Origen principal |
|---|---:|---|
| `reciclaje` | 267 | CSV locales (Veritas) |
| `farmacias` | 213 | CSV locales |
| `fuentes` | 212 | CSV locales |
| `vaporetto` | 152 | GTFS oficial ACTV (`stops.txt`) |
| `buzones` | 89 | Overpass / OpenStreetMap |
| `banos` | 57 | CSV locales + Supabase `banos_veritas` |
| `dae` | 52 | Overpass / OpenStreetMap |
| `cajeros` | 24 | CSV locales |
| `tabaccherie` | 20 | CSV locales |
| `info_turistica` | 19 | Overpass / OpenStreetMap |
| `puentes_accesibles` | 15 | Supabase `puentes_accesibles` |
| `wifi` | 14 | Overpass / OpenStreetMap (criba pública) |
| `ambulatorios` | 13 | CSV locales |
| `lavanderias` | 11 | CSV locales |
| `correos` | 8 | CSV locales |
| `traghetti` | 7 | Supabase `traghetti` |
| `consignas` | 6 | CSV locales |
| **Total** | **1.179** | — |

### 6.3. Funcionalidades de `servicios.html` + `js/servicios.js`
- **Filtros multiselección** para las 17 categorías con contadores dinámicos según zona, filtro *Ocultar datos sin verificar* y radio activo, sincronizados con la URL (`history.replaceState`).
- **Marcador granate arrastrable** con persistencia en `localStorage` (`miavenice_servicios_user_pos`, `miavenice_servicios_radius_100m`), botón **Mi posición / 100 m** (distancia Haversine + círculo de 100 m), botón **GPS** (`navigator.geolocation`) y botón **Mapa completo**.
- **Botón "Cómo llegar" integrado en Leaflet**: traza una línea directa discontinua granate con distancia Haversine, tiempo estimado a pie y aviso honesto sobre el rodeo por puentes (`30–50 %`), más barra superior con botón **Limpiar ruta**.
- **Popup específico para Vaporetto**: mantiene *Copiar coords*, *Cómo llegar* y *Centrar*, y añade el enlace **Ver líneas ↗** hacia `vaporetto.html?stop=<stop_id>`.
- **Traducción reactiva ES / IT / EN**: al cambiar el selector de idioma en cabecera, se actualizan al instante etiquetas estáticas, chips, badge de radio, barra de ruta y cualquier popup abierto sin modificar nombres oficiales, direcciones ni coordenadas (incluyendo `"Tabacos"` en ES, `"Tabaccherie"` en IT y `"Tobacconists"` en EN).

---

## 7. Inventario Actual de Archivos Creados / Mantenidos

### `web/`
- **Páginas HTML**: `index.html`, `alojamientos.html`, `guias.html`, `vaporetto.html`, `servicios.html`
- **Estilos y recursos**: `css/styles.css`, `assets/favicon.svg`, `assets/.gitkeep`
- **Módulos JS**: `js/config.js`, `js/i18n.js`, `js/icons.js`, `js/supabase.js`, `js/map.js`, `js/radar.js`, `js/alojamientos.js`, `js/guias.js`, `js/vaporetto.js`, `js/servicios.js`
- **Datos estáticos JSON**: `data/servicios_venecia.json`, `data/vaporetto_shapes.json`, `data/vaporetto_neighbors.json`, `data/vaporetto_corridors.json`

### `scripts/`
- **Python**: `inyector_supabase.py`, `exportar_vaporetto_gtfs.py`, `consolidar_servicios.py`, `enriquecer_servicios_supabase.py`, `extraer_huecos_overpass.py`, `agregar_vaporetto_servicios.py`
- **Soporte y salidas**: `.env`, `.env.example`, `ejecutar_inyector.ps1`, `README.md`, `out/servicios_osm_huecos.json`, `out/wifi_cuarentena_osm.json`, `out/cache_*.json`

### `database/` y `app/`
- `database/schema_supabase.sql`
- `app/README.md`
