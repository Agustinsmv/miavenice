#!/usr/bin/env python3
"""
Limpieza y enriquecimiento en seco (SOLO LECTURA, sin escribir en Supabase) de
`C:\\MiaVenice\\tools\\pozzi_dryrun.json`:

1. Filtra estrictamente pozos reales (man_made="water_well", historic="well" o
   historic="water_well"), descartando falsos positivos como hoteles o paneles.
2. Para pozos sin nombre propio, consulta Nominatim reverse geocoding (con
   pausa respetuosa de 1.05 s y caché local) para proponer un nombre descriptivo
   ("Vera da pozzo · <campo/calle>") y su sestiere/isla.
3. Comprueba `wikimedia_commons` en OSM y, si falta, consulta Wikimedia Commons
   API (`list=geosearch`, `gsradius=25`, `gsnamespace=6`) buscando fotos
   cercanas cuyo título contenga "pozzo", "well" o "vera".
4. Guarda `C:\\MiaVenice\\tools\\pozzi_clean_dryrun.json` y `.csv`.
"""

from __future__ import annotations

import csv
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
INPUT_JSON_PATH = TOOLS_DIR / "pozzi_dryrun.json"
OUT_JSON_PATH = TOOLS_DIR / "pozzi_clean_dryrun.json"
OUT_CSV_PATH = TOOLS_DIR / "pozzi_clean_dryrun.csv"

CACHE_DIR = TOOLS_DIR / "out"
NOMINATIM_CACHE_PATH = CACHE_DIR / "pozzi_nominatim_cache.json"
COMMONS_CACHE_PATH = CACHE_DIR / "pozzi_commons_cache.json"

USER_AGENT = "MiaVenice-PozziCleanDryRun/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
NOMINATIM_DELAY_SEC = 1.05
COMMONS_DELAY_SEC = 0.08
COMMONS_KEYWORDS = ("pozzo", "well", "vera")


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def http_get_json(url: str, timeout: int = 25) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = get_ssl_context()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        raise


def load_cache(path: Path) -> dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_cache(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_real_well(item: dict[str, Any]) -> bool:
    tags = item.get("tags_osm") or {}
    return (
        tags.get("man_made") == "water_well"
        or tags.get("historic") in {"well", "water_well"}
    )


def reverse_geocode_nominatim(
    lat: float,
    lon: float,
    cache: dict[str, Any],
) -> tuple[dict[str, Any] | None, bool]:
    key = f"{lat:.6f},{lon:.6f}"
    if key in cache:
        return cache[key], False

    params = urllib.parse.urlencode(
        {
            "format": "jsonv2",
            "lat": f"{lat:.6f}",
            "lon": f"{lon:.6f}",
            "zoom": "18",
            "addressdetails": "1",
            "accept-language": "it",
        }
    )
    url = f"https://nominatim.openstreetmap.org/reverse?{params}"
    try:
        data = http_get_json(url, timeout=25)
        addr = data.get("address") or {}
        info = {
            "place": (
                addr.get("pedestrian")
                or addr.get("square")
                or addr.get("road")
                or addr.get("footway")
                or addr.get("quarter")
                or addr.get("neighbourhood")
                or None
            ),
            "sestiere_isla": (
                addr.get("island")
                or addr.get("suburb")
                or addr.get("quarter")
                or addr.get("city_district")
                or addr.get("town")
                or addr.get("village")
                or addr.get("city")
                or None
            ),
            "display_name": data.get("display_name"),
        }
        cache[key] = info
        time.sleep(NOMINATIM_DELAY_SEC)
        return info, True
    except Exception:
        cache[key] = None
        time.sleep(NOMINATIM_DELAY_SEC)
        return None, True


def search_commons_geosearch(
    lat: float,
    lon: float,
    cache: dict[str, Any],
) -> tuple[str | None, bool]:
    key = f"{lat:.6f},{lon:.6f}"
    if key in cache:
        return cache[key], False

    params = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "geosearch",
            "gscoord": f"{lat:.6f}|{lon:.6f}",
            "gsradius": "25",
            "gsnamespace": "6",
            "gslimit": "10",
            "format": "json",
        }
    )
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    try:
        data = http_get_json(url, timeout=20)
        hits = data.get("query", {}).get("geosearch", [])
        chosen: str | None = None
        for h in hits:
            title = str(h.get("title") or "").strip()
            low = title.lower()
            if any(kw in low for kw in COMMONS_KEYWORDS):
                chosen = title
                break
        cache[key] = chosen
        time.sleep(COMMONS_DELAY_SEC)
        return chosen, True
    except Exception:
        cache[key] = None
        time.sleep(COMMONS_DELAY_SEC)
        return None, True


def build_commons_url(file_title: str | None) -> str | None:
    if not file_title:
        return None
    title = file_title.strip()
    if title.startswith(("http://", "https://")):
        return title
    if not title.lower().startswith("file:") and not title.lower().startswith("category:"):
        title = f"File:{title}"
    slug = urllib.parse.quote(title.replace(" ", "_"), safe=":_()'-.,")
    return f"https://commons.wikimedia.org/wiki/{slug}"


