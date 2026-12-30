# Cruce en seco: `churches.csv` vs `public.lugares` (`patrimonio`)

- **Total filas en `churches.csv`:** 144
- **Filas del CSV sin coordenadas válidas (`0.0` / `Unknown` / vacías):** 2
- **Grupo A (existen en Supabase y faltan coords o `notas_historicas`):** 7
- **Grupo B (existen en Supabase y ya tienen `notas_historicas`):** 111
- **Grupo C (no existen en Supabase — candidatas a alta nueva):** 26
- **Exportadas en `churches_to_translate.json`:** 33
- **Aportan coordenadas nuevas (Grupo A sin coords + Grupo C con coords):** 30
- **Aportan historia nueva (Grupo A sin nota + Grupo C con blurb):** 24
- **¿Aparece Oratorio Briati (id 9626)?:** NO
- **Coincidencias con las 24 filas SIN MATCH anteriores:** 1 -> [{'id': 9619, 'supabase_nombre': 'Ex chiesa di Santa Maria Ausiliatrice (vulgo San Gioacchin)', 'csv_full_name': 'Chiesa di S. Gioacchino'}]

## Ejemplos Grupo A (5)

| ID SB | Nombre Supabase | Full Name CSV | Island | Aporta coords | Aporta historia | Year Founded |
|---:|---|---|---|---|---|---|
| 9534 | Chiesa di San Gerardo Sagredo | Chiesa di S. Gerardo | Giudecca | No | Sí | 1963 |
| 9619 | Ex chiesa di Santa Maria Ausiliatrice (vulgo San Gioacchin) | Chiesa di S. Gioacchino | Castello | No | Sí | 1418 |
| 10356 | COMITATO FESTEGGIAMENTI SANT'ANTONIO PELLESTRINA | Sant'Antonio | Pellestrina | Sí | No | 1346 |
| 9552 | Oratorio della Beata Vergine Addolorata | Chiesa di S. Giustina | Castello | No | Sí | 600 |
| 10475 | LA NOCE | Chiesa della Croce | Giudecca | Sí | Sí | 1508 |

## Ejemplos Grupo B (5)

| ID SB | Nombre Supabase | Full Name CSV | Island | Year Founded | Current Use |
|---:|---|---|---|---|---|
| 9554 | Chiesa di San Canciano | Chiesa di S. Canciano | Cannaregio | 1351 | Active Church |
| 9565 | Chiesa delle Cappuccine | Chiesa di S. Girolomo | Cannaregio | 1425 | Closed to the Public |
| 9591 | San Barnaba | Chiesa di S. Barnaba | Dorsoduro | 1105 | Active Church |
| 9613 | Chiesa di Santa Maria delle Penitenti | Chiesa di S. Maria delle Penitenti | Cannaregio | 1763 | Under Construction |
| 9612 | Chiesa di Santa Maria Mater Domini | Chiesa di Maria Mater Domini | Santa Croce | 960 | Active Church |

## Ejemplos Grupo C — Candidatas nuevas (5)

| Full Name CSV | Local Name | Island | Lat | Lng | Year Founded | Current Use |
|---|---|---|---:|---:|---|---|
| Chiesa di S. Maria dei Servi | I Servi | Cannaregio | 45.444103 | 12.330882 | 1316 | Closed to the Public |
| Chiesa di S. Maria Elisabetta | Santa Maria Elisabetta | Lido | 45.417266 | 12.368855 | 1671 | Active Church |
| Chiesa di S. Maria dell'Assunzione | Santa Maria dell'Assunzione | Lido | 45.377473 | 12.337595 | 800 | Active Church |
| Chiesa di S. Fosca | Santa Fosca in Cannaregio | Cannaregio | 45.443051 | 12.33218 | 873 | Active Church |
| Suore Dorotee | Suore Dorotee | Cannaregio | 45.445719 | 12.325753 | 1838 | Nun Institute |
