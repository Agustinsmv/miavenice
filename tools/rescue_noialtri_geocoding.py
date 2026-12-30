#!/usr/bin/env python3
"""
Reintento controlado de geocodificación para Noialtri (`capa = 'asociaciones'`,
`publico = 'venecianos'`) a partir de `noialtri_rescate_dryrun.md`:
  - Solo filas dentro del Comune di Venezia con vía identificable (1.369).
  - Excluye filas fuera del Comune (66) y sin vía identificable (69).
  - Reutiliza `tools/out/albo_geocode_cache.json`.
  - Filtro anti-centroides: rechaza coordenadas de centroides genéricos de sestiere
    o vías largas compartidas por >= 4 direcciones distintas.
  - Marca aparte las filas con `c/o` o centro cívico (`es_co_o_centro_civico: true`)
    para revisión previa antes de escribirlas en Supabase.
  - `--dry-run` por defecto; `--apply` explícito para escribir en Supabase.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
OUT_DIR = TOOLS_DIR / "out"
ENV_PATH = ROOT_DIR / "scripts" / ".env"
CACHE_PATH = OUT_DIR / "albo_geocode_cache.json"
BACKUP_PATH = OUT_DIR / "centroides_limpiados_backup.json"
PREVIEW_PATH = OUT_DIR / "noialtri_rescate_preview.json"

EXCLUDED_ID = 9938
PAGE_SIZE = 1000
BATCH_SIZE = 25
MIN_DELAY_SEC = 1.1
USER_AGENT = "MiaVenice-NoialtriRescue/1.0 (https://miavenice.local; contact=admin@miavenice.local)"

OUTSIDE_KW = (
    "martellago", "spinea", "asolo", "mira", "mirano", "mogliano", "scorz", "noale",
    "dolo", "jesolo", "quarto d'altino", "marcon", "preganziol", "treviso", "padova",
    "vicenza", "verona", "salzano", "santa maria di sala", "pianiga", "fiesso", "stra",
    "vigonovo", "campagna lupia", "camponogara", "musile", "san donà", "san dona",
    "portogruaro", "caorle", "eraclea", "cavallino-treporti", "treporti", "maerne", "olmo",
    "robegano", "porto santa margherita",
)
OUTSIDE_CAP_RE = re.compile(r"\b300\d{2}\b|\b31\d{3}\b|\b35\d{3}\b")
STREET_RE = re.compile(
    r"\b(via|viale|corso|piazzale|piazza|largo|vicolo|calle|campo|campiello|fondamenta|riva|salizzada|sotoportego|ruga|lista|ramo|corte|rio terr[aà]|sestiere|cannaregio|castello|dorsoduro|san marco|san polo|santa croce|giudecca|lido|murano|burano|pellestrina|sant'erasmo)\b",
    re.IGNORECASE,
)
CIVIC_CENTER_RE = re.compile(
    r"\b(c/o|presso|centro civico|centro donna|patronato|parrocchia|ex scuola|scuola)\b",
    re.IGNORECASE,
)

# Centroides genéricos conocidos de sestieri / vías largas que deben rechazarse siempre
KNOWN_BAD_CENTROIDS = [
    (45.443826, 12.327037),  # Cannaregio
    (45.433132, 12.319034),  # Dorsoduro
    (45.434829, 12.334025),  # San Marco
    (45.434701, 12.350913),  # Castello
    (45.506018, 12.218723),  # Via Castellana
    (45.489451, 12.252287),  # Viale San Marco
    (45.483681, 12.242152),  # Via Torino
    (45.488546, 12.241348),  # Via Aleardo Aleardi
    (45.503518, 12.264632),  # Via San Donà
    (45.486995, 12.242522),  # Corso del Popolo
]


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
        with urllib.request.urlopen(req, context=ctx, timeout=25) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=25) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else None
        raise


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def is_near_known_centroid(lat: float, lon: float) -> bool:
    return any(haversine_m(lat, lon, clat, clon) <= 15.0 for clat, clon in KNOWN_BAD_CENTROIDS)


def clean_for_nominatim(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s:
        return ""
    s = re.sub(
        r"\s*-\s*(?:SAN MARCO|SAN POLO|SANTA CROCE|DORSODURO|CANNAREGIO|CASTELLO|GIUDECCA|MESTRE|MARGHERA|LIDO|MURANO|CIPRESSINA|CARPENEDO|FAVARO|CHIRIGNAGO|PELLESTRINA|SAN PIETRO IN VOLTA|VENEZIA|VE)\b.*$",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"\b(?:c/o|presso)\s+[^,0-9]+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r",?\s*\b(?:piano|scala|interno|int\.?|p\.|sc\.)\s*:?\s*[a-z0-9/]+\s*,?", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\b(\d+(?:/[a-zA-Z0-9]+)?)\s*,\s*\1\b", r"\1", s)
    s = re.sub(r",\s*,+", ",", s)
    s = re.sub(r"\s+", " ", s).strip(" ,-")
    if s and "venezia" not in s.lower():
        s = f"{s}, Venezia"
    return s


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
            "addresstype": hit.get("addresstype"),
        }
    return None


def fetch_pending_asociaciones(supabase_url: str, headers: dict[str, str], include_backup: bool) -> list[dict[str, Any]]:
    by_id: dict[int, dict[str, Any]] = {}
    offset = 0
    while True:
        url = (
            f"{supabase_url}/rest/v1/lugares"
            f"?capa=eq.asociaciones&publico=eq.venecianos"
            f"&or=(latitud.is.null,longitud.is.null,geom.is.null)"
            f"&select=id,nombre,direccion&order=id.asc&limit={PAGE_SIZE}&offset={offset}"
        )
        batch = request_json(url, headers=headers, method="GET") or []
        for r in batch:
            if r["id"] != EXCLUDED_ID:
                by_id[r["id"]] = r
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    if include_backup and BACKUP_PATH.exists():
        for b in json.loads(BACKUP_PATH.read_text(encoding="utf-8")):
            if b["id"] not in by_id and b["id"] != EXCLUDED_ID:
                by_id[b["id"]] = {"id": b["id"], "nombre": b.get("nombre"), "direccion": b.get("direccion")}

    return [by_id[k] for k in sorted(by_id)]


def main() -> None:
    parser = argparse.ArgumentParser(description="Reintento controlado de geocodificación Noialtri.")
    parser.add_argument("--apply", action="store_true", help="Escribe coordenadas válidas (no centroides ni c/o) en Supabase.")
    parser.add_argument("--include-co", action="store_true", help="Con --apply, incluye también las filas c/o o centro cívico.")
    args = parser.parse_args()
    dry_run = not args.apply

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache: dict[str, Any] = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}

    all_pending = fetch_pending_asociaciones(supabase_url, headers, include_backup=dry_run)

    eligible: list[dict[str, Any]] = []
    for r in all_pending:
        addr = str(r.get("direccion") or "").strip()
        low = addr.lower()
        if not addr:
            continue
        if any(k in low for k in OUTSIDE_KW) or (
            OUTSIDE_CAP_RE.search(low) and "venezia" not in low and "mestre" not in low and "marghera" not in low
        ):
            continue
        if not STREET_RE.search(low):
            continue
        eligible.append(r)

    print(f"Elegibles dentro del Comune con vía identificable: {len(eligible)} (caché={len(cache)})")

    results: list[dict[str, Any]] = []
    http_calls = 0

    for idx, row in enumerate(eligible, start=1):
        raw_addr = str(row.get("direccion") or "")
        query = clean_for_nominatim(raw_addr)
        is_co = bool(CIVIC_CENTER_RE.search(raw_addr))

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

        rejected_reason = None
        if geo:
            if is_near_known_centroid(geo["lat"], geo["lon"]):
                rejected_reason = "centroide_conocido"
            elif geo.get("addresstype") in {"suburb", "quarter", "city_district", "city"}:
                rejected_reason = f"addresstype_{geo.get('addresstype')}"

        results.append(
            {
                "id": row["id"],
                "nombre": row.get("nombre"),
                "direccion": raw_addr,
                "query": query,
                "es_co_o_centro_civico": is_co,
                "geo": geo,
                "rejected_reason": rejected_reason,
            }
        )

        if idx % BATCH_SIZE == 0 or idx == len(eligible):
            CACHE_PATH.write_text(json.dumps(cache, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            PREVIEW_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"  Lote ({idx}/{len(eligible)}) | Peticiones HTTP nuevas: {http_calls}")

    # Segunda barrera anti-centroides: detectar nuevos clusters >= 4 direcciones distintas en este preview
    coord_addrs: dict[tuple[float, float], set[str]] = defaultdict(set)
    for item in results:
        if item["geo"] and not item["rejected_reason"]:
            coord_addrs[(item["geo"]["lat"], item["geo"]["lon"])].add(item["query"])

    for item in results:
        if item["geo"] and not item["rejected_reason"]:
            c = (item["geo"]["lat"], item["geo"]["lon"])
            if len(coord_addrs[c]) >= 4:
                item["rejected_reason"] = f"cluster_nuevo_{len(coord_addrs[c])}_queries"

    PREVIEW_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    valid_direct = [r for r in results if r["geo"] and not r["rejected_reason"] and not r["es_co_o_centro_civico"]]
    valid_co = [r for r in results if r["geo"] and not r["rejected_reason"] and r["es_co_o_centro_civico"]]
    rejected = [r for r in results if r["rejected_reason"]]
    no_hit = [r for r in results if not r["geo"]]

    if not dry_run:
        to_write = valid_direct + (valid_co if args.include_co else [])
        for item in to_write:
            patch = {
                "latitud": item["geo"]["lat"],
                "longitud": item["geo"]["lon"],
                "geom": f"SRID=4326;POINT({item['geo']['lon']} {item['geo']['lat']})",
            }
            request_json(
                f"{supabase_url}/rest/v1/lugares?id=eq.{item['id']}",
                headers=headers,
                method="PATCH",
                body=patch,
            )
        print(f"\n[APPLY] Escritas {len(to_write)} filas en Supabase.")

    print(f"\n=== RESUMEN {'DRY-RUN' if dry_run else 'APPLY'} rescue_noialtri_geocoding ===")
    print(f"  Elegibles procesadas            : {len(results)}")
    print(f"  Válidas directas (no c/o)       : {len(valid_direct)}")
    print(f"  Válidas c/o o centro cívico     : {len(valid_co)}")
    print(f"  Rechazadas por anti-centroides  : {len(rejected)}")
    print(f"  Sin resultado en Nominatim      : {len(no_hit)}")
    print(f"  Peticiones HTTP nuevas          : {http_calls}")
    print(f"  Preview guardado en             : {PREVIEW_PATH}")


if __name__ == "__main__":
    main()
