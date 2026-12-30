#!/usr/bin/env python3
"""
Extrae huecos de servicios públicos en el Comune di Venezia desde Overpass API (OSM)
para las categorías vacías de servicios_venecia.json:
  - info_turistica
  - buzones
  - dae
  - wifi

Genera el borrador en C:\\MiaVenice\\scripts\\out\\servicios_osm_huecos.json
y, opcionalmente con --merge, fusiona de forma idempotente en
C:\\MiaVenice\\web\\data\\servicios_venecia.json sin alterar registros existentes.
"""

from __future__ import annotations

import argparse
import json
import math
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
OUT_DIR = SCRIPTS_DIR / "out"
DRAFT_PATH = OUT_DIR / "servicios_osm_huecos.json"
WIFI_QUARANTINE_PATH = OUT_DIR / "wifi_cuarentena_osm.json"
TARGET_JSON_PATH = SCRIPTS_DIR.parent / "web" / "data" / "servicios_venecia.json"

# Bounding box del Comune di Venezia: south, west, north, east
BBOX = (45.15, 12.15, 45.60, 12.60)
BBOX_STR = f"{BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]}"

OVERPASS_ENDPOINTS = [
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

USER_AGENT = "MiaVenice-ServiceGapExtractor/1.0 (+https://miavenice.local)"

OSM_DEDUP_METERS = 15.0
MERGE_DEDUP_METERS = 20.0
OVERPASS_HTTP_TIMEOUT = 75

CATEGORY_QUERIES: dict[str, str] = {
    "info_turistica": f"""
[out:json][timeout:60];
(
  nwr["tourism"="information"]["information"="office"]({BBOX_STR});
  nwr["tourism"="information"]["information"="infopoint"]({BBOX_STR});
);
out center tags;
""".strip(),
    "buzones": f"""
[out:json][timeout:60];
(
  nwr["amenity"="post_box"]({BBOX_STR});
);
out center tags;
""".strip(),
    "dae": f"""
[out:json][timeout:60];
(
  nwr["emergency"="defibrillator"]({BBOX_STR});
);
out center tags;
""".strip(),
    "wifi": f"""
[out:json][timeout:60];
(
  nw["wifi"="yes"]["access"!~"^(private|no|customers)$"]["wifi:access"!~"^(private|no|customers)$"]({BBOX_STR});
  nw["internet_access"="wlan"]["access"!~"^(private|no|customers)$"]["internet_access:access"!~"^(private|no|customers)$"]({BBOX_STR});
);
out center tags;
""".strip(),
}

DEFAULT_NAMES: dict[str, str] = {
    "info_turistica": "Oficina de información turística",
    "buzones": "Buzón de correos",
    "dae": "Desfibrilador (DAE)",
    "wifi": "Punto Wi-Fi público",
}

WIFI_EXCLUDE_KEYWORDS = (
    "hotel",
    "hote ",
    "hôtel",
    "hostel",
    "ostello",
    "backpackers",
    "residence",
    "residenza",
    "aparthotel",
    "apartement",
    "alloggi",
    "dimora",
    "b&b",
    "ristorante",
    "ristoteca",
    "osteria",
    "trattoria",
    "pizzeria",
    "pizza",
    "pasta",
    "spaghetteria",
    "vineria",
    "bar",
    "cafe",
    "caffè",
    "caffe",
    "cappuccino",
    "mcdonald",
    "rossopomodoro",
    "telecom italia",
    "camping",
    "campeggio",
    "agricampeggio",
    "camper",
    "villaggio",
    "palace",
    "marriott",
    "marriot",
    "hilton",
    "sheraton",
    "mercure",
    "nh ",
    "best western",
    "resort",
    "apartments",
    "garnì",
    "garni",
    "albergo",
    "locanda",
    "gelateria",
    "pasticceria",
    "bacaro",
    "bistro",
    "forno",
    "panificio",
    "cuisine",
)

WIFI_PUBLIC_KEYWORDS = (
    "biblioteca",
    "comune",
    "comunale",
    "civica",
    "municip",
    "punto wi-fi",
    "wifi",
    "wi-fi",
    "hotspot",
    "internavigare",
    "marciana",
    "museo",
    "scuola",
    "universit",
    "ospedale",
    "stazione",
    "aeroporto",
    "m9",
    "muvec",
    "fondazione",
    "ufficio postale",
    "guggenheim",
    "correr",
    "mocenigo",
)

INFO_EXCLUDE_KEYWORDS = (
    "regione campania",
    "regione lombardia",
    "regione lazio",
    "regione sicilia",
    "regione puglia",
    "regione toscana",
)


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def in_comune_bounds(lat: float, lon: float) -> bool:
    return BBOX[0] <= lat <= BBOX[2] and BBOX[1] <= lon <= BBOX[3]


def detect_zone(tags: dict[str, Any], lat: float, lon: float) -> str:
    loc_parts = [
        str(tags.get("addr:city") or ""),
        str(tags.get("addr:suburb") or ""),
        str(tags.get("addr:quarter") or ""),
        str(tags.get("addr:place") or ""),
        str(tags.get("addr:island") or ""),
    ]
    loc_text = " ".join(loc_parts).lower()

    if any(k in loc_text for k in ("mestre", "marghera", "chioggia", "favaro", "zelarino", "chirignago")):
        return "tierra_firme"
    if any(k in loc_text for k in ("san marco", "san polo", "santa croce", "dorsoduro", "cannaregio", "castello", "giudecca")):
        return "centro_historico"
    if 45.418 <= lat <= 45.450 and 12.300 <= lon <= 12.370:
        return "centro_historico"
    if "venezia-murano-burano" not in loc_text and any(
        k in loc_text for k in ("murano", "burano", "torcello", "lido", "pellestrina", "sant'erasmo", "mazzorbo")
    ):
        return "islas"
    if lon >= 12.300 and 45.20 <= lat <= 45.51:
        return "islas"
    return "tierra_firme"


def build_ssl_context(insecure: bool = False) -> ssl.SSLContext:
    if insecure:
        return ssl._create_unverified_context()
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def query_overpass(query: str, max_retries: int = 6, insecure: bool = False) -> list[dict[str, Any]]:
    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")
    ssl_context = build_ssl_context(insecure=insecure)
    last_err: Exception | None = None

    for attempt in range(max_retries):
        endpoint = OVERPASS_ENDPOINTS[attempt % len(OVERPASS_ENDPOINTS)]
        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=OVERPASS_HTTP_TIMEOUT, context=ssl_context) as resp:
                content_type = str(resp.headers.get("Content-Type") or "").lower()
                raw = resp.read().decode("utf-8", errors="replace")

            stripped = raw.strip()
            if not stripped:
                raise ValueError(f"El espejo devolvió respuesta vacía (Content-Type: {content_type or 'desconocido'}).")

            if ("html" in content_type or stripped.startswith("<")) and "json" not in content_type:
                preview = stripped[:140].replace("\n", " ")
                raise ValueError(
                    f"El espejo devolvió HTML/texto no JSON (Content-Type: {content_type or 'desconocido'}): {preview}"
                )

            try:
                data = json.loads(stripped)
            except json.JSONDecodeError as json_err:
                preview = stripped[:140].replace("\n", " ")
                raise ValueError(
                    f"El espejo devolvió contenido no parseable como JSON (Content-Type: {content_type or 'desconocido'}): {preview}"
                ) from json_err

            elements = data.get("elements")
            if isinstance(elements, list):
                return elements
            raise ValueError("Respuesta Overpass JSON válida pero sin lista 'elements'")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as err:
            last_err = err
            wait_s = min(30, 2 ** (attempt + 1))
            print(f"  [reintento {attempt + 1}/{max_retries}] Error en {endpoint}: {err}. Esperando {wait_s}s...")
            time.sleep(wait_s)

    raise RuntimeError(f"Overpass API falló tras {max_retries} intentos: {last_err}")


