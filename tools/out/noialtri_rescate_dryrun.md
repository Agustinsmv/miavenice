# Plan en seco: Rescate de `asociaciones` (`publico='venecianos'`) sin coordenadas

- **Total universo analizado (NULL actuales + backup limpiado):** 1504

## 1. Clasificación rápida
- **Fuera del Comune di Venezia (Martellago, Spinea, Asolo, Mira, etc.):** 66
- **Dentro del Comune (Venecia histórica, islas, Mestre, Marghera):** 1438
  - Con calle/campo/fondamenta/sestiere identificable: **1369**
  - Con `c/o` o centro cívico real (transversal): **130**
  - Texto ambiguo o vacío (sin vía identificable): **69**

## 2. Reintento controlado (`geocode_albo_batch.py --dry-run`)
- **Entradas ya en `albo_geocode_cache.json`:** 2007
- **Consultas únicas NUEVAS dentro del Comune con vía identificable:** 192
- **Tiempo estimado a 1,1 s/req:** ~**3.5 minutos**

### Muestra de direcciones ambiguas / vacías (5)
| ID | Nombre | Dirección |
|---:|---|---|
| 9628 | CENTRO MUSICA BURANO | San Martino Sinistro, 4, 4 30142 Venezia - Venezia |
| 9728 | LA SCHOLA ASSOCIAZIONE ARTE CULTURA VENEZIA | Casella Postale 517 |
| 9749 | CORO SERENISSIMA VENEZIA | VILLAGGIO LAGUNA P.LE ZENDRINI 17, 17 30173 VENEZIA - VENEZIA |
| 9780 | SOCIETÀ VENEZIANA DI SCIENZE NATURALI - APS | S. Croce 1730, 1730 30135 Venezia - Venezia |
| 9917 | CIRCOLO FILATELICO NUMISMATICO MESTRINO ALDO ZAMPARO | Casella Postale 3222 |

### Muestra de direcciones con `c/o` o centro cívico dentro del Comune (5)
| ID | Nombre | Dirección | Limpia propuesta |
|---:|---|---|---|
| 9638 | SOCIETÀ VENEZIANA DI MICOLOGIA | Santa Croce 1730 c/o Museo civico 30135 Venezia - SAN POLO - SANTA CROCE - DORSODURO - GIUDECCA | Santa Croce 1730 30135 Venezia |
| 9653 | ASSOCIAZIONE ITALIANA TRADUTTORI ED INTERPRETI AITI | Dorsoduro 1262/A c/o Unesco Roste 30123 Venezia - SAN POLO - SANTA CROCE - DORSODURO - GIUDECCA | Dorsoduro 1262/A 30123 Venezia |
| 9671 | COMITATO PROVINCIALE ISTITUTO PER LA STORIA DEL RISORGIMENTO ITALIANO | San Marco 1897 c/o Ateneo Veneto 30124 Venezia - SAN MARCO - CASTELLO - CANNAREGIO | San Marco 1897 30124 Venezia |
| 9691 | GRUPPO FOTOGRAFICO LAGUNA GFL | Cannaregio - San Canciano 6029 c/o Catullo 30121 Venezia - SAN MARCO - CASTELLO - CANNAREGIO | Cannaregio - San Canciano 6029 30121 Venezia |
| 9711 | COMITATO FESTEGGIAMENTI TRIVIGNANO | Via Castellana 228 c/o Bar Antica Ciberia 30174 Mestre - Venezia - CIPRESSINA - ZELARINO - TRIVIGNANO | Via Castellana 228 30174 Mestre, Venezia |
