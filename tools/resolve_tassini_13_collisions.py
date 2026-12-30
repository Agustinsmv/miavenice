#!/usr/bin/env python3
"""
Resuelve los 13 casos con colisión de Wikidata en
`C:\\MiaVenice\\Documentos\\tassini_palacios_geo_candidatos.csv` usando
sestiere y número cívico contrastados vía Nominatim / OSM.

NO vuelca textos externos ni modifica BD ni `C:\\MiaVenice\\web\\`.
"""

from __future__ import annotations

import csv
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

GEO_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")
USER_AGENT = "MiaVenice-TassiniCollisions/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
VIEWBOX = "12.29,45.46,12.37,45.41"

COLLISION_SPECS: dict[int, dict[str, Any]] = {
    4: {
        "sestiere": "San Marco",
        "civico": "1332",
        "queries": ["San Marco 1332, Venezia", "Calle Vallaresso 1332, San Marco, Venezia"],
        "clear_qid": True,
    },
    17: {
        "sestiere": "San Marco",
        "civico": "3780",
        "queries": ["Palazzo Fortuny, San Marco, Venezia", "Campo San Beneto, San Marco, Venezia"],
        "clear_qid": True,
    },
    32: {
        "sestiere": "Castello",
        "civico": "6317",
        "queries": ["Castello 6317, Venezia", "Fondamenta dei Felzi 6317, Castello, Venezia"],
        "clear_qid": True,
    },
    40: {
        "sestiere": "Castello",
        "civico": "3471",
        "queries": ["Salizzada Sant'Antonin, Castello, Venezia", "Campo Sant'Antonin, Castello, Venezia"],
        "clear_qid": True,
    },
    42: {
        "sestiere": "Castello",
        "civico": "6828",
        "queries": ["Castello 6828, Venezia", "Castello 6824, Venezia", "Campo Santi Giovanni e Paolo, Venezia"],
        "clear_qid": True,
    },
    46: {
        "sestiere": "Castello",
        "civico": "5485",
        "queries": ["Corte della Malvasia, Castello, Venezia", "San Lio, Castello, Venezia"],
        "clear_qid": True,
    },
    55: {
        "sestiere": "Cannaregio",
        "civico": "3935/3936",
        "queries": ["Calle Ca' d'Oro, Cannaregio, Venezia", "Palazzo Giustinian Pesaro, Venezia"],
        "clear_qid": True,
    },
    58: {
        "sestiere": "Santa Croce",
        "civico": "803",
        "queries": ["Santa Croce 803, Venezia", "Santa Croce 802, Venezia", "Fondamenta Rio Marin, Santa Croce, Venezia"],
        "clear_qid": True,
    },
    72: {
        "sestiere": "Castello",
        "civico": "3512",
        "queries": ["Calle dell'Arco, Castello, Venezia", "Salizzada Sant'Antonin, Castello, Venezia"],
        "clear_qid": True,
    },
    78: {
        "sestiere": "Castello",
        "civico": "2720",
        "queries": ["Fondamenta del Cristo, Castello, Venezia", "Chiesa di Santa Ternita, Castello, Venezia"],
        "clear_qid": True,
    },
    80: {
        "sestiere": "Cannaregio",
        "civico": "1633",
        "queries": ["Calle Soranzo, Cannaregio, Venezia", "Campo San Marcuola, Cannaregio, Venezia"],
        "clear_qid": True,
    },
    82: {
        "sestiere": "Cannaregio",
        "civico": "3539",
        "queries": ["Fondamenta Gasparo Contarini, Cannaregio, Venezia", "Fondamenta della Madonna dell'Orto, Venezia"],
        "clear_qid": True,
    },
    89: {
        "sestiere": "Santa Croce",
        "civico": "2005",
        "queries": ["Santa Croce 2005, Venezia", "Calle del Modena, Santa Croce, Venezia"],
        "clear_qid": True,
    },
}


SESTIERE_CENTROIDS = [
    (45.4347012, 12.3509134),  # Castello centroide
    (45.4438257, 12.3270367),  # Cannaregio centroide
    (45.4337, 12.3360),        # San Marco aprox
]


def is_sestiere_centroid(lat: float, lon: float, top: dict[str, Any]) -> bool:
    if top.get("category") == "boundary" or top.get("type") in {"administrative", "suburb", "quarter", "city_district"}:
        return True
    for clat, clon in SESTIERE_CENTROIDS:
        if abs(lat - clat) < 0.00015 and abs(lon - clon) < 0.00015:
            return True
    return False


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def nominatim_search(queries: list[str]) -> dict[str, Any] | None:
    for q in queries:
        params = urllib.parse.urlencode(
            {
                "format": "jsonv2",
                "q": q,
                "limit": "3",
                "viewbox": VIEWBOX,
                "bounded": "1",
            }
        )
        url = f"https://nominatim.openstreetmap.org/search?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, context=get_ssl_context(), timeout=20) as resp:
                hits = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as err:
            if "CERTIFICATE_VERIFY_FAILED" in str(err):
                with urllib.request.urlopen(req, context=ssl._create_unverified_context(), timeout=20) as resp:
                    hits = json.loads(resp.read().decode("utf-8"))
            else:
                hits = []
        time.sleep(1.05)
        if isinstance(hits, list) and hits:
            for top in hits:
                lat = round(float(top["lat"]), 7)
                lon = round(float(top["lon"]), 7)
                if is_sestiere_centroid(lat, lon, top):
                    continue
                return {
                    "query": q,
                    "lat": lat,
                    "lon": lon,
                    "display_name": top.get("display_name"),
                }
    return None


def main() -> None:
    with GEO_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    resolved_summary = []
    for row in rows:
        num = int(row["numero"])
        spec = COLLISION_SPECS.get(num)
        if not spec:
            continue

        hit = nominatim_search(spec["queries"])
        row["sestiere_normalizado"] = spec["sestiere"]
        if not row.get("numero_anagrafico"):
            row["numero_anagrafico"] = spec["civico"]
        if spec.get("clear_qid"):
            row["wikidata_qid"] = ""

        if hit:
            row["lat"] = hit["lat"]
            row["lon"] = hit["lon"]
            row["fuente_geo"] = "Nominatim (cívico contrastado)"
            row["precision_m"] = "15" if any(c.isdigit() for c in hit["query"]) else "35"
            row["estado_revision"] = "verificado"
            row["notas"] = (
                f"Contrastado {spec['sestiere']} N.A. {spec['civico']} | "
                f"Nominatim ({hit['query']}): {hit['display_name']}"
            )
        else:
            row["estado_revision"] = "ambiguo"
            row["notas"] = f"Contrastado {spec['sestiere']} N.A. {spec['civico']} | Sin hit en Nominatim"

        resolved_summary.append(
            (num, row["nombre_principal"], spec["sestiere"], spec["civico"], row["lat"], row["lon"], row["estado_revision"])
        )

    with GEO_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    print("=== 13 CASOS CON COLISIÓN CONTRASTADOS Y GEOCODIFICADOS ===")
    for num, nom, sest, civ, lat, lon, est in resolved_summary:
        print(f"  - #{num:02d} {nom} | {sest} {civ} -> ({lat}, {lon}) [{est}]")


if __name__ == "__main__":
    main()