def extract_coords(el: dict[str, Any]) -> tuple[float, float] | None:
    if "lat" in el and "lon" in el:
        lat, lon = el["lat"], el["lon"]
    elif isinstance(el.get("center"), dict):
        lat, lon = el["center"].get("lat"), el["center"].get("lon")
    else:
        return None
    try:
        lat_f = round(float(lat), 6)
        lon_f = round(float(lon), 6)
    except (TypeError, ValueError):
        return None
    if not in_comune_bounds(lat_f, lon_f):
        return None
    return lat_f, lon_f


def is_public_wifi(tags: dict[str, Any]) -> bool:
    restricted_values = {"private", "customers", "no"}
    for key in ("access", "wifi:access", "internet_access:access"):
        val = str(tags.get(key) or "").strip().lower()
        if val in restricted_values:
            return False
    wifi_val = str(tags.get("wifi") or "").strip().lower()
    ia_val = str(tags.get("internet_access") or "").strip().lower()
    if wifi_val in restricted_values or ia_val in restricted_values:
        return False
    return wifi_val == "yes" or ia_val == "wlan"


def build_address(tags: dict[str, Any]) -> str | None:
    street = str(tags.get("addr:street") or tags.get("addr:place") or "").strip()
    housenumber = str(tags.get("addr:housenumber") or "").strip()
    city = str(tags.get("addr:city") or "").strip()

    parts: list[str] = []
    if street:
        parts.append(f"{street} {housenumber}".strip() if housenumber else street)
    elif housenumber:
        parts.append(housenumber)

    if city and city.lower() not in (street.lower()):
        parts.append(city)

    addr = ", ".join(p for p in parts if p)
    return addr if addr else None