def main() -> None:
    if not INPUT_JSON_PATH.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_JSON_PATH}")

    raw_items = json.loads(INPUT_JSON_PATH.read_text(encoding="utf-8"))
    real_wells = [item for item in raw_items if is_real_well(item)]
    print(f"1. Filtrado estricto: {len(raw_items)} -> {len(real_wells)} pozos reales.")

    nom_cache = load_cache(NOMINATIM_CACHE_PATH)
    com_cache = load_cache(COMMONS_CACHE_PATH)

    cleaned: list[dict[str, Any]] = []
    nom_new_calls = 0
    com_new_calls = 0
    named_original = 0
    named_by_proximity = 0
    commons_from_osm = 0
    commons_from_geosearch = 0

    print("2. Enriqueciendo nombres (Nominatim) y fotos (Wikimedia Commons geosearch)...")
    for idx, item in enumerate(real_wells, start=1):
        lat = float(item["lat"])
        lon = float(item["lon"])
        tags = item.get("tags_osm") or {}

        orig_name = (
            tags.get("name")
            or tags.get("name:it")
            or item.get("nombre")
        )
        orig_name = str(orig_name).strip() if orig_name else None

        geo_info, nom_called = reverse_geocode_nominatim(lat, lon, nom_cache)
        if nom_called:
            nom_new_calls += 1
            if nom_new_calls % 25 == 0:
                save_cache(NOMINATIM_CACHE_PATH, nom_cache)

        sestiere_isla = geo_info.get("sestiere_isla") if geo_info else None
        near_place = geo_info.get("place") if geo_info else None

        if orig_name:
            nombre_final = orig_name
            nombre_origen = "osm"
            named_original += 1
        elif near_place:
            nombre_final = f"Vera da pozzo · {near_place}"
            nombre_origen = "nominatim_cercania"
            named_by_proximity += 1
        elif sestiere_isla:
            nombre_final = f"Vera da pozzo · {sestiere_isla}"
            nombre_origen = "nominatim_sestiere"
            named_by_proximity += 1
        else:
            nombre_final = "Vera da pozzo"
            nombre_origen = "generico"

        osm_commons = tags.get("wikimedia_commons") or item.get("commons")
        osm_image = tags.get("image") or item.get("imagen")
        commons_source = None
        commons_file = None

        if osm_commons:
            commons_file = str(osm_commons).strip()
            commons_source = "osm_tag"
            commons_from_osm += 1
        else:
            geo_file, com_called = search_commons_geosearch(lat, lon, com_cache)
            if com_called:
                com_new_calls += 1
                if com_new_calls % 25 == 0:
                    save_cache(COMMONS_CACHE_PATH, com_cache)
            if geo_file:
                commons_file = geo_file
                commons_source = "commons_geosearch"
                commons_from_geosearch += 1

        commons_url = build_commons_url(commons_file)

        cleaned.append(
            {
                "osm_ref": item.get("osm_ref"),
                "nombre": nombre_final,
                "nombre_origen": nombre_origen,
                "sestiere_isla": sestiere_isla,
                "ubicacion_cercana": near_place,
                "lat": lat,
                "lon": lon,
                "commons_file": commons_file,
                "commons_url": commons_url,
                "commons_source": commons_source,
                "imagen_osm": osm_image,
                "tags_osm": tags,
            }
        )

        if idx % 50 == 0 or idx == len(real_wells):
            print(f"   Procesados {idx}/{len(real_wells)}...")

    save_cache(NOMINATIM_CACHE_PATH, nom_cache)
    save_cache(COMMONS_CACHE_PATH, com_cache)

    OUT_JSON_PATH.write_text(
        json.dumps(cleaned, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_cols = [
        "osm_ref",
        "nombre",
        "nombre_origen",
        "sestiere_isla",
        "ubicacion_cercana",
        "lat",
        "lon",
        "commons_file",
        "commons_url",
        "commons_source",
        "imagen_osm",
    ]
    with OUT_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_cols)
        writer.writeheader()
        for row in cleaned:
            writer.writerow({k: row.get(k) for k in csv_cols})

    total_commons = commons_from_osm + commons_from_geosearch
    print("\n=== RESUMEN POZOS LIMPIOS (SOLO LECTURA) ===")
    print(f"Pozos reales tras filtrado:       {len(cleaned)}")
    print(f"  - Con nombre propio original:   {named_original}")
    print(f"  - Con nombre por cercanía:      {named_by_proximity}")
    print(
        f"Con foto en Wikimedia Commons:    {total_commons} "
        f"(OSM: {commons_from_osm}, geosearch: {commons_from_geosearch})"
    )
    print(f"JSON: {OUT_JSON_PATH}")
    print(f"CSV:  {OUT_CSV_PATH}")

    with_photo = [r for r in cleaned if r.get("commons_url")][:3]
    without_photo = [r for r in cleaned if r not in with_photo and r.get("ubicacion_cercana")][:2]
    print("\n=== 5 EJEMPLOS REALES RESULTANTES ===")
    for ex in with_photo + without_photo:
        print(
            f"- {ex['osm_ref']} | {ex['nombre']} | sestiere/isla={ex['sestiere_isla']} | "
            f"coords=({ex['lat']}, {ex['lon']}) | commons={ex['commons_url']} ({ex['commons_source']})"
        )


if __name__ == "__main__":
    main()
