#!/usr/bin/env python3
"""
Barrido en modo SOLO LECTURA sobre las 37 filas 'ambiguo' de
`C:\\MiaVenice\\Documentos\\tassini_palacios_geo_candidatos.csv` usando
Overpass API (`https://overpass-api.de/api/interpreter`).

Guarda la salida en:
  `C:\\MiaVenice\\Documentos\\tassini_palacios_geo_candidatos_osm.csv`
(sin sobrescribir el CSV original ni tocar BD ni `C:\\MiaVenice\\web\\`).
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

IN_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos_osm.csv")

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "MiaVenice-TassiniOSMSweep/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
OVERPASS_DELAY_SEC = 1.2

SESTIERE_BBOX: dict[str, tuple[float, float, float, float]] = {
    "San Marco": (45.430, 12.327, 45.439, 12.343),
    "Castello": (45.426, 12.338, 45.442, 12.365),
    "Cannaregio": (45.438, 12.315, 45.449, 12.342),
    "Dorsoduro": (45.427, 12.313, 45.436, 12.337),
    "San Polo": (45.434, 12.325, 45.440, 12.336),
    "Santa Croce": (45.435, 12.315, 45.443, 12.333),
}
DEFAULT_BBOX = (45.426, 12.313, 45.449, 12.365)

PARISH_TO_SESTIERE: list[tuple[str, str]] = [
    ("luca", "San Marco"),
    ("samuele", "San Marco"),
    ("benedetto", "San Marco"),
    ("beneto", "San Marco"),
    ("mois", "San Marco"),
    ("angelo", "San Marco"),
    ("fantin", "San Marco"),
    ("maurizio", "San Marco"),
    ("marco", "San Marco"),
    ("polo", "San Polo"),
    ("silvestro", "San Polo"),
    ("tom", "San Polo"),
    ("aponal", "San Polo"),
    ("apollinare", "San Polo"),
    ("cassiano", "San Polo"),
    ("fosca", "Cannaregio"),
    ("apostoli", "Cannaregio"),
    ("ermagora", "Cannaregio"),
    ("marcuola", "Cannaregio"),
    ("geremia", "Cannaregio"),
    ("sofia", "Cannaregio"),
    ("felice", "Cannaregio"),
    ("ort", "Cannaregio"),
    ("canciano", "Cannaregio"),
    ("canzian", "Cannaregio"),
    ("giobbe", "Cannaregio"),
    ("servi", "Cannaregio"),
    ("mater domini", "Santa Croce"),
    ("simeone", "Santa Croce"),
    ("stae", "Santa Croce"),
    ("eustachio", "Santa Croce"),
    ("giacomo dell'orio", "Santa Croce"),
    ("pantaleone", "Dorsoduro"),
    ("pantalon", "Dorsoduro"),
    ("barnaba", "Dorsoduro"),
    ("trovaso", "Dorsoduro"),
    ("carit", "Dorsoduro"),
    ("vio", "Dorsoduro"),
    ("ternita", "Castello"),
    ("antonin", "Castello"),
    ("martino", "Castello"),
    ("marina", "Castello"),
    ("lio", "Castello"),
    ("formosa", "Castello"),
    ("giovanni e paolo", "Castello"),
    ("severo", "Castello"),
    ("pietro", "Castello"),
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


def infer_sestiere(row: dict[str, str]) -> str | None:
    sest = (row.get("sestiere_normalizado") or "").strip()
    if sest in SESTIERE_BBOX:
        return sest
    blob = f"{row.get('parroquia_normalizada', '')} {row.get('titulo_completo_h1', '')}".lower()
    for kw, target in PARISH_TO_SESTIERE:
        if kw in blob:
            return target
    return None


def overpass_query(ql: str) -> list[dict[str, Any]]:
    payload = urllib.parse.urlencode({"data": ql}).encode("utf-8")
    req = urllib.request.Request(
        OVERPASS_URL,
        data=payload,
        headers={"User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, context=get_ssl_context(), timeout=40) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            with urllib.request.urlopen(req, context=ssl._create_unverified_context(), timeout=40) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        else:
            data = {}
    time.sleep(OVERPASS_DELAY_SEC)
    return data.get("elements", []) if isinstance(data, dict) else []


def extract_coords(el: dict[str, Any]) -> tuple[float, float] | None:
    lat = el.get("lat")
    lon = el.get("lon")
    if (lat is None or lon is None) and isinstance(el.get("center"), dict):
        lat = el["center"].get("lat")
        lon = el["center"].get("lon")
    if lat is None or lon is None:
        return None
    return round(float(lat), 7), round(float(lon), 7)


def main() -> None:
    with IN_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    new_hits: list[dict[str, Any]] = []
    ambiguous_rows = [r for r in rows if r.get("estado_revision") == "ambiguo"]
    print(f"1. Barriendo {len(ambiguous_rows)} filas 'ambiguo' contra Overpass API...")

    for idx, row in enumerate(ambiguous_rows, start=1):
        sest = infer_sestiere(row)
        bbox = SESTIERE_BBOX.get(sest or "", DEFAULT_BBOX)
        bbox_str = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}"

        na_raw = (row.get("numero_anagrafico") or "").strip()
        first_na = re.split(r"[,;/\s-]+", na_raw)[0].strip() if na_raw else ""

        matched = False

        # Intento 1: addr:housenumber exacto en el bbox del sestiere
        if first_na.isdigit():
            ql_hn = f"""