def normalize_element(el: dict[str, Any], categoria: str) -> dict[str, Any] | None:
    tags = el.get("tags") or {}
    if not isinstance(tags, dict):
        return None

    if categoria == "wifi" and not is_public_wifi(tags):
        return None

    coords = extract_coords(el)
    if coords is None:
        return None
    lat, lon = coords

    osm_type = str(el.get("type") or "node")
    osm_id = el.get("id")
    if osm_id is None:
        return None

    raw_name = (
        str(tags.get("name:es") or "").strip()
        or str(tags.get("name:it") or "").strip()
        or str(tags.get("name") or "").strip()
        or str(tags.get("operator") or "").strip()
        or str(tags.get("brand") or "").strip()
    )
    audit_flags = ["osm_unverified"]

    if raw_name:
        nombre = raw_name
    else:
        nombre = DEFAULT_NAMES[categoria]
        audit_flags.append("generic_name")

    if categoria == "info_turistica":
        subtipo = str(tags.get("information") or "office").strip()
    elif categoria == "buzones":
        subtipo = str(tags.get("operator") or tags.get("brand") or "Buzón postal").strip()
    elif categoria == "dae":
        subtipo = str(tags.get("defibrillator:location") or tags.get("indoor") or "DAE").strip()
    else:
        subtipo = str(tags.get("internet_access:ssid") or "Wi-Fi público").strip()

    direccion = build_address(tags)
    if direccion is None:
        audit_flags.append("missing_address")

    raw_hours = str(tags.get("opening_hours") or "").strip()
    horario_nota = raw_hours if raw_hours else None

    zona = detect_zone(tags, lat, lon)

    return {
        "id": f"osm-{categoria}-{osm_type}-{osm_id}",
        "nombre": nombre,
        "categoria": categoria,
        "subtipo": subtipo,
        "zona": zona,
        "lat": lat,
        "lon": lon,
        "direccion": direccion,
        "horario_nota": horario_nota,
        "fuente": f"Overpass / OpenStreetMap {osm_type}/{osm_id}",
        "verified": False,
        "audit_flags": audit_flags,
    }


def richness_score(item: dict[str, Any]) -> tuple[int, int]:
    non_generic = 0 if "generic_name" in (item.get("audit_flags") or []) else 1
    fields = sum(1 for k in ("direccion", "horario_nota", "subtipo") if item.get(k))
    return (non_generic, fields)


def deduplicate_osm_candidates(records: list[dict[str, Any]], max_meters: float = OSM_DEDUP_METERS) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for rec in records:
        cat = rec["categoria"]
        lat, lon = rec["lat"], rec["lon"]
        matched_idx: int | None = None
        for i, prev in enumerate(kept):
            if prev["categoria"] != cat:
                continue
            if prev["id"] == rec["id"] or haversine_meters(lat, lon, prev["lat"], prev["lon"]) <= max_meters:
                matched_idx = i
                break
        if matched_idx is None:
            kept.append(rec)
        elif richness_score(rec) > richness_score(kept[matched_idx]):
            kept[matched_idx] = rec
    return kept


