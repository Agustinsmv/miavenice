# Dry-run: Migración `Albo_Comunale_Local` a Noialtri y Plan de Geocodificación

## 1. Selección y exclusiones
- **Filas `Albo_Comunale_Local` en `patrimonio`:** 756
- **Excluida expresamente:** `id = 9938` (Fondazione Giorgio Cini)
- **Filas seleccionadas para migrar:** 755
- **Filas con coordenadas previas:** 0 (todas tienen `latitud/longitud/geom = NULL`)

## 2. Propuesta de reclasificación (verificada contra frontend y RPC)
- **`publico = 'venecianos'`**: tanto `web/index.html` (`data-publico="venecianos"`) como la RPC `buscar_lugares_cercanos` (`l.publico IN ('todos', 'venecianos')`) esperan exactamente `'venecianos'` (no `'noialtri'`).
- **`capa = 'asociaciones'`**: `web/index.html`, `web/js/icons.js` y `web/js/i18n.js` ya disponen del chip exclusivo `asociaciones` (`data-venetian-only="true"`), por lo que **no hace falta modificar `index.html`, `radar.js` ni `map.js`**.

## 3. Calidad de direcciones y plan de geocodificación (`geocode_albo_batch.py`)
- **Direcciones no vacías:** 755 / 755
- **Direcciones únicas (texto normalizado):** 730
- **Direcciones únicas tras limpiar sufijos administrativos/`c/o`:** 713
- **Límite de tasa Nominatim:** 1,1 s entre peticiones HTTP únicas (caché en disco en `tools/out/albo_geocode_cache.json`, guardado por lotes cada 25 filas).
- **Tiempo estimado de ejecución:** ~**13.1 minutos** (713 consultas únicas × 1,1 s).

### Top 5 sedes compartidas (ahorro de peticiones por caché)
| Dirección normalizada | Asociaciones |
|---|---:|
| via alessandro poerio 1 c/o centro donna 30171 mestre - venezia - mestre centro | 4 |
| san marco 5379 30124 venezia - san marco - castello - cannaregio | 3 |
| via sandro gallo 173 30126 lido - venezia - lido - alberoni - malamocco | 3 |
| isola di san giorgio maggiore 30124 venezia - san marco - castello - cannaregio | 2 |
| via poerio 1 c/o centro donna 30171 mestre - venezia - mestre centro | 2 |
