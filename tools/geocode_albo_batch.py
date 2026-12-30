#!/usr/bin/env python3
"""
Geocodificador por lotes para las asociaciones del `Albo_Comunale_Local`
(`capa = 'asociaciones'`, `publico = 'venecianos'`, `latitud/longitud/geom NULL`)
usando Nominatim (OpenStreetMap) acotado al Comune di Venezia:
  - Paginación real en Supabase (`limit=1000&offset=...`)
  - Limpieza mejorada de direcciones (sin `c/o`, `piano`, `scala`, `interno`,
    paréntesis, sufijos administrativos ni números repetidos)
  - Caché persistente en disco (`tools/out/albo_geocode_cache.json`)
  - Límite estricto >= 1.1 s entre peticiones HTTP nuevas
  - Guardado incremental cada 25 filas en `tools/out/albo_geocoded_preview.json`
  - `--plan`: solo calcula pendientes y tiempo estimado sin llamar a Nominatim
  - `--dry-run` (por defecto) vs `--apply` (escribe coords en Supabase)
"""

from __future__ import annotations

import argparse
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
OUT_DIR = TOOLS_DIR / "out"
ENV_PATH = ROOT_DIR / "scripts" / ".env"
CACHE_PATH = OUT_DIR / "albo_geocode_cache.json"
PREVIEW_PATH = OUT_DIR / "albo_geocoded_preview.json"

