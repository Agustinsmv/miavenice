# Auditoría Global de Pendientes en `public.lugares` (Solo Lectura)

**Total global en `public.lugares`:** 16936 filas

## 1. Resumen exacto por `capa` y `publico` (paginación real)

| Capa | Público | Total | Con coords | Sin coords (NULL) | Con `notas_historicas` | Con `enlace_reserva` |
|---|---|---:|---:|---:|---:|---:|
| `agua` | `todos` | 221 | 221 | 0 | 0 | 100 |
| `alojamiento` | `alojamiento` | 8832 | 8832 | 0 | 0 | 8484 |
| `asociaciones` | `venecianos` | 3552 | 2904 | 648 | 0 | 634 |
| `campi` | `todos` | 94 | 94 | 0 | 0 | 0 |
| `comercio_turismo` | `todos` | 631 | 631 | 0 | 0 | 1 |
| `gastronomia` | `todos` | 1192 | 1192 | 0 | 0 | 57 |
| `noialtri` | `venecianos` | 1196 | 1196 | 0 | 0 | 847 |
| `ocio_local` | `venecianos` | 23 | 23 | 0 | 0 | 3 |
| `patrimonio` | `todos` | 226 | 226 | 0 | 164 | 53 |
| `puentes` | `todos` | 326 | 326 | 0 | 0 | 0 |
| `servicios_publicos` | `venecianos` | 543 | 543 | 0 | 0 | 237 |
| `transporte_privado` | `todos` | 100 | 100 | 0 | 0 | 2 |

## 2. Calidad geográfica de lo recién aplicado (`patrimonio` y `asociaciones`)

### `patrimonio` (226 filas con coordenadas)
- **Coordenadas `(0, 0)`:** 0
- **Fuera del bbox Comune di Venezia (`45.15..45.60, 12.15..12.60`):** 0
- **Concentraciones >= 5 filas en la misma coordenada exacta:** 0

### `asociaciones` (2904 filas con coordenadas)
- **Coordenadas `(0, 0)`:** 0
- **Fuera del bbox Comune di Venezia (`45.15..45.60, 12.15..12.60`):** 8
  - `id=15218` ASSOCIAZIONE SPORTIVA KARATE DO SHOTOKAN MIRA (45.435671, 12.1306801) — Vicolo Bergamo 8 30034
  - `id=15621` ASSOCIAZIONE CENTRO SVILUPPO TERZO MONDO CE.SVI.TE.M. (45.4875471, 12.12064) — Via Galli 17 30035
  - `id=15714` ASSOCIAZIONE TRASPORTATORI VENDITORI DEL VENETO (45.4256809, 12.0731608) — Piazzetta degli Storti 6/5 30031
  - `id=15716` CIRCOLO NAUTICO PORTO S.MARGHERITA (45.5880166, 12.8539412) — Corso Pisa 19 - Porto Santa Margherita
  - `id=15876` ASSOCIAZIONE GINNASTICA JESOLO (45.882838, 13.4820746) — Via Aquileia 148
- **Concentraciones >= 5 filas en la misma coordenada exacta:** 10
  - `(45.443826, 12.327037)`: **163** filas (ej: ASSOCIAZIONE TEATRALE COMPAGNIA DEL DRAGO, ASSOCIAZIONE CULTURALE VENEZIA 2000, GRUPPO GIOVANI)
  - `(45.433132, 12.319034)`: **103** filas (ej: ASSOCIAZIONE ITALIANA TRADUTTORI ED INTERPRETI AITI, ASSOCIAZIONE VENEZIANA DI RICERCHE LINGUISTICHE E CORO ALPINO VENEZIANO AVRLM - CAV, COORDINAMENTO DELLE GIORNALISTE DEL VENETO CLAUDIA BASSO)
  - `(45.434829, 12.334025)`: **101** filas (ej: ASSOCIAZIONE CALLE DELLA MANDOLA, ASSOCIAZIONE ITALIA-TIBET - GRUPPO REGIONALE VENETO, SODALIZIO FRIULANO LEONARDO LORENZINI)
  - `(45.434701, 12.350913)`: **92** filas (ej: ASSOCIAZIONE CULTURALE ARCHITETTI VENEZIANI, ASSOCIAZIONE CULTURALE AMICI RUGA GIUFFA, COMPAGNIA TEATRALE TEATRO NOVE)
  - `(45.506018, 12.218723)`: **21** filas (ej: COMITATO FESTEGGIAMENTI TRIVIGNANO, ASSOCIAZIONE COMITATO FESTEGGIAMENTI ZELARINO - ODV, ARCHEOARTE)
  - `(45.494728, 12.218466)`: **19** filas (ej: ASSOCIAZIONE CULTURALE FOTOGRAFICA LA TANGENZIALE, CENTRO STUDI STORICI DI MESTRE, NOVA GAZZERA QUARTIERE 16 APS)
  - `(45.489451, 12.252287)`: **18** filas (ej: GRUPPO ANZIANI AUTOGESTITO FARSI PROSSIMO, ASSOCIAZIONE OPERATORI VIALE SAN MARCO, CENTRO CULTURALE ARTISTICO SERENISSIMA)
  - `(45.492668, 12.239647)`: **16** filas (ej: ASSOCIAZIONE DOMANI DONNA, ASSOCIAZIONE FUTURA, ASSOCIAZIONE GRUPPO DI RICERCA SULLA STORIA DELLE DONNE GRIDO)
  - `(45.483681, 12.242152)`: **16** filas (ej: ASSOCIAZIONE SPORTIVA AL FAILONI, ARCI NUOVA ASSOCIAZIONE COMITATO PROVINCIALE DI VENEZIA (EX ARCINOVA), ASSOCIAZIONE CIRCOLO PROGETTO NASCERE MEGLIO)
  - `(45.488546, 12.241348)`: **15** filas (ej: ASSOCIAZIONE DI COOPERAZIONE CULTURALE ITALO-BENINESE, CENTRO CULTURALE P.M. KOLBE, ASSOCIAZIONE DI COOPERAZIONE CULTURALE ITALO-BENINESE)

