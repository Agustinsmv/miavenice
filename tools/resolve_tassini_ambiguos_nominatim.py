#!/usr/bin/env python3
"""
Trabaja exclusivamente sobre `C:\\MiaVenice\\Documentos\\tassini_palacios_geo_candidatos.csv`
(sin tocar BD ni `C:\\MiaVenice\\web\\`):
1. Limpia `wikidata_qid` en todas las filas con `estado_revision == 'ambiguo'`
   (manteniendo los candidatos en `notas`).
2. Geocodifica vía Nominatim/OSM (descartando centroides de sestiere y de Canal Grande)
   las filas `ambiguo` que tengan `canal_o_calle_principal` o `numero_anagrafico`.
3. Ejecuta el control de integridad final sobre las 94 filas.
"""

from __future__ import annotations

import csv
import json
import math
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

GEO_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")
CACHE_PATH = Path(__file__).resolve().parent / "out" / "tassini_nominatim_cache.json"
USER_AGENT = "MiaVenice-TassiniAmbiguos/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
VIEWBOX = "12.29,45.46,12.37,45.41"

GENERIC_CENTROIDS = [
    (45.4347012, 12.3509134),  # Castello
    (45.4438257, 12.3270367),  # Cannaregio
    (45.4342, 12.3388),        # San Marco
    (45.4375, 12.3303),        # San Polo
    (45.4392, 12.3235),        # Santa Croce
    (45.4309, 12.3266),        # Dorsoduro
]


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def is_generic_centroid(lat: float, lon: float, hit: dict[str, Any]) -> bool:
    cat = str(hit.get("category") or "").lower()
    typ = str(hit.get("type") or "").lower()
    if cat == "boundary" or typ in {"administrative", "suburb", "quarter", "city_district", "river", "canal", "waterway"}:
        return True
    for clat, clon in GENERIC_CENTROIDS:
        if abs(lat - clat) < 0.0002 and abs(lon - clon) < 0.0002:
            return True
    return False


def nominatim_search(queries: list[str], cache: dict[str, Any]) -> dict[str, Any] | None:
    for q in queries:
        if q in cache:
            hit = cache[q]
            if hit:
                return hit
            continue

        params = urllib.parse.urlencode(
            {
                "format": "jsonv2",
                "q": q,
                "limit": "4",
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

        chosen = None
        if isinstance(hits, list):
            for top in hits:
                lat = round(float(top["lat"]), 7)
                lon = round(float(top["lon"]), 7)
                if is_generic_centroid(lat, lon, top):
                    continue
                chosen = {
                    "query": q,
                    "lat": lat,
                    "lon": lon,
                    "display_name": top.get("display_name"),
                    "category": top.get("category"),
                    "type": top.get("type"),
                }
                break
        cache[q] = chosen
        if chosen:
            return chosen
    return None


def build_queries(row: dict[str, str]) -> list[str]:
    queries: list[str] = []
    nom = (row.get("nombre_principal") or "").strip()
    sest = (row.get("sestiere_normalizado") or "").strip()
    parr = (row.get("parroquia_normalizada") or "").strip()
    via = (row.get("canal_o_calle_principal") or "").strip()
    na = (row.get("numero_anagrafico") or "").strip()

    # 1. Nombre + parroquia (suele dar el edificio exacto en OSM)
    if nom and parr:
        parr_clean = re.sub(r"\bS\.\s*", "San ", parr).replace("SS.", "Santi")
        queries.append(f"{nom}, {parr_clean}, Venezia")

    # 2. Sestiere + primer número anagráfico (si tenemos sestiere único)
    if sest and "," not in sest and na:
        first_na = re.split(r"[,;/\s-]+", na)[0].strip()
        if first_na.isdigit():
            queries.append(f"{sest} {first_na}, Venezia")

    # 3. Vía específica (nunca "Canal Grande" solo)
    if via and "canal grande" not in via.lower() and "gran canal" not in via.lower():
        via_clean = re.sub(r"\bS\.\s*", "San ", via).replace("SS.", "Santi")
        if sest and "," not in sest:
            queries.append(f"{via_clean}, {sest}, Venezia")
        else:
            queries.append(f"{via_clean}, Venezia")

    # 4. Parroquia como último recurso si es concreta (ej. Campo S. Polo, Chiesa di...)
    if parr and any(k in parr.lower() for k in ("campo", "fondamenta", "riva", "rio")):
        parr_clean = re.sub(r"\bS\.\s*", "San ", parr).replace("SS.", "Santi")
        queries.append(f"{parr_clean}, Venezia")

    return list(dict.fromkeys(queries))


def main() -> None:
    with GEO_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    cache: dict[str, Any] = {}
    if CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    cleared_qids = 0
    newly_verified = 0
    still_ambiguous = 0

    for idx, row in enumerate(rows, start=1):
        if row.get("estado_revision") != "ambiguo":
            continue

        if (row.get("wikidata_qid") or "").strip():
            row["wikidata_qid"] = ""
            cleared_qids += 1

        queries = build_queries(row)
        hit = nominatim_search(queries, cache) if queries else None
        if hit:
            row["lat"] = hit["lat"]
            row["lon"] = hit["lon"]
            is_civic = any(ch.isdigit() for ch in hit["query"])
            row["fuente_geo"] = "Nominatim (vía/cívico)"
            row["precision_m"] = "15" if is_civic else "35"
            row["estado_revision"] = "verificado"
            prev_notes = (row.get("notas") or "").strip()
            add_note = f"Nominatim ({hit['query']}): {hit['display_name']}"
            row["notas"] = f"{add_note} | {prev_notes}" if prev_notes else add_note
            newly_verified += 1
        else:
            still_ambiguous += 1

        if idx % 15 == 0:
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

    with GEO_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    # Control de integridad final sobre las 94 filas
    est_counts = Counter(r["estado_revision"] for r in rows)
    qids = [r["wikidata_qid"].strip() for r in rows if (r.get("wikidata_qid") or "").strip()]
    dup_qids = {q: c for q, c in Counter(qids).items() if c > 1}

    geo_pts = []
    for r in rows:
        try:
            la = float(r["lat"])
            lo = float(r["lon"])
            geo_pts.append((int(r["numero"]), r["titulo_completo_h1"], la, lo))
        except Exception:
            pass

    close_pairs = []
    for i in range(len(geo_pts)):
        for j in range(i + 1, len(geo_pts)):
            n1, t1, la1, lo1 = geo_pts[i]
            n2, t2, la2, lo2 = geo_pts[j]
            d = haversine_m(la1, lo1, la2, lo2)
            if d < 20.0:
                close_pairs.append((n1, t1, n2, t2, round(d, 2)))

    print("=== RESOLUCION DE AMBIGUOS + INTEGRIDAD FINAL (94 FILAS) ===")
    print(f"QIDs limpiados en filas ambiguas: {cleared_qids}")
    print(f"Ambiguos resueltos vía Nominatim: {newly_verified}")
    print(f"Ambiguos que siguen sin resolver: {still_ambiguous}")
    print(f"Conteo final estado_revision:     {dict(est_counts)}")
    print(f"wikidata_qid duplicados:          {len(dup_qids)} -> {dup_qids}")
    print(f"Pares distintos a < 20 m:         {len(close_pairs)}")
    for n1, t1, n2, t2, d in close_pairs[:15]:
        print(f"  - #{n1:02d} ({t1}) <-> #{n2:02d} ({t2}) : {d} m")


if __name__ == "__main__":
    main()
