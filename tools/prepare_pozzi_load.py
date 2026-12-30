#!/usr/bin/env python3
"""
Prepara en modo DRY-RUN (SOLO LECTURA hacia Supabase, sin INSERT ni UPDATE)
el plan y el SQL de carga de la nueva capa `pozos` a partir de
`C:\\MiaVenice\\tools\\pozzi_clean_dryrun.json`.

Genera:
  - C:\\MiaVenice\\tools\\out\\pozzi_load_dryrun.json
  - C:\\MiaVenice\\tools\\out\\pozzi_load_dryrun.sql
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_dryrun as dry  # noqa: E402

INPUT_JSON_PATH = TOOLS_DIR / "pozzi_clean_dryrun.json"
OUT_DIR = TOOLS_DIR / "out"
OUT_JSON_PATH = OUT_DIR / "pozzi_load_dryrun.json"
OUT_SQL_PATH = OUT_DIR / "pozzi_load_dryrun.sql"
OUT_COMMONS_APPROVED_PATH = OUT_DIR / "pozzi_commons_approved.json"
ENV_PATH = TOOLS_DIR.parent / "scripts" / ".env"

EXCLUDE_COMMONS_REFS = {"node/5627052244"}
QUARANTINE_COMMONS_REFS = {"way/584982412", "node/5627052252"}
REVIEW_COMMONS_REFS = {"way/584776560"}

INVALID_SESTIERI = {
    "",
    "venezia-murano-burano",
    "venezia murano burano",
    "lido-pellestrina",
    "lido pellestrina",
    "centro storico",
    "venezia",
    "no disponible",
}

ISLAND_NAMES = {
    "murano",
    "burano",
    "torcello",
    "mazzorbo",
    "giudecca",
    "lido",
    "lido di venezia",
    "pellestrina",
    "san giorgio maggiore",
    "san lazzaro degli armeni",
    "sant'erasmo",
    "vignole",
    "chioggia",
    "sottomarina",
    "san servolo",
    "san clemente",
    "lazzaretto nuovo",
}


def fetch_existing_lugares_geo() -> list[dict[str, Any]]:
    """Lee puntos geolocalizados de public.lugares para resolver sestiere_oficial/isla."""
    cols = "id,sestiere_oficial,sestiere,isla,latitud,longitud"
    all_rows: list[dict[str, Any]] = []
    offset = 0
    limit = 1000
    while True:
        url = (
            f"{dry.SUPABASE_URL}/rest/v1/lugares"
            f"?latitud=not.is.null&longitud=not.is.null"
            f"&select={cols}&order=id.asc&limit={limit}&offset={offset}"
        )
        batch = dry.http_get_json(
            url,
            headers={
                "apikey": dry.SUPABASE_KEY,
                "Authorization": f"Bearer {dry.SUPABASE_KEY}",
            },
        )
        if not isinstance(batch, list) or not batch:
            break
        all_rows.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
    return all_rows


def normalize_sestiere_label(raw: Any) -> str | None:
    if not raw:
        return None
    val = str(raw).strip()
    if val.lower() in INVALID_SESTIERI:
        return None
    if val.lower() == "lido di venezia":
        return "Lido"
    return val


def fallback_geo_region(lat: float, lon: float) -> tuple[str, str]:
    """Reglas geométricas de respaldo en la laguna cuando no hay referencia cercana."""
    if lat <= 45.25:
        return "Chioggia", "Chioggia"
    if lat >= 45.475 and lon >= 12.39:
        if lon >= 12.416 and lat >= 45.492:
            return "Torcello", "Torcello"
        if lon <= 12.413 and lat >= 45.483:
            return "Mazzorbo", "Mazzorbo"
        return "Burano", "Burano"
    if 45.448 <= lat <= 45.468 and 12.342 <= lon <= 12.368:
        return "Murano", "Murano"
    if 45.450 <= lat <= 45.470 and 12.370 <= lon <= 12.425:
        return "Sant'Erasmo", "Sant'Erasmo"
    if lon >= 12.362 and 45.35 <= lat <= 45.445:
        return "Lido", "Lido"
    if lon >= 12.30 and 45.25 < lat < 45.35:
        return "Pellestrina", "Pellestrina"
    if 45.420 <= lat <= 45.4295 and 12.312 <= lon <= 12.343:
        return "Giudecca", "Giudecca"
    if lon < 12.29 and lat >= 45.45:
        return "Mestre / Tierra firme", "Tierra firme"

    # Aproximación por cuadrantes dentro de Venecia centro histórico
    if lat >= 45.4405 and lon <= 12.340:
        return "Cannaregio", "Venecia"
    if lon >= 12.344:
        return "Castello", "Venecia"
    if lat <= 45.4345 and lon <= 12.332:
        return "Dorsoduro", "Venecia"
    if 45.4345 < lat < 45.441 and lon <= 12.328:
        return "Santa Croce", "Venecia"
    if 45.4345 < lat < 45.441 and 12.328 < lon <= 12.335:
        return "San Polo", "Venecia"
    return "San Marco", "Venecia"


def resolve_sestiere_and_isla(
    lat: float,
    lon: float,
    existing_rows: list[dict[str, Any]],
) -> tuple[str, str]:
    best_sestiere = None
    best_isla = None
    best_dist = 450.0

    for row in existing_rows:
        rlat = float(row["latitud"])
        rlon = float(row["longitud"])
        if abs(rlat - lat) > 0.005 or abs(rlon - lon) > 0.006:
            continue
        dist = dry.haversine_meters(lat, lon, rlat, rlon)
        if dist >= best_dist:
            continue
        cand_sest = normalize_sestiere_label(
            row.get("sestiere_oficial") or row.get("sestiere")
        )
        cand_isla = str(row.get("isla") or "").strip() or None
        if cand_sest:
            best_dist = dist
            best_sestiere = cand_sest
            best_isla = cand_isla

    fb_sest, fb_isla = fallback_geo_region(lat, lon)
    # Si el punto está claramente en una isla menor/Murano/Burano/Lido según geometría y
    # la coincidencia más cercana vino de otro lado a >150m, priorizar geometría de isla.
    if fb_isla != "Venecia" and best_dist > 150.0:
        return fb_sest, fb_isla

    sestiere_final = best_sestiere or fb_sest
    if best_isla and best_isla.lower() not in INVALID_SESTIERI:
        isla_final = best_isla
    elif sestiere_final.lower() in ISLAND_NAMES:
        isla_final = sestiere_final
    else:
        isla_final = fb_isla
    return sestiere_final, isla_final


def classify_commons(item: dict[str, Any]) -> tuple[str | None, str]:
    osm_ref = str(item.get("osm_ref") or "")
    url = item.get("commons_url")
    if not url:
        return None, "sin_foto"
    if osm_ref in EXCLUDE_COMMONS_REFS:
        return None, "excluida_falso_positivo"
    if osm_ref in QUARANTINE_COMMONS_REFS:
        return url, "cuarentena"
    if osm_ref in REVIEW_COMMONS_REFS:
        return url, "pendiente_revision"
    return url, "aprobada"


def sql_literal(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, (int, float)):
        return str(val)
    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def deduplicate_san_polo_pair(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Deduplica el par a 0.14 m en Campo San Polo (node/4347719906 vs way/1434689573),
    conservando el de mayor número de tags o el node si son equivalentes.
    """
    pair_refs = {"node/4347719906", "way/1434689573"}
    pair_items = [it for it in items if it.get("osm_ref") in pair_refs]
    if len(pair_items) < 2:
        return items

    node_it = next((it for it in pair_items if it.get("osm_ref") == "node/4347719906"), None)
    way_it = next((it for it in pair_items if it.get("osm_ref") == "way/1434689573"), None)
    drop_ref = "way/1434689573"
    if node_it and way_it:
        n_tags = len(node_it.get("tags_osm") or {})
        w_tags = len(way_it.get("tags_osm") or {})
        if w_tags > n_tags:
            drop_ref = "node/4347719906"

    print(f"   Deduplicado par Campo San Polo (0.14 m): descartado {drop_ref}.")
    return [it for it in items if it.get("osm_ref") != drop_ref]