def print_summary(title: str, records: list[dict[str, Any]]) -> None:
    print(f"\n=== {title} (total: {len(records)}) ===")
    by_cat: dict[str, dict[str, int]] = {}
    for rec in records:
        cat = rec["categoria"]
        zona = rec["zona"]
        bucket = by_cat.setdefault(cat, {"centro_historico": 0, "islas": 0, "tierra_firme": 0, "total": 0})
        bucket[zona] = bucket.get(zona, 0) + 1
        bucket["total"] += 1

    for cat in ("info_turistica", "buzones", "dae", "wifi"):
        b = by_cat.get(cat, {"centro_historico": 0, "islas": 0, "tierra_firme": 0, "total": 0})
        print(
            f"  {cat:15s}: total={b['total']:3d} | "
            f"centro={b['centro_historico']:3d}, islas={b['islas']:3d}, tierra_firme={b['tierra_firme']:3d}"
        )


def save_partial_draft(by_category: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    combined: list[dict[str, Any]] = []
    for cat in CATEGORY_QUERIES:
        combined.extend(by_category.get(cat, []))
    DRAFT_PATH.write_text(json.dumps(combined, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return combined


def fetch_all_gaps(resume: bool = False, insecure: bool = False) -> list[dict[str, Any]]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    by_category: dict[str, list[dict[str, Any]]] = {}

    if resume:
        for cat in CATEGORY_QUERIES:
            cache_file = OUT_DIR / f"cache_{cat}.json"
            if cache_file.exists():
                by_category[cat] = json.loads(cache_file.read_text(encoding="utf-8"))

    cat_keys = list(CATEGORY_QUERIES.keys())
    for idx, cat in enumerate(cat_keys):
        cache_file = OUT_DIR / f"cache_{cat}.json"
        if resume and cat in by_category:
            print(f"Saltando '{cat}' (--resume): {len(by_category[cat])} registros cargados desde {cache_file.name}.")
            continue

        query = CATEGORY_QUERIES[cat]
        print(f"Consultando Overpass para '{cat}'...")
        elements = query_overpass(query, insecure=insecure)
        norm_cat: list[dict[str, Any]] = []
        for el in elements:
            rec = normalize_element(el, cat)
            if rec is not None:
                norm_cat.append(rec)
        dedup_cat = deduplicate_osm_candidates(norm_cat, OSM_DEDUP_METERS)
        print(f"  -> {len(elements)} elementos brutos, {len(norm_cat)} válidos, {len(dedup_cat)} tras deduplicar (<= {int(OSM_DEDUP_METERS)} m)")

        by_category[cat] = dedup_cat
        cache_file.write_text(json.dumps(dedup_cat, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        combined = save_partial_draft(by_category)
        print(f"  -> Progreso guardado ({len(combined)} registros acumulados en {DRAFT_PATH.name}).")

        if idx < len(cat_keys) - 1:
            time.sleep(1.5)

    return save_partial_draft(by_category)


def is_conservatively_public_wifi(rec: dict[str, Any]) -> bool:
    name_l = str(rec.get("nombre") or "").lower()
    raw_sub = str(rec.get("subtipo") or "")
    sub_l = "" if raw_sub == "Wi-Fi público" else raw_sub.lower()
    text = f"{name_l} {sub_l}".strip()
    if any(kw in text for kw in WIFI_EXCLUDE_KEYWORDS):
        return False
    return any(kw in text for kw in WIFI_PUBLIC_KEYWORDS)


def screen_candidates(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    wifi_quarantine: list[dict[str, Any]] = []
    info_excluded: list[dict[str, Any]] = []
    info_kept: list[dict[str, Any]] = []

    for rec in records:
        cat = rec.get("categoria")
        if cat == "wifi":
            if is_conservatively_public_wifi(rec):
                kept.append(rec)
            else:
                wifi_quarantine.append(rec)
        elif cat == "info_turistica":
            name_l = str(rec.get("nombre") or "").lower()
            if any(kw in name_l for kw in INFO_EXCLUDE_KEYWORDS):
                info_excluded.append(rec)
                continue
            # Evitar duplicados funcionales con el mismo nombre genérico a <= 60 m
            is_dup = any(
                str(prev.get("nombre") or "").strip().lower() == name_l.strip()
                and haversine_meters(rec["lat"], rec["lon"], prev["lat"], prev["lon"]) <= 60.0
                for prev in info_kept
            )
            if is_dup:
                info_excluded.append(rec)
                continue
            info_kept.append(rec)
            kept.append(rec)
        else:
            # dae y buzones se conservan intactos con verified=false y sus audit_flags
            kept.append(rec)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WIFI_QUARANTINE_PATH.write_text(
        json.dumps(wifi_quarantine, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"\nCriba conservadora: wifi conservados={sum(1 for r in kept if r['categoria'] == 'wifi')}, "
        f"wifi en cuarentena={len(wifi_quarantine)} ({WIFI_QUARANTINE_PATH.name}), "
        f"info_turistica excluidos={len(info_excluded)}."
    )
    return kept


def merge_into_servicios(candidates: list[dict[str, Any]], target_path: Path) -> None:
    if not target_path.exists():
        raise FileNotFoundError(f"No se encontró el archivo destino: {target_path}")

    existing: list[dict[str, Any]] = json.loads(target_path.read_text(encoding="utf-8"))
    before_by_cat: dict[str, int] = {}
    for r in existing:
        cat = str(r.get("categoria") or "")
        before_by_cat[cat] = before_by_cat.get(cat, 0) + 1
    existing_ids = {str(r.get("id")) for r in existing if r.get("id")}
    existing_by_cat: dict[str, list[tuple[float, float]]] = {}
    for r in existing:
        cat = str(r.get("categoria") or "")
        lat, lon = r.get("lat"), r.get("lon")
        if cat and isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            existing_by_cat.setdefault(cat, []).append((float(lat), float(lon)))

    added: list[dict[str, Any]] = []
    skipped_id = 0
    skipped_dist = 0

    for cand in candidates:
        if cand["id"] in existing_ids:
            skipped_id += 1
            continue
        cat_coords = existing_by_cat.get(cand["categoria"], [])
        if any(haversine_meters(cand["lat"], cand["lon"], elat, elon) <= MERGE_DEDUP_METERS for elat, elon in cat_coords):
            skipped_dist += 1
            continue
        added.append(cand)
        existing_ids.add(cand["id"])
        existing_by_cat.setdefault(cand["categoria"], []).append((cand["lat"], cand["lon"]))

    merged = existing + added
    target_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    after_by_cat: dict[str, int] = {}
    for r in merged:
        cat = str(r.get("categoria") or "")
        after_by_cat[cat] = after_by_cat.get(cat, 0) + 1

    print(f"\n=== Fusión en {target_path.name} ===")
    print(f"  Existentes conservados : {len(existing)}")
    print(f"  Nuevos añadidos        : {len(added)}")
    print(f"  Omitidos por ID        : {skipped_id}")
    print(f"  Omitidos por <= {int(MERGE_DEDUP_METERS)} m   : {skipped_dist}")
    print(f"  Total final            : {len(merged)}")
    print("\nConteo por categoría (antes -> después):")
    for cat in sorted(set(before_by_cat) | set(after_by_cat)):
        print(f"  {cat:20s}: {before_by_cat.get(cat, 0):3d} -> {after_by_cat.get(cat, 0):3d}")
    print_summary("Nuevos registros fusionados", added)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae huecos de servicios en Venecia desde Overpass API.")
    parser.add_argument(
        "--merge",
        action="store_true",
        help="Fusiona de forma idempotente los hallazgos en web/data/servicios_venecia.json (umbral <= 20 m).",
    )
    parser.add_argument(
        "--from-draft",
        action="store_true",
        help="Usa el borrador local scripts/out/servicios_osm_huecos.json sin volver a consultar Overpass.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reanuda la extracción saltando las categorías ya guardadas en scripts/out/cache_<categoria>.json.",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Desactiva la verificación SSL solo si el almacén de certificados en Windows bloquea los espejos de Overpass.",
    )
    args = parser.parse_args()

    if args.from_draft:
        if not DRAFT_PATH.exists():
            raise FileNotFoundError(f"No existe el borrador: {DRAFT_PATH}")
        candidates = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
        print(f"Cargado borrador local desde {DRAFT_PATH} ({len(candidates)} registros).")
    else:
        candidates = fetch_all_gaps(resume=args.resume, insecure=args.insecure)
        print(f"\nBorrador final guardado en: {DRAFT_PATH}")

    screened = screen_candidates(candidates)
    print_summary("Resumen tras criba conservadora", screened)

    if args.merge:
        merge_into_servicios(screened, TARGET_JSON_PATH)


if __name__ == "__main__":
    main()
