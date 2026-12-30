# Dry-run: Limpieza geográfica de `asociaciones` y chequeo de 2 iglesias

## 1. Las 8 asociaciones fuera del bbox del Comune di Venezia (`-> NULL`)

| ID | Nombre | Dirección | Latitud | Longitud |
|---:|---|---|---:|---:|
| 15218 | ASSOCIAZIONE SPORTIVA KARATE DO SHOTOKAN MIRA | Vicolo Bergamo 8 30034 | 45.435671 | 12.1306801 |
| 15621 | ASSOCIAZIONE CENTRO SVILUPPO TERZO MONDO CE.SVI.TE.M. | Via Galli 17 30035 | 45.4875471 | 12.12064 |
| 15714 | ASSOCIAZIONE TRASPORTATORI VENDITORI DEL VENETO | Piazzetta degli Storti 6/5 30031 | 45.4256809 | 12.0731608 |
| 15716 | CIRCOLO NAUTICO PORTO S.MARGHERITA | Corso Pisa 19 - Porto Santa Margherita | 45.5880166 | 12.8539412 |
| 15876 | ASSOCIAZIONE GINNASTICA JESOLO | Via Aquileia 148 | 45.882838 | 13.4820746 |
| 16350 | VINCERE IL MOBBING | Viale Venezia 7 30171 | 45.5033952 | 12.6413753 |
| 17438 | TIGRE BIANCA ASSOCIAZIONE SPORTIVA DILETTANTISTICA | via Miranese, 102/D 30035 Mirano | 45.4980495 | 12.1228968 |
| 17595 | UPENDI APS | VIA ARGINE DESTRO CANALE TAGLIO, 51 30034 Mira | 45.4635895 | 12.1179484 |

## 2. Concentraciones >= 5 filas en la misma coordenada exacta (10 clusters)

- **Total filas en clusters de centroide falso (`-> NULL`):** 899
- **Total filas en edificios compartidos reales (conservar):** 133
- **Total filas a poner a NULL (8 fuera de bbox + 899 centroides falsos):** 907

