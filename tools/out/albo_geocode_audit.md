# Auditoría de Geocodificación Noialtri (`asociaciones` / `venecianos`)

## 1. Paginación real en Supabase
- **Total filas `capa='asociaciones'` y `publico='venecianos'`:** 3552
- **Con coordenadas:** 1652
- **Aún con `latitud`/`longitud`/`geom` NULL:** 1900
- **Preview (`albo_geocoded_preview.json`):** 1000 filas (631 aciertos, 369 sin coordenadas)
- **Filas NULL en Supabase fuera del preview anterior:** 1531

## 2. Diagnóstico de las filas sin coordenadas en `albo_geocoded_preview.json`

| Motivo probable | Cantidad |
|---|---:|
| otra_calle_tierra_firme | 185 |
| numeracion_civica_veneciana_sestiere | 108 |
| isla_o_toponimo_lagunar | 39 |
| contiene_c_o | 24 |
| contiene_piano_scala_interno | 13 |

### Muestra de 15 direcciones fallidas y versión limpia propuesta

| ID | Motivo | Dirección original | Versión limpia propuesta |
|---:|---|---|---|
| 9628 | otra_calle_tierra_firme | San Martino Sinistro, 4, 4 30142 Venezia - Venezia | San Martino Sinistro, 4 30142 Venezia |
| 9629 | isla_o_toponimo_lagunar | Sestiere Busetti 186/A 30126 Pellestrina - Venezia - SAN PIETRO IN VOLTA - PELLESTRINA | Sestiere Busetti 186/A 30126 Pellestrina, Venezia |
| 9634 | contiene_c_o | c/o Ateneo Veneto san Marco 1897, 1897 30124 Venezia - VE | 1897 30124 Venezia |
| 9639 | otra_calle_tierra_firme | Via dello Squero 50, 50 30172 Mestre - Venezia - MESTRE CENTRO | Via dello Squero 50 30172 Mestre, Venezia |
| 9645 | numeracion_civica_veneciana_sestiere | CALLE DE LE BALANZE O DE MEZZO (SAN MARCO), 4571/C 30124 Venezia | CALLE DE LE BALANZE O DE MEZZO , 4571/C 30124 Venezia |
| 9655 | numeracion_civica_veneciana_sestiere | CALLE MOROSINI DE LA REGINA O DEI PIGNOLI (SAN MARCO), 752/B 30124 Venezia | CALLE MOROSINI DE LA REGINA O DEI PIGNOLI , 752/B 30124 Venezia |
| 9659 | otra_calle_tierra_firme | MAERNE VIA STAZIONE 49, 49 30030 MARTELLAGO - Venezia | MAERNE VIA STAZIONE 49 30030 MARTELLAGO, Venezia |
| 9663 | numeracion_civica_veneciana_sestiere | Isola di San Giorgio Maggiore 30124 Venezia - SAN MARCO - CASTELLO - CANNAREGIO | Isola di San Giorgio Maggiore 30124 Venezia |
| 9664 | otra_calle_tierra_firme | S. Croce 1776/B, 1776/B 30135 Venezia - Venezia | S. Croce 1776/B, 1776/B 30135 Venezia |
| 9666 | numeracion_civica_veneciana_sestiere | San Polo 2169 - Ca' Soranzo 30125 Venezia - SAN POLO - SANTA CROCE - DORSODURO - GIUDECCA | San Polo 2169 - Ca' Soranzo 30125 Venezia |
| 9672 | numeracion_civica_veneciana_sestiere | SALIZZADA SAN STAE (SANTA CROCE), 1992 30135 Venezia | SALIZZADA SAN STAE , 1992 30135 Venezia |
| 9674 | otra_calle_tierra_firme | Via Forestuzzo 5, 5 31011 Asolo - TV | Via Forestuzzo 5 31011 Asolo - TV, Venezia |
| 9675 | otra_calle_tierra_firme | Via Aleardo Aleardi 47, 47 30172 Mestre - Venezia - MESTRE CENTRO | Via Aleardo Aleardi 47 30172 Mestre, Venezia |
| 9677 | otra_calle_tierra_firme | VIA SERGIO GORI (Carpenedo, Bissuola), 8 30174 Venezia | VIA SERGIO GORI , 8 30174 Venezia |
| 9684 | otra_calle_tierra_firme | Via Gaviglia 14 30173 Mestre - Venezia - CARPENEDO - BISSUOLA | Via Gaviglia 14 30173 Mestre, Venezia |

## 3. Plan de reintento limpio
- **Consultas únicas nuevas tras limpiar (`not in cache`):** 237
- **Tiempo estimado a 1,1 s/req:** ~**4.3 minutos**
- **Valoración:** Sí compensa una segunda pasada para las direcciones con `c/o`, `piano/scala/interno` o números duplicados (y calles de tierra firme/islas), aunque en Venecia centro histórico la numeración cívica por sestiere (`Castello 3471`, `San Polo 2165`) tiene cobertura parcial en Nominatim.