EXCLUDED_ID = 9938
BATCH_SIZE = 25
PAGE_SIZE = 1000
MIN_DELAY_SEC = 1.1
USER_AGENT = "MiaVenice-AlboGeocoder/1.1 (https://miavenice.local; contact=admin@miavenice.local)"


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


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def request_json(
    url: str,
    headers: dict[str, str],
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = get_ssl_context()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else None
        raise


def clean_address_for_nominatim(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s:
        return ""
    # Quitar sufijos administrativos de circunscripción (" - SAN MARCO - CASTELLO...", " - SAN PIETRO IN VOLTA - PELLESTRINA")
    s = re.sub(
        r"\s*-\s*(?:SAN MARCO|SAN POLO|SANTA CROCE|DORSODURO|CANNAREGIO|CASTELLO|GIUDECCA|MESTRE|MARGHERA|LIDO|MURANO|CIPRESSINA|CARPENEDO|FAVARO|CHIRIGNAGO|PELLESTRINA|SAN PIETRO IN VOLTA|VENEZIA|VE)\b.*$",
        "",
        s,
        flags=re.IGNORECASE,
    )
    # Quitar prefijos c/o y presso
    s = re.sub(r"\b(?:c/o|presso)\s+[^,0-9]+", " ", s, flags=re.IGNORECASE)
    # Quitar referencias a piano, scala, interno, int., p., sc.
    s = re.sub(
        r",?\s*\b(?:piano|scala|interno|int\.?|p\.|sc\.)\s*:?\s*[a-z0-9/]+\s*,?",
        " ",
        s,
        flags=re.IGNORECASE,
    )
    # Quitar texto entre paréntesis como (SAN MARCO), (CASTELLO), (Carpenedo, Bissuola)
    s = re.sub(r"\([^)]*\)", " ", s)
    # Deduplicar números de puerta repetidos ("50, 50", "1776/B, 1776/B")
    s = re.sub(r"\b(\d+(?:/[a-zA-Z0-9]+)?)\s*,\s*\1\b", r"\1", s)
    s = re.sub(r",\s*,+", ",", s)
    s = re.sub(r"\s+", " ", s).strip(" ,-")
    if s and "venezia" not in s.lower():
        s = f"{s}, Venezia"
    return s


def fetch_pending_rows_paginated(supabase_url: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    all_rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        url = (
            f"{supabase_url}/rest/v1/lugares"
            f"?capa=eq.asociaciones&publico=eq.venecianos"
            f"&or=(latitud.is.null,longitud.is.null,geom.is.null)"
            f"&select=id,nombre,direccion,capa,publico&order=id.asc&limit={PAGE_SIZE}&offset={offset}"
        )
        batch = request_json(url, headers=headers, method="GET") or []
        all_rows.extend(r for r in batch if r["id"] != EXCLUDED_ID)
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return all_rows


def geocode_nominatim(query: str) -> dict[str, Any] | None:
    params = urllib.parse.urlencode(
        {
            "q": query,
            "format": "jsonv2",
            "limit": "1",
            "countrycodes": "it",
            "viewbox": "12.15,45.60,12.60,45.15",
            "bounded": "1",
        }
    )
    url = f"https://nominatim.openstreetmap.org/search?{params}"
    res = request_json(url, headers={"User-Agent": USER_AGENT}, method="GET")
    if isinstance(res, list) and res:
        hit = res[0]
        return {
            "lat": round(float(hit["lat"]), 6),
            "lon": round(float(hit["lon"]), 6),
            "display_name": hit.get("display_name"),
            "osm_type": hit.get("osm_type"),
            "osm_id": hit.get("osm_id"),
        }
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Geocodifica asociaciones Noialtri con paginación real y caché.")
    parser.add_argument("--plan", action="store_true", help="Solo muestra pendientes, caché y tiempo estimado sin llamar a Nominatim.")
    parser.add_argument("--apply", action="store_true", help="Aplica coordenadas en Supabase además de guardar el preview.")
    parser.add_argument("--limit", type=int, default=0, help="Máximo de filas a procesar en esta corrida (0 = todas).")
    args = parser.parse_args()

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache: dict[str, Any] = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    rows = fetch_pending_rows_paginated(supabase_url, headers)
    if args.limit > 0:
        rows = rows[: args.limit]

    queries_needed = {
        clean_address_for_nominatim(str(r.get("direccion") or ""))
        for r in rows
    }
    queries_needed.discard("")
    new_queries = {q for q in queries_needed if q not in cache}
    est_min = round((len(new_queries) * MIN_DELAY_SEC) / 60.0, 1)

    print(f"Filas pendientes (paginadas): {len(rows)}")
    print(f"Entradas en caché actual    : {len(cache)}")
    print(f"Consultas únicas totales    : {len(queries_needed)}")
    print(f"Consultas únicas NUEVAS     : {len(new_queries)} (~{est_min} min a {MIN_DELAY_SEC} s/req)")

    if args.plan:
        return

    results: list[dict[str, Any]] = []
    http_calls = 0
    hits = 0

    for idx, row in enumerate(rows, start=1):
        query = clean_address_for_nominatim(str(row.get("direccion") or ""))
        if not query:
            results.append({"id": row["id"], "query": None, "geo": None})
            continue

        if query in cache:
            geo = cache[query]
        else:
            time.sleep(MIN_DELAY_SEC)
            try:
                geo = geocode_nominatim(query)
            except Exception as err:
                print(f"  [ERROR Nominatim id={row['id']}] {err}")
                geo = None
            cache[query] = geo
            http_calls += 1

        if geo:
            hits += 1
            if args.apply:
                patch = {
                    "latitud": geo["lat"],
                    "longitud": geo["lon"],
                    "geom": f"SRID=4326;POINT({geo['lon']} {geo['lat']})",
                }
                request_json(
                    f"{supabase_url}/rest/v1/lugares?id=eq.{row['id']}",
                    headers=headers,
                    method="PATCH",
                    body=patch,
                )

        results.append({"id": row["id"], "nombre": row.get("nombre"), "query": query, "geo": geo})

        if idx % BATCH_SIZE == 0 or idx == len(rows):
            CACHE_PATH.write_text(json.dumps(cache, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            PREVIEW_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"  Lote guardado ({idx}/{len(rows)}) | Aciertos: {hits} | Peticiones HTTP nuevas: {http_calls}")


if __name__ == "__main__":
    main()