| Coordenada `(lat, lon)` | Filas | Direcciones distintas | Diagnóstico | Ejemplos de direcciones |
|---|---:|---:|---|---|
| `(45.443826, 12.327037)` | 163 | 98 | **CENTROIDE FALSO -> poner a NULL** | Cannaregio 4057 30121 Venezia - SAN MARCO - C; Cannaregio 3974 30121 Venezia - SAN MARCO - C; Cannaregio 4901 30121 Venezia - SAN MARCO - C |
| `(45.433132, 12.319034)` | 103 | 65 | **CENTROIDE FALSO -> poner a NULL** | Dorsoduro 1262/A c/o Unesco Roste 30123 Venez; Dorsoduro 1726 30125 Venezia - SAN POLO - SAN; Dorsoduro 2408/B 30123 Venezia - SAN POLO - S |
| `(45.434829, 12.334025)` | 101 | 57 | **CENTROIDE FALSO -> poner a NULL** | San Marco 3789 30124 Venezia - SAN MARCO - CA; San Marco 3832 30124 Venezia - SAN MARCO - CA; San Marco 1663 30124 Venezia - SAN MARCO - CA |
| `(45.434701, 12.350913)` | 92 | 58 | **CENTROIDE FALSO -> poner a NULL** | Castello 3471 30122 Venezia - SAN MARCO - CAS; Castello 4912 30122 Venezia - SAN MARCO - CAS; Castello 2324 30122 Venezia - SAN MARCO - CAS |
| `(45.506018, 12.218723)` | 21 | 14 | **CENTROIDE FALSO -> poner a NULL** | Via Castellana 228 c/o Bar Antica Ciberia 301; Via Castellana 72 30174 Mestre - Venezia - CI; Via Castellana 8/D 30174 Mestre - Venezia - C |
| `(45.494728, 12.218466)` | 19 | 2 | **EDIFICIO COMPARTIDO REAL -> conservar** | VIA GAZZERA ALTA (Gazzera - Chirignago, Gazze; VIA GAZZERA ALTA (Gazzera - Chirignago, Gazze; VIA GAZZERA ALTA (Gazzera - Chirignago, Gazze |
| `(45.489451, 12.252287)` | 18 | 16 | **CENTROIDE FALSO -> poner a NULL** | Viale San Marco 80/D 30173 Mestre - Venezia -; Viale San Marco 184/c 30173 Mestre - Venezia ; VIALE SAN MARCO (Mestre Centro), 119 30173 Ve |
| `(45.492668, 12.239647)` | 16 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Poerio 1 c/o Centro Donna 30171 Mestre - ; Via Alessandro Poerio 1 c/o Centro Donna 3017; Via Alessandro Poerio 1 c/o Centro Donna 3017 |
| `(45.483681, 12.242152)` | 16 | 13 | **CENTROIDE FALSO -> poner a NULL** | Via Torino 107/A 30172 Mestre - Venezia - MES; Via Torino 11/C 30172 Mestre - Venezia - MEST; Via Torino 3 30172 Mestre - Venezia - MESTRE  |
| `(45.488546, 12.241348)` | 15 | 13 | **CENTROIDE FALSO -> poner a NULL** | Via Aleardo Aleardi 47, 47 30172 Mestre - Ven; Via Aleardo Aleardi 156 30172 Mestre - Venezi; Via Aleardo Aleardi 47, 47 30172 Mestre - Ven |
| `(45.441263, 12.327936)` | 15 | 4 | **CENTROIDE FALSO -> poner a NULL** | CALLE DEL CAPITELLO (CANNAREGIO), 3161/A 3012; CALLE DEL CAPITELLO (CANNAREGIO), 3269 30121 ; CALLE DEL CAPITELLO (CANNAREGIO), 3161 30121  |
| `(45.491549, 12.223875)` | 14 | 6 | **CENTROIDE FALSO -> poner a NULL** | Via Gazzera Alta 44, 44 30174 Mestre - Venezi; Via Gazzera Alta 44 c/o Ex Scuola Fabio Filzi; VIA GAZZERA ALTA NR. 44, 44 30174 VENEZIA - V |
| `(45.499493, 12.23736)` | 13 | 6 | **CENTROIDE FALSO -> poner a NULL** | Via Terraglio 43 c/o Centro Civico 30174 Mest; Via Terraglio 43 c/o CDQ N.12 30174 Mestre - ; Via Terraglio 43 30174 Mestre - Venezia - MES |
| `(45.501071, 12.247695)` | 13 | 7 | **CENTROIDE FALSO -> poner a NULL** | VIALE GIUSEPPE GARIBALDI (Carpenedo, Bissuola; Viale Giuseppe Garibaldi 87/10 30173 Mestre -; Viale Giuseppe Garibaldi 155/A c/o Centro Don |
| `(45.496697, 12.244611)` | 12 | 8 | **CENTROIDE FALSO -> poner a NULL** | Viale Garibaldi 155/A c/o Centro Donna 30172 ; Viale Giuseppe Garibaldi 134/C 30174 Mestre -; Viale Garibaldi 68, 68 30174 Mestre - Venezia |
| `(45.503518, 12.264632)` | 11 | 10 | **CENTROIDE FALSO -> poner a NULL** | Via San Donà 131/B 30173 Mestre - Venezia - C; Via San Donà 222/B 30174 Mestre - Venezia - C; Via San Donà 158/A 30173 Mestre - Venezia - C |
| `(45.486995, 12.242522)` | 11 | 9 | **CENTROIDE FALSO -> poner a NULL** | Corso del Popolo 215 30172 Mestre - Venezia -; Corso del Popolo 44/B 30172 Mestre - Venezia ; Corso del Popolo 32/2 30172 Mestre - Venezia  |
| `(45.503609, 12.230105)` | 10 | 6 | **CENTROIDE FALSO -> poner a NULL** | Via del Gazzato 4, 4 30173 Mestre - Venezia -; Via del Gazzato 4, 4 30174 Mestre - Venezia -; Via del Gazzato 4, 4 30173 Mestre - Venezia - |
| `(45.479551, 12.287712)` | 10 | 6 | **CENTROIDE FALSO -> poner a NULL** | PIAZZALE BERNARDINO ZENDRINI (Campalto), 14 3; PIAZZALE BERNARDINO ZENDRINI (Campalto), 7 30; PIAZZALE BERNARDINO ZENDRINI (Campalto), 22 3 |
| `(45.497705, 12.238868)` | 10 | 10 | **CENTROIDE FALSO -> poner a NULL** | VIA TORRE BELFREDO (Mestre Centro), 122 30174; VIA TORRE BELFREDO (Mestre Centro), 4 30174 V; Via Torre Belfredo 97/6 30174 Mestre - Venezi |
| `(45.486722, 12.242275)` | 10 | 7 | **CENTROIDE FALSO -> poner a NULL** | Corso del Popolo 85/A 30172 Mestre - Venezia ; Corso del Popolo 227/C, 227/C 30172 Mestre - ; Corso del Popolo 73 30172 Mestre - Venezia -  |
| `(45.48988, 12.243577)` | 9 | 7 | **CENTROIDE FALSO -> poner a NULL** | Via Andrea Costa 36 c/o Scuola Pellico 30172 ; Via Andrea Costa 2 30172 Mestre - Venezia - M; VIA ANDREA COSTA (Mestre Centro), 38/A 30172  |
| `(45.478003, 12.2177)` | 9 | 4 | **CENTROIDE FALSO -> poner a NULL** | VIA TRIESTE (Marghera - Chirignago - Chirigna; VIA TRIESTE (Marghera - Chirignago - Chirigna; Via Trieste 62 c/o Croci Paolo 30175 Marghera |
| `(45.488685, 12.241454)` | 9 | 9 | **CENTROIDE FALSO -> poner a NULL** | Via Paruta 4 30172 Mestre - Venezia - MESTRE ; Via Paruta 3 30172; Via Paruta 34 30172 Mestre - Venezia - MESTRE |
| `(45.486311, 12.236699)` | 9 | 6 | **CENTROIDE FALSO -> poner a NULL** | Via Dante Alighieri 3 30171 Mestre - Venezia ; Via Dante Alighieri 39 30171 Mestre - Venezia; Via Dante Alighieri 125 30171 Mestre - Venezi |
| `(45.442079, 12.328457)` | 8 | 4 | **CENTROIDE FALSO -> poner a NULL** | Santa Croce 1730 c/o Museo civico 30135 Venez; S. Croce 1730, 1730 30135 Venezia - Venezia; Santa Croce 1730 c/o Museo Civico di Storia N |
| `(45.470699, 12.230271)` | 8 | 2 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via Fratelli Bandiera 45 30175 Marghera - Ven; Via Fratelli Bandiera 45 30175 Marghera - Ven; Via Fratelli Bandiera 45 30175 Marghera - Ven |
| `(45.492342, 12.232215)` | 8 | 7 | **CENTROIDE FALSO -> poner a NULL** | Via Giuseppe Verdi 33  c/o Studio Sambo 30171; Via Giuseppe Verdi 34/B 30171 Mestre - Venezi; VIA GIUSEPPE VERDI (Mestre Centro), 132 30171 |
| `(45.489705, 12.294472)` | 8 | 1 | **EDIFICIO COMPARTIDO REAL -> conservar** | VIA GOBBI (Campalto - Carpenedo, Bissuola - F; VIA GOBBI (Campalto - Carpenedo, Bissuola - F; VIA GOBBI (Campalto - Carpenedo, Bissuola - F |
| `(45.501467, 12.25475)` | 8 | 5 | **CENTROIDE FALSO -> poner a NULL** | VIA CA' ROSSA (Carpenedo, Bissuola), 65/A 301; Via Ca'Rossa 30173 Venezia - Venezia Mestre; Via Ca' Rossa 46 30173 Mestre - Venezia - CAR |
| `(45.499746, 12.258225)` | 7 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | VIA SERGIO GORI (Carpenedo, Bissuola), 8 3017; Via Sergio Gori 8, 8 30174 Mestre - Venezia -; VIA SERGIO GORI (Carpenedo, Bissuola), 8 3017 |
| `(45.485079, 12.18867)` | 7 | 5 | **CENTROIDE FALSO -> poner a NULL** | Piazza San Giorgio c/o Canonica Parrocchia 30; Piazza San Giorgio 452, 452 30174 Venezia - V; Piazza San Giorgio c/o Canonica Parrocchia 30 |
| `(45.50336, 12.229365)` | 7 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Guglielmo Ciardi 37 30174 Mestre - Venezi; Via Guglielmo Ciardi 4 30174 Mestre - Venezia; Via Guglielmo Ciardi 37 30174 Mestre - Venezi |
| `(45.479551, 12.287711)` | 7 | 4 | **CENTROIDE FALSO -> poner a NULL** | Piazzale Bernardino Zendrini c/o Centro Music; Piazzale Bernardino Zendrini c/o Centro Socia; Piazzale Bernardino Zendrini 4 c/o Bar Jolly  |
| `(45.434396, 12.326088)` | 7 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | Dorsoduro 3246 30123 Venezia - SAN POLO - SAN; Dorsoduro 3246 30123 Venezia - SAN POLO - SAN; Dorsoduro 3246 30126 Venezia - SAN POLO - SAN |
| `(45.482885, 12.231934)` | 7 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Piave 214 c/o HTL Bologna 30171 Mestre - ; via Piave 214 c/o Hotel Bologna, 214 30171 Ve; Via Piave 214 c/o Hotel Bologna 30171 Mestre  |
| `(45.48544, 12.246204)` | 7 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Altobello 4 c/o Parrocchia Cuore Immacola; Via Altobello 7/B 30172 Mestre - Venezia - ME; Via Altobello 9 30172 Mestre - Venezia - CIPR |
| `(45.478727, 12.240312)` | 7 | 4 | **CENTROIDE FALSO -> poner a NULL** | Via delle Industrie 19/B/13 30175 Marghera - ; Via Delle Industrie 15 30175 Marghera - Venez; Via delle Industrie 27/5 30175 Marghera - MAR |
| `(45.484342, 12.185227)` | 7 | 1 | **EDIFICIO COMPARTIDO REAL -> conservar** | VIA MIRANESE (Chirignago - Chirignago, Gazzer; VIA MIRANESE (Chirignago - Chirignago, Gazzer; VIA MIRANESE (Chirignago - Chirignago, Gazzer |
| `(45.491732, 12.243201)` | 7 | 2 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via Paolo Sarpi 28 30172 Mestre - Venezia - M; Via Paolo Sarpi 28 30171 Mestre - Venezia - M; Via Paolo Sarpi 28 30171 Mestre - Venezia - M |
| `(45.488961, 12.239622)` | 7 | 7 | **CENTROIDE FALSO -> poner a NULL** | VIA CAPPUCCINA (Mestre Centro), 19/F 30172 Ve; Via Cappuccina 78 30172 Mestre - Venezia - ME; Via Cappuccina 55 30172 Mestre - Venezia - ME |
| `(45.476721, 12.225531)` | 6 | 4 | **CENTROIDE FALSO -> poner a NULL** | Piazza Sant'Antonio 7 30175 Marghera - Venezi; Piazza Sant'Antonio 2 30175 Marghera - Venezi; Piazza Sant'Antonio 8/A 30175 Marghera - Vene |
| `(45.503937, 12.265928)` | 6 | 4 | **CENTROIDE FALSO -> poner a NULL** | Vicolo della Pineta 8 c/o ex biblioteca 30174; Vicolo della Pineta 12/2 c/o M'Baye Papa Baba; Vicolo della Pineta 8 c/o ex biblioteca 30174 |
| `(45.437869, 12.336806)` | 6 | 1 | **EDIFICIO COMPARTIDO REAL -> conservar** | San Marco 5379 30124 Venezia - SAN MARCO - CA; San Marco 5379 30124 Venezia - SAN MARCO - CA; San Marco 5379 30124 Venezia - SAN MARCO - CA |
| `(45.477165, 12.217933)` | 6 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Trieste 62 c/o Croci Paolo 30175 Marghera; Via Trieste 125 30175 Marghera - Venezia - MA; Via Trieste 82 30175 Marghera - Venezia - MAR |
| `(45.467312, 12.221486)` | 6 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via della Rinascita 35 30175 Marghera - Venez; Via della Rinascita 29 30175 Marghera - Venez; Via Della Rinascita 173 30175 Marghera - Vene |
| `(45.397958, 12.358545)` | 6 | 1 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via Sandro Gallo 173 30126 Lido - Venezia - L; Via Sandro Gallo 173 30126 Lido - Venezia - L; Via Sandro Gallo 173 30126 Lido - Venezia - L |
| `(45.497372, 12.254885)` | 6 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Vettor Pisani 19 c/o Zampieri Stefano 301; Via Vettor Pisani 8 30173 Mestre - Venezia - ; Via Vettor Pisani 19 c/o Zampieri Stefano 301 |
| `(45.479834, 12.195309)` | 6 | 4 | **CENTROIDE FALSO -> poner a NULL** | Via Trieste 270 A 30174 Mestre - Venezia - CH; Via Trieste 247/A 30174 Mestre - Venezia - CH; Via Trieste 211 c/o Pizzeria Tris 30174 Mestr |
| `(45.49524, 12.235525)` | 6 | 4 | **CENTROIDE FALSO -> poner a NULL** | VIA OLIMPIA (Mestre Centro), 14 30174 Venezia; Via Olimpia,  12, 12 30172 Venezia Mestre - V; Via Olimpia 14 c/o palestra 30174 Mestre - Ve |
| `(45.484549, 12.24113)` | 6 | 1 | **EDIFICIO COMPARTIDO REAL -> conservar** | CORSO DEL POPOLO (Marghera - Mestre Centro), ; CORSO DEL POPOLO (Marghera - Mestre Centro), ; CORSO DEL POPOLO (Marghera - Mestre Centro),  |
| `(45.493084, 12.214597)` | 6 | 4 | **CENTROIDE FALSO -> poner a NULL** | Via Asseggiano 2 30174 Mestre - Venezia - CHI; Via Asseggiano 2 30174 Mestre - Venezia - CHI; Via Asseggiano 260 30174 Mestre - Venezia - C |
| `(45.496792, 12.238062)` | 6 | 4 | **CENTROIDE FALSO -> poner a NULL** | VIA LUIGI EINAUDI (Mestre Centro), 15 30174 V; Via Luigi Einaudi 24 30174 Mestre - Venezia -; VIA LUIGI EINAUDI (Mestre Centro), 74 30174 V |
| `(45.496323, 12.246777)` | 6 | 6 | **CENTROIDE FALSO -> poner a NULL** | Via Spalti 1 30173 Mestre - Venezia - MESTRE ; Via Spalti 32-E/2 30173 Mestre - Venezia - ME; Via Spalti 7 30173 Mestre - Venezia - MESTRE  |
| `(45.487772, 12.23579)` | 6 | 6 | **CENTROIDE FALSO -> poner a NULL** | Via Giovanni Felisati 54/B 30172 Mestre - Ven; Via Giovanni Felisati 5/18 30171 Mestre - Ven; Via Giovanni Felisati 16 30171 Mestre - Venez |
| `(45.513469, 12.210009)` | 6 | 2 | **EDIFICIO COMPARTIDO REAL -> conservar** | VIA CASTELLANA (Zelarino - Cipressina - Cipre; VIA CASTELLANA (Zelarino - Cipressina - Cipre; VIA CASTELLANA (Zelarino - Cipressina - Cipre |
| `(45.488313, 12.222994)` | 6 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Miranese 131 30174 Mestre - Venezia - CHI; Via Miranese 208 30174 Mestre - Venezia - CHI; Via Miranese 255 30174 Mestre - Venezia - CHI |
| `(45.437191, 12.33459)` | 5 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | c/o Ateneo Veneto san Marco 1897, 1897 30124 ; Venezia-Pellestrina Sestier Scarpa 1133, 1133; c/o Ateneo Veneto san Marco 1897, 1897 30124  |
| `(45.486522, 12.215222)` | 5 | 2 | **EDIFICIO COMPARTIDO REAL -> conservar** | VIA RIO CIMETTO (Chirignago, Gazzera), 32 301; VIA RIO CIMETTO (Chirignago, Gazzera), 32 301; VIA RIO CIMETTO (Chirignago, Gazzera), 32 301 |
| `(45.371938, 12.339316)` | 5 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | Rio Terra' 38 30126 Lido - Venezia - LIDO - A; Rio Terrà 38 c/o "La Casa del Fanciullo - Pat; Rio Terra' 38 30126 Lido - Venezia - LIDO - A |
| `(45.507041, 12.250096)` | 5 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via Portara 18 30174 Mestre - Venezia - CARPE; Via Portara 30 30174 Mestre - Venezia - CARPE; Via Portara 18 30174 Mestre - Venezia - CARPE |
| `(45.437272, 12.336656)` | 5 | 1 | **EDIFICIO COMPARTIDO REAL -> conservar** | San Marco 5043 30124 Venezia - SAN MARCO - CA; San Marco 5043 30124 Venezia - SAN MARCO - CA; San Marco 5043 30124 Venezia - SAN MARCO - CA |
| `(45.486274, 12.266044)` | 5 | 4 | **CENTROIDE FALSO -> poner a NULL** | VIA GUIDO CARRER (Carpenedo, Bissuola), 270 3; VIA GUIDO CARRER (Carpenedo, Bissuola), 65 30; VIA GUIDO CARRER (Carpenedo, Bissuola), 270 3 |
| `(45.484834, 12.223077)` | 5 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via Giustizia 21 c/o TAG 30174 Mestre - Venez; Via Giustizia 17 30174 Mestre - Venezia - CHI; Via Giustizia 17 30174 Mestre - Venezia - CHI |
| `(45.497878, 12.254702)` | 5 | 3 | **EDIFICIO COMPARTIDO REAL -> conservar** | Via Servi di Maria 14 30173 Mestre - Venezia ; Via Servi di Maria 14 30173 Mestre - Venezia ; Via Servi di Maria 12 30173 Mestre - Venezia  |
| `(45.486971, 12.242569)` | 5 | 4 | **CENTROIDE FALSO -> poner a NULL** | Via Milano 65 30172 Mestre - Venezia - MESTRE; Via Milano 65 30172 Mestre - Venezia - MESTRE; Via Milano 13 30172 Mestre - Venezia - MESTRE |
| `(45.488436, 12.234613)` | 5 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Piave 161/2 30171 Mestre - Venezia - MEST; Via Piave 64/2-3 c/o studio professionale 301; Via Piave 29/C 30171 Mestre - Venezia - MESTR |
| `(45.497749, 12.240195)` | 5 | 5 | **CENTROIDE FALSO -> poner a NULL** | VIA JACOPO FILIASI (Mestre Centro), 61 30174 ; Via Jacopo Filiasi 55 30174 Mestre - Venezia ; Via Filiasi 42 30174 Mestre - Venezia - MESTR |
| `(45.452812, 12.209005)` | 5 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Colombara 191 30176 Malcontenta - Venezia; Via Colombara 179 30176 Malcontenta - Venezia; Via Colombara 66 30175 Marghera - Venezia - M |
| `(45.493133, 12.246996)` | 5 | 4 | **CENTROIDE FALSO -> poner a NULL** | Viale San Marco 152 30174 Mestre - Venezia - ; Viale San Marco 184 c/o Centro Civico 30174 M; Viale San Marco 184 c/o Centro Civico 30174 M |
| `(45.364181, 12.293328)` | 5 | 2 | **EDIFICIO COMPARTIDO REAL -> conservar** | *; *; * |
| `(45.491926, 12.245365)` | 5 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Forte Marghera 7 30172 Mestre - Venezia -; VIA FORTE MARGHERA (Mestre Centro), 121/B 301; Via Forte Marghera 67 30172 Mestre - Venezia  |
| `(45.489627, 12.269467)` | 5 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Camporese 229 c/o Mazzeni Gian Pietro 301; Via Aldo Camporese 221 c/o Pavan Gianni 30173; Via Camporese 229 30173 Mestre - Venezia - CA |
| `(45.476143, 12.225624)` | 5 | 4 | **CENTROIDE FALSO -> poner a NULL** | Piazzale del Municipio 14 - Marghera, 14 3017; PIAZZALE DEL MUNICIPIO (Marghera), 14 30175 V; Piazzale Municipio 14 c/o Centro Gardenia 301 |
| `(45.496393, 12.24158)` | 5 | 5 | **CENTROIDE FALSO -> poner a NULL** | Via Daniele Manin 33 30174 Mestre - Venezia -; Via Daniele Manin 91 30174 Mestre - Venezia -; Via Manin 69 30174 Mestre - Venezia - MESTRE  |

## 3. Comprobación de las 2 iglesias sin coordenadas de `churches.csv`

### `Oratorio di S. Barnaba di Burano` (Burano)
- Coincidencias en `public.lugares` (`patrimonio`): 1 -> `id=9591` San Barnaba

### `Chiesa di S. Angelo` (Mazzorbo)
- Coincidencias en `public.lugares` (`patrimonio`): 4 -> `id=9481` Chiesa di San Michele Arcangelo, `id=9539` Scuola dell'Angelo custode, `id=9587` San Raffaele Arcangelo, `id=17615` Chiesa di Santa Caterina di Mazzorbo