[out:json][timeout:30];
nwr["addr:housenumber"="{first_na}"]({bbox_str});
out center tags;
""".strip()
            els = overpass_query(ql_hn)
            if len(els) == 1:
                coords = extract_coords(els[0])
                if coords:
                    row["lat"], row["lon"] = coords
                    row["fuente_geo"] = "OSM Overpass housenumber"
                    row["precision_m"] = "15"
                    row["estado_revision"] = "ambiguo_osm_civico"
                    if sest and not row.get("sestiere_normalizado"):
                        row["sestiere_normalizado"] = sest
                    osm_ref = f"{els[0].get('type')}/{els[0].get('id')}"
                    osm_name = (els[0].get("tags") or {}).get("name") or ""
                    prev = (row.get("notas") or "").strip()
                    note = f"Overpass housenumber={first_na} ({sest or 'centro'}) -> {osm_ref} {osm_name}".strip()
                    row["notas"] = f"{note} | {prev}" if prev else note
                    new_hits.append(dict(row))
                    matched = True

        # Intento 2: name o alt_name exacto en el bbox del sestiere
        if not matched:
            nom = (row.get("nombre_principal") or "").strip()
            if nom:
                escaped_nom = re.escape(nom).replace('"', '\\"')
                ql_name = f"""
[out:json][timeout:30];
(
  nwr["name"~"^{escaped_nom}$",i]({bbox_str});
  nwr["alt_name"~"^{escaped_nom}$",i]({bbox_str});
);
out center tags;
""".strip()
                els = overpass_query(ql_name)
                if len(els) == 1:
                    coords = extract_coords(els[0])
                    if coords:
                        row["lat"], row["lon"] = coords
                        row["fuente_geo"] = "OSM Overpass name"
                        row["precision_m"] = "25"
                        row["estado_revision"] = "ambiguo_osm_nombre"
                        if sest and not row.get("sestiere_normalizado"):
                            row["sestiere_normalizado"] = sest
                        osm_ref = f"{els[0].get('type')}/{els[0].get('id')}"
                        prev = (row.get("notas") or "").strip()
                        note = f"Overpass name='{nom}' ({sest or 'centro'}) -> {osm_ref}"
                        row["notas"] = f"{note} | {prev}" if prev else note
                        new_hits.append(dict(row))

        if idx % 10 == 0 or idx == len(ambiguous_rows):
            print(f"   Procesadas {idx}/{len(ambiguous_rows)}...")

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    est_counts = Counter(r["estado_revision"] for r in rows)

    pts = []
    for r in rows:
        if str(r.get("lat") or "").strip() and str(r.get("lon") or "").strip():
            pts.append((int(r["numero"]), r["titulo_completo_h1"], float(r["lat"]), float(r["lon"]), r["estado_revision"]))

    close_pairs = []
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            d = haversine_m(pts[i][2], pts[i][3], pts[j][2], pts[j][3])
            if d < 20.0:
                close_pairs.append((pts[i][0], pts[i][1], pts[i][4], pts[j][0], pts[j][1], pts[j][4], round(d, 2)))

    print("\n=== RESUMEN BARRIDO OSM (94 FILAS) ===")
    print(f"Salida guardada en:        {OUT_CSV}")
    print(f"Conteo estado_revision:    {dict(est_counts)}")
    print(f"Nuevos candidatos OSM:     {len(new_hits)}")
    print(f"Pares distintos a < 20 m:  {len(close_pairs)}")
    for n1, t1, e1, n2, t2, e2, d in close_pairs:
        print(f"  - #{n1:02d} [{e1}] {t1} <-> #{n2:02d} [{e2}] {t2} : {d} m")

    print("\n=== TABLA NUEVOS CANDIDATOS OSM ===")
    for h in new_hits:
        print(
            f"- #{int(h['numero']):02d} | {h['titulo_completo_h1']} | "
            f"{h['estado_revision']} | ({h['lat']}, {h['lon']}) | {h['fuente_geo']} | {h['notas'].split('|')[0].strip()}"
        )


if __name__ == "__main__":
    main()