def main() -> None:
    import argparse
    import urllib.request

    parser = argparse.ArgumentParser(
        description="Prepara (dry-run) o ejecuta (--apply) la carga de capa='pozos' en public.lugares."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Inserta los registros en Supabase. Sin este flag corre en dry-run.",
    )
    args = parser.parse_args()

    if not INPUT_JSON_PATH.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_JSON_PATH}")

    pozzi_raw = json.loads(INPUT_JSON_PATH.read_text(encoding="utf-8"))
    print(f"1. Leídos {len(pozzi_raw)} pozos de {INPUT_JSON_PATH}...")
    pozzi = deduplicate_san_polo_pair(pozzi_raw)

    print("2. Leyendo referencias de public.lugares (solo lectura) para sestiere_oficial e isla...")
    existing_geo = fetch_existing_lugares_geo()
    print(f"   -> {len(existing_geo)} filas geolocalizadas de referencia obtenidas.")

    plan_records: list[dict[str, Any]] = []
    sestiere_counts: Counter[str] = Counter()
    isla_counts: Counter[str] = Counter()
    commons_counts: Counter[str] = Counter()

    for item in pozzi:
        lat = float(item["lat"])
        lon = float(item["lon"])
        sestiere_oficial, isla = resolve_sestiere_and_isla(lat, lon, existing_geo)
        commons_url, commons_status = classify_commons(item)

        sestiere_counts[sestiere_oficial] += 1
        isla_counts[isla] += 1
        commons_counts[commons_status] += 1

        plan_records.append(
            {
                "osm_ref": item.get("osm_ref"),
                "capa": "pozos",
                "subtipo": "vera da pozzo",
                "publico": "todos",
                "nombre": item.get("nombre"),
                "sestiere_oficial": sestiere_oficial,
                "isla": isla,
                "direccion": item.get("ubicacion_cercana"),
                "latitud": lat,
                "longitud": lon,
                "fuente": "OpenStreetMap (ODbL)",
                "wikipedia_it": None,
                "wikipedia_es": None,
                "wikipedia_en": None,
                "commons_url": commons_url,
                "commons_status": commons_status,
            }
        )

    # Detectar posibles duplicados muy cercanos (<= 10 m)
    near_dups: list[tuple[str, str, float, str, str]] = []
    for i in range(len(plan_records)):
        for j in range(i + 1, len(plan_records)):
            a, b = plan_records[i], plan_records[j]
            d = dry.haversine_meters(a["latitud"], a["longitud"], b["latitud"], b["longitud"])
            if d <= 10.0:
                near_dups.append(
                    (
                        str(a["osm_ref"]),
                        str(b["osm_ref"]),
                        round(d, 2),
                        str(a["nombre"]),
                        str(b["nombre"]),
                    )
                )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON_PATH.write_text(
        json.dumps(plan_records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    sql_lines = [
        "-- ============================================================================",
        "-- MiaVenice — Carga en seco (DRY-RUN) de la nueva capa `pozos` (262 filas)",
        "-- Fuente: OpenStreetMap (ODbL). Revisar antes de ejecutar en Supabase.",
        "-- ============================================================================",
        "",
        "INSERT INTO public.lugares (",
        "  capa, subtipo, publico, nombre, sestiere_oficial, isla, direccion,",
        "  latitud, longitud, geom, fuente",
        ") VALUES",
    ]
    value_rows = []
    for rec in plan_records:
        geom_expr = (
            f"ST_SetSRID(ST_MakePoint({rec['longitud']}, {rec['latitud']}), 4326)"
        )
        value_rows.append(
            "  ("
            + ", ".join(
                [
                    sql_literal(rec["capa"]),
                    sql_literal(rec["subtipo"]),
                    sql_literal(rec["publico"]),
                    sql_literal(rec["nombre"]),
                    sql_literal(rec["sestiere_oficial"]),
                    sql_literal(rec["isla"]),
                    sql_literal(rec["direccion"]),
                    str(rec["latitud"]),
                    str(rec["longitud"]),
                    geom_expr,
                    sql_literal(rec["fuente"]),
                ]
            )
            + ")"
        )
    sql_lines.append(",\n".join(value_rows) + ";")
    OUT_SQL_PATH.write_text("\n".join(sql_lines) + "\n", encoding="utf-8")

    commons_approved = [
        {
            "osm_ref": r["osm_ref"],
            "nombre": r["nombre"],
            "sestiere_oficial": r["sestiere_oficial"],
            "isla": r["isla"],
            "latitud": r["latitud"],
            "longitud": r["longitud"],
            "commons_url": r["commons_url"],
        }
        for r in plan_records
        if r["commons_status"] == "aprobada" and r["commons_url"]
    ]
    OUT_COMMONS_APPROVED_PATH.write_text(
        json.dumps(commons_approved, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n=== RESUMEN CARGA CAPA POZOS ===")
    print(f"Total pozos preparados: {len(plan_records)}")
    print("\nConteo por sestiere_oficial:")
    for k, v in sestiere_counts.most_common():
        print(f"  - {k}: {v}")

    print("\nConteo por isla:")
    for k, v in isla_counts.most_common():
        print(f"  - {k}: {v}")

    print("\nEstado de fotos Wikimedia Commons (separadas de Wikipedia):")
    for k, v in commons_counts.most_common():
        print(f"  - {k}: {v}")

    print(f"\nPosibles duplicados muy cercanos (<= 10 m): {len(near_dups)}")
    for ref_a, ref_b, d, na, nb in near_dups[:10]:
        print(f"  - {ref_a} ({na}) <-> {ref_b} ({nb}) : {d} m")

    print(f"\nJSON dry-run: {OUT_JSON_PATH}")
    print(f"SQL dry-run:  {OUT_SQL_PATH}")
    print(f"Commons aprobadas ({len(commons_approved)}): {OUT_COMMONS_APPROVED_PATH}")

    if not args.apply:
        print("\nModo dry-run activo: no se ha escrito nada en Supabase.")
        return

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    existing_pozos = dry.http_get_json(
        f"{supabase_url}/rest/v1/lugares?capa=eq.pozos&select=id&limit=5",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
        },
    )
    if existing_pozos:
        raise RuntimeError(
            f"Ya existen registros con capa='pozos' en public.lugares (ej. {existing_pozos[:3]}). Abortando para evitar duplicados."
        )

    insert_rows = [
        {
            "capa": rec["capa"],
            "subtipo": rec["subtipo"],
            "publico": rec["publico"],
            "nombre": rec["nombre"],
            "sestiere_oficial": rec["sestiere_oficial"],
            "isla": rec["isla"],
            "direccion": rec["direccion"],
            "latitud": rec["latitud"],
            "longitud": rec["longitud"],
            "geom": f"SRID=4326;POINT({rec['longitud']} {rec['latitud']})",
            "fuente": rec["fuente"],
        }
        for rec in plan_records
    ]

    inserted = 0
    batch_size = 100
    for i in range(0, len(insert_rows), batch_size):
        chunk = insert_rows[i : i + batch_size]
        req = urllib.request.Request(
            f"{supabase_url}/rest/v1/lugares",
            data=json.dumps(chunk).encode("utf-8"),
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, context=dry.get_ssl_context(), timeout=30):
            inserted += len(chunk)

    print(f"\nVolcado completado en Supabase: {inserted} pozos insertados en public.lugares.")


if __name__ == "__main__":
    main()