## 3. Lista real de pendientes

### 3.1. `asociaciones` (`publico='venecianos'`) sin coordenadas (648 filas)
- **Fuera del Comune di Venezia (Martellago, Spinea, Asolo, Mira, etc.):** 42
- **Dentro de Venecia / Mestre / Marghera / Islas (rescatables):** 606

### 3.2. `patrimonio` (`publico='todos'`, 226 filas)
- **Sin coordenadas:** 0
- **Sin `notas_historicas`:** 62
- **Sin `enlace_reserva`:** 173

#### Filas de `patrimonio` sin `notas_historicas` (muestra completa):
| ID | Nombre | Subtipo | Sestiere/Isla | Coords |
|---:|---|---|---|---|
| 9439 | Arena | Theatre | Chioggia | 45.208489, 12.294535 |
| 9440 | Museo Torre dell'Orologio | Museum | Chioggia | 45.221644, 12.279918 |
| 9442 | Museo del Calcio | Museum | Chioggia | 45.21653, 12.278283 |
| 9443 | Museo Diocesano | Museum | Chioggia | 45.216818, 12.27625 |
| 9444 | Pinacoteca | Museum | Chioggia | 45.219591, 12.27942 |
| 9445 | Chiesa della Madonna di Lourdes e Santa Maria Goretti | Place of worship | Chioggia | 45.219557, 12.294729 |
| 9446 | Salesiani di Chioggia | Place of worship | Chioggia | 45.215586, 12.278986 |
| 9449 | Chiesa Santo Spirito | Place of worship | Chioggia | 45.205245, 12.288588 |
| 9452 | Parrocchia San Giovanni Battista | Place of worship | Chioggia | 45.201707, 12.276356 |
| 9453 | Chiesa di Santa Croce | Place of worship | Chioggia | 45.223119, 12.281645 |
| 9459 | Madonna della Salute | Place of worship | Mestre | 45.477754, 12.203225 |
| 9460 | Teatro Arnaldo Momo | Theatre | Mestre | 45.484706, 12.236005 |
| 9461 | Sala del Regno dei Testimoni di Geova | Place of worship | Mestre | 45.486148, 12.26625 |
| 9463 | Chiesa Cristiana Evangelica A.D.I. | Place of worship | Mestre | 45.483039, 12.244622 |
| 9464 | Santa Maria della Pace | Place of worship | Mestre | 45.492841, 12.263508 |
| 9465 | Chiesa della Resurrezione | Place of worship | Mestre | 45.481946, 12.226687 |
| 9466 | Teatro Aurora | Theatre | Mestre | 45.479111, 12.226322 |
| 9467 | Atelier Galleria | Gallery | Mestre | 45.491257, 12.243019 |
| 9468 | Chiesa Avventista del Settimo Giorno | Place of worship | Mestre | 45.505501, 12.236839 |
| 9469 | Chiesa evangelica valdese | Place of worship | Mestre | 45.486257, 12.236393 |
| 9470 | Teatro del Parco | Theatre | Mestre | 45.499368, 12.259557 |
| 9471 | Santa Maria Immacolata di Lourdes | Place of worship | Mestre | 45.487595, 12.233752 |
| 9472 | Sacro Cuore | Place of worship | Mestre | 45.485547, 12.240018 |
| 9473 | Chiesa Ortodossa di Santa Agata Sita | Place of worship | Mestre | 45.485326, 12.228164 |
| 9474 | Chiesa di Santa Rita da Cascia | Place of worship | Mestre | 45.490613, 12.229366 |
| 9477 | Parrocchia di Santa Maria Ausiliatrice in Gazzera | Place of worship | Mestre | 45.495757, 12.216874 |
| 9480 | Chiesa Parrocchiale di San Pio X | Place of worship | Mestre | 45.469186, 12.220593 |
| 9481 | Chiesa di San Michele Arcangelo | Place of worship | Mestre | 45.47258, 12.228728 |
| 9482 | San Lorenzo Giustiniani | Place of worship | Mestre | 45.500111, 12.234062 |
| 9483 | Oratorio della Santissima Trinità | Place of worship | Mestre | 45.506768, 12.237819 |
| 9485 | Chiesa di San Pietro Orseolo | Place of worship | Mestre | 45.508592, 12.25741 |
| 9487 | Museo delle attivitā umane tradizionali dell'entroterra veneziano | Museum | Mestre | 45.499086, 12.21051 |
| 9488 | Chiesa di San Giuseppe | Place of worship | Mestre | 45.482067, 12.259428 |
| 9493 | Museo storico militare | Museum | Mestre | 45.475646, 12.25962 |
| 9494 | Museo Imbarcazioni Tradizionali | Museum | Mestre | 45.475789, 12.264256 |
| 9496 | Chiesa Parrocchiale del Corpus Domini | Place of worship | Mestre | 45.48533, 12.269886 |
| 9497 | Convento dei Cappuccini | Place of worship | Mestre | 45.490242, 12.241134 |
| 9498 | Chiesa del Cuore Immacolato di Maria | Place of worship | Mestre | 45.488056, 12.24684 |
| 9500 | Palazzo del Casinò | Sede Festival Cinema | Lido | 45.40488, 12.36588 |
| 9501 | Sala Darsena | Cinema | Lido | 45.40388, 12.36511 |
| 9505 | Casa di Ernest Hemingway (Visita) | Sitio biográfico | Torcello | 45.48611, 12.41155 |
| 9521 | Abate Zanetti | Scuola Vetro | Murano | 45.45821, 12.35512 |
| 9523 | Piazza Baldassarre Galuppi | Piazza Principale | Burano | 45.48444, 12.41755 |
| 9524 | Cimitero Ebraico Storico | Cimitero Monumentale | Lido | 45.42611, 12.38111 |
| 9525 | Centro Storico di Malamocco | Centro Storico | Lido | 45.37222, 12.33611 |
| 9526 | I Murazzi (Borgo) | Muros Históricos | Pellestrina | 45.35222, 12.30888 |
| 9529 | Bet Chabad | — | Cannaregio | 45.4453435, 12.3273488 |
| 9539 | Scuola dell'Angelo custode | — | Cannaregio | 45.4401811, 12.3363048 |
| 9566 | Testimoni di Geova | — | Cannaregio | 45.447517, 12.3257768 |
| 9569 | Oratorio di Santa Maria dell'Addolorata | — | Cannaregio | 45.4447215, 12.3211278 |
| 9617 | Chiesa di Cristo Re alla Celestia | — | Castello | 45.4380991, 12.3493237 |
| 9622 | Oratorio della Madre di Dio | — | Cannaregio | 45.4450877, 12.3211877 |
| 9625 | cappella del corpo di San Marco | — | Castello | 45.4384319, 12.3489733 |
| 9626 | Oratorio Briati | — | Murano | 45.453326, 12.353541 |
| 9938 | FONDAZIONE GIORGIO CINI | Promuovere il ripristino del complesso monumentale dell'Isola di San Giorgio e sviluppo del territorio sociale, culturale, artistico | Venezia Murano Burano | 45.42872, 12.34297 |
| 11911 | El gato de Ciòsa | Artwork | Chioggia | 45.223198, 12.280581 |
| 11915 | Refugium Peccatorum | Artwork | Chioggia | 45.216507, 12.277141 |
| 11928 | Putto che si bagna | Artwork | Chioggia | 45.216573, 12.277337 |
| 11977 | Insieme | Artwork | Mestre | 45.49287, 12.23963 |
| 11985 | Il segno di un sogno | Artwork | Mestre | 45.476634, 12.269419 |
| 11986 | La grande colonna | Artwork | Mestre | 45.476584, 12.268797 |
| 12026 | Torre dell'Orologio | Clock | Mestre | 45.494878, 12.242741 |

### 3.3. Las 2 filas sin coordenadas que quedaron fuera de `churches.csv`
| Full Name | Local Name | Island | lat | lng |
|---|---|---|---|---|
| Oratorio di S. Barnaba di Burano | San Barnaba in Burano | Burano | 0.0 | 0.0 |
| Chiesa di S. Angelo | San Angelo | Mazzorbo | 0.0 | 0.0 |
