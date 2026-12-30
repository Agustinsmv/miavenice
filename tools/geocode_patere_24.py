#!/usr/bin/env python3
"""
Geolocalización asistida (Nominatim / OSM) de las 24 filas de
`C:\\MiaVenice\\Documentos\\patere_sin_coords.csv`, sin modificar
`public.lugares`, `public.canales` ni `C:\\MiaVenice\\web\\`.

Genera:
  - C:\\MiaVenice\\tools\\out\\patere_24_nominatim.json (auditoría)
  - C:\\MiaVenice\\tools\\out\\patere_24_nominatim.csv (auditoría)
  - C:\\MiaVenice\\Documentos\\patere_listo_supabase.csv (470 + recuperadas)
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

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
RAW_PATERE_CSV = DOCS_DIR / "patere.csv"
CLEAN_CSV = DOCS_DIR / "patere_limpio.csv"
NO_COORDS_CSV = DOCS_DIR / "patere_sin_coords.csv"
OUT_FINAL_CSV = DOCS_DIR / "patere_listo_supabase.csv"

OUT_DIR = Path(__file__).resolve().parent / "out"
AUDIT_JSON = OUT_DIR / "patere_24_nominatim.json"
AUDIT_CSV = OUT_DIR / "patere_24_nominatim.csv"

USER_AGENT = "MiaVenice-PatereGeocode/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
VIEWBOX = "12.29,45.46,12.37,45.41"  # west,north,east,south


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
                "addressdetails": "1",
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
        time.sleep(1.1)
        if isinstance(hits, list) and hits:
            top = hits[0]
            return {
                "query_used": q,
                "lat": round(float(top["lat"]), 7),
                "lon": round(float(top["lon"]), 7),
                "osm_type": top.get("osm_type"),
                "osm_id": top.get("osm_id"),
                "category": top.get("category"),
                "type": top.get("type"),
                "display_name": top.get("display_name"),
            }
    return None


def classify_group(row: dict[str, Any]) -> str:
    pvid = row.get("PVID", "")
    loc = (row.get("location_italian") or "").lower()
    street = (row.get("street") or "").lower()
    if pvid.startswith("CN5637"):
        return "ca_da_mosto"
    if pvid.startswith("CN5645"):
        return "ca_falier"
    if pvid.startswith("SP1426"):
        return "ca_dona"
    if pvid.startswith("SP1172"):
        return "ca_barzizza"
    if pvid.startswith("SP000_127"):
        return "campanile_san_aponal"
    if pvid == "SP000_351":
        return "campanile_frari"
    if pvid == "SM4267_289A":
        return "sm4267_campo_san_luca"
    if pvid == "SP1113_103B":
        return "sp1113_pasina"
    if "aponal" in street:
        return "campanile_san_aponal"
    if "frari" in street or "frari" in loc:
        return "campanile_frari"
    return "otro"


GROUP_QUERIES: dict[str, dict[str, Any]] = {
    "ca_da_mosto": {
        "label": "Ca' da Mosto",
        "queries": ["Ca' da Mosto, Venezia", "Palazzo Ca' da Mosto, Cannaregio, Venezia"],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
    "ca_falier": {
        "label": "Ca' Falier",
        "queries": ["Ca' Falier, Santi Apostoli, Venezia", "Palazzo Falier, Cannaregio, Venezia"],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
    "ca_dona": {
        "label": "Ca' Donà",
        "queries": ["Palazzo Donà, San Silvestro, San Polo, Venezia", "Ca' Donà, San Polo, Venezia"],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
    "ca_barzizza": {
        "label": "Ca' Barzizza",
        "queries": ["Palazzo Barzizza, San Polo, Venezia", "Ca' Barzizza, Venezia"],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
    "campanile_san_aponal": {
        "label": "Campanile di San Aponal",
        "queries": [
            "Campo Sant'Aponal, Venezia",
            "Chiesa di San Aponal, Venezia",
            "Campanile di Sant'Aponal, Venezia",
            "Chiesa di Sant'Aponal, San Polo, Venezia",
        ],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
    "campanile_frari": {
        "label": "Campanile dei Frari",
        "queries": ["Campanile dei Frari, Venezia", "Basilica di Santa Maria Gloriosa dei Frari, Venezia"],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
    "sm4267_campo_san_luca": {
        "label": "SM4267_289A (Campo S. Luca)",
        "queries": ["Campo San Luca, San Marco, Venezia"],
        "origin_if_found": "aproximada_campo",
        "approx": True,
    },
    "sp1113_pasina": {
        "label": "SP1113_103B (Pasina / Ca' Avogadro)",
        "queries": ["Ca' Avogadro, San Polo, Venezia", "Palazzo Avogadro, San Polo, Venezia"],
        "origin_if_found": "nominatim_edificio",
        "approx": True,
    },
}


def main() -> None:
    with NO_COORDS_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        no_coords_rows = list(csv.DictReader(fh))

    with RAW_PATERE_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        raw_by_ck = {r["ck_id"].strip(): r for r in csv.DictReader(fh)}

    with CLEAN_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        clean_reader = csv.DictReader(fh)
        base_fields = list(clean_reader.fieldnames or [])
        clean_rows = list(clean_reader)

    print(f"1. Consultando Nominatim para {len(GROUP_QUERIES)} grupos/puntos...")
    group_results: dict[str, dict[str, Any] | None] = {}
    for gkey, cfg in GROUP_QUERIES.items():
        hit = nominatim_search(cfg["queries"])
        group_results[gkey] = hit
        print(f"   - {cfg['label']}: {hit['lat'] if hit else None}, {hit['lon'] if hit else None} ({hit['query_used'] if hit else 'sin resultado'})")

    audit_rows: list[dict[str, Any]] = []
    recovered_for_final: list[dict[str, Any]] = []

    for row in no_coords_rows:
        gkey = classify_group(row)
        cfg = GROUP_QUERIES[gkey]
        hit = group_results.get(gkey)

        if hit:
            lat_num = hit["lat"]
            lng_num = hit["lon"]
            coord_origen = cfg["origin_if_found"]
            coord_aprox = "true" if cfg["approx"] else "false"
            coord_nota = f"Nominatim ({hit['query_used']}): {hit['display_name']}"
        else:
            lat_num = ""
            lng_num = ""
            coord_origen = "sin_resolver"
            coord_aprox = "false"
            coord_nota = "Sin match fiable de edificio en Nominatim"

        audit_rows.append(
            {
                "ck_id": row["ck_id"],
                "PVID": row["PVID"],
                "grupo": cfg["label"],
                "sestiere": row["sestiere"],
                "street": row["street"],
                "street_address": row["street_address"],
                "lat_num": lat_num,
                "lng_num": lng_num,
                "coord_origen": coord_origen,
                "coord_aproximada": coord_aprox,
                "coord_nota": coord_nota,
            }
        )

        if hit:
            raw_src = raw_by_ck.get(row["ck_id"], {})
            merged = {col: raw_src.get(col, row.get(col, "")) for col in base_fields}
            merged["lat_num"] = lat_num
            merged["lng_num"] = lng_num
            miss_2000 = str(merged.get("missing_in_2000") or "").strip().lower() in {"1", "true", "t", "yes"}
            merged["desaparecida_en_2000"] = "true" if miss_2000 else "false"
            merged["coord_origen"] = coord_origen
            merged["coord_aproximada"] = coord_aprox
            merged["coord_nota"] = coord_nota
            recovered_for_final.append(merged)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_JSON.write_text(json.dumps(audit_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with AUDIT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(audit_rows[0].keys()))
        w.writeheader()
        w.writerows(audit_rows)

    final_fields = base_fields + ["coord_origen", "coord_aproximada", "coord_nota"]
    final_rows: list[dict[str, Any]] = []
    for r in clean_rows:
        rec = dict(r)
        rec["coord_origen"] = "original"
        rec["coord_aproximada"] = "false"
        rec["coord_nota"] = ""
        final_rows.append(rec)
    final_rows.extend(recovered_for_final)

    with OUT_FINAL_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=final_fields)
        w.writeheader()
        w.writerows(final_rows)

    from collections import Counter

    origin_counts = Counter(r["coord_origen"] for r in final_rows)
    approx_counts = Counter(r["coord_aproximada"] for r in final_rows)

    print("\n=== RESUMEN GEOLOCALIZACION PATERE (24 FILAS) ===")
    print(f"Originales limpias:           {len(clean_rows)}")
    print(f"Recuperadas con Nominatim:    {len(recovered_for_final)}")
    print(f"Sin resolver (excluidas):     {len(no_coords_rows) - len(recovered_for_final)}")
    print(f"Total patere_listo_supabase:  {len(final_rows)} -> {OUT_FINAL_CSV}")
    print("Conteo final por coord_origen en patere_listo_supabase.csv:")
    for k, v in origin_counts.most_common():
        print(f"  - {k}: {v}")
    print(f"Conteo por coord_aproximada:  {dict(approx_counts)}")
    print(f"Auditoría JSON:               {AUDIT_JSON}")
    print(f"Auditoría CSV:                {AUDIT_CSV}")


if __name__ == "__main__":
    main()
