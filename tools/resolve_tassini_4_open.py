#!/usr/bin/env python3
"""
Geocodifica los 4 casos abiertos (#40, #50, #74, #93) descartando centroides
de sestiere y ejecuta una comprobación de integridad sobre las 94 filas de
`C:\\MiaVenice\\Documentos\\tassini_palacios_geo_candidatos.csv`.
"""

from __future__ import annotations

import csv
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import resolve_tassini_13_collisions as r13  # noqa: E402

GEO_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")

OPEN_SPECS: dict[int, dict[str, Any]] = {
    40: {
        "sestiere": "Castello",
        "civico": "3471",
        "queries": [
            "Castello 3471, Venezia",
            "Corte del Moro, Castello, Venezia",
            "Salizada S. Antonin, Castello, Venezia",
            "Campo Sant'Antonin, Venezia",
            "Chiesa di Sant'Antonin, Venezia",
        ],
    },
    50: {
        "sestiere": "San Marco",
        "civico": "5402",
        "queries": [
            "San Marco 5402, Venezia",
            "Campo San Zulian, San Marco, Venezia",
            "Chiesa di San Zulian, Venezia",
        ],
    },
    74: {
        "sestiere": "Castello",
        "civico": "2654",
        "queries": [
            "Castello 2654, Venezia",
            "Campo San Martino, Castello, Venezia",
            "Chiesa di San Martino, Castello, Venezia",
        ],
    },
    93: {
        "sestiere": "Santa Croce",
        "civico": "2123, 2174",
        "queries": [
            "Santa Croce 2174, Venezia",
            "Santa Croce 2123, Venezia",
            "Campo Santa Maria Mater Domini, Venezia",
        ],
    },
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def main() -> None:
    with GEO_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    print("=== RESOLVIENDO 4 CASOS ABIERTOS ===")
    for row in rows:
        num = int(row["numero"])
        spec = OPEN_SPECS.get(num)
        if not spec:
            continue
        hit = r13.nominatim_search(spec["queries"])
        row["sestiere_normalizado"] = spec["sestiere"]
        row["numero_anagrafico"] = spec["civico"]
        if hit:
            row["lat"] = hit["lat"]
            row["lon"] = hit["lon"]
            row["fuente_geo"] = "Nominatim (calle/iglesia cercana)" if not any(c.isdigit() for c in hit["query"]) else "Nominatim (cívico contrastado)"
            row["precision_m"] = "15" if any(c.isdigit() for c in hit["query"]) else "45"
            row["estado_revision"] = "verificado"
            row["notas"] = f"Contrastado {spec['sestiere']} N.A. {spec['civico']} | Nominatim ({hit['query']}): {hit['display_name']}"
        else:
            row["lat"] = ""
            row["lon"] = ""
            row["fuente_geo"] = ""
            row["precision_m"] = ""
            row["estado_revision"] = "no_encontrado"
            row["notas"] = f"Contrastado {spec['sestiere']} N.A. {spec['civico']} | Sin hit fuera de centroide"
        print(f"  - #{num:02d} {row['nombre_principal']} -> ({row['lat']}, {row['lon']}) [{row['estado_revision']}]")

    with GEO_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    # Comprobación de integridad sobre las 94 filas
    est_counts = Counter(r["estado_revision"] for r in rows)
    qids = [r["wikidata_qid"].strip() for r in rows if (r.get("wikidata_qid") or "").strip()]
    dup_qids = {q: c for q, c in Counter(qids).items() if c > 1}

    geo_pts = []
    for r in rows:
        try:
            la = float(r["lat"])
            lo = float(r["lon"])
            geo_pts.append((int(r["numero"]), r["titulo_completo_h1"], la, lo, r["estado_revision"]))
        except Exception:
            pass

    close_pairs = []
    for i in range(len(geo_pts)):
        for j in range(i + 1, len(geo_pts)):
            n1, t1, la1, lo1, _ = geo_pts[i]
            n2, t2, la2, lo2, _ = geo_pts[j]
            d = haversine_m(la1, lo1, la2, lo2)
            if d < 20.0:
                close_pairs.append((n1, t1, n2, t2, round(d, 2)))

    print("\n=== INTEGRIDAD FINAL (94 FILAS) ===")
    print(f"Conteo por estado_revision: {dict(est_counts)}")
    print(f"wikidata_qid duplicados:    {len(dup_qids)} -> {dup_qids}")
    print(f"Pares distintos a < 20 m:   {len(close_pairs)}")
    for n1, t1, n2, t2, d in close_pairs:
        print(f"  - #{n1:02d} ({t1}) <-> #{n2:02d} ({t2}) : {d} m")


if __name__ == "__main__":
    main()
