#!/usr/bin/env python3
"""
Exploración en seco (SOLO LECTURA) de pozos / vere da pozzo en Venecia y laguna
(centro histórico, Murano, Burano, Giudecca, Lido, Chioggia).

Consulta:
1. OpenStreetMap Overpass API:
   - man_made=water_well
   - historic=well
   - name / description con "pozzo" o "vera da pozzo"
2. Wikidata SPARQL:
   - Entidades con coordenadas en el bbox de la laguna que sean instancia/subclase
     de pozo (Q43483 water well) o cuya etiqueta/descripción mencione "vera da pozzo" / "pozzo".
   - Extrae wikidata_qid, wikipedia it/es/en, imagen P18 y categoría Commons P373.

Deduplica por cercanía (<= 25 m) entre OSM y Wikidata, y guarda:
  - C:\\MiaVenice\\tools\\pozzi_dryrun.json
  - C:\\MiaVenice\\tools\\pozzi_dryrun.csv
"""

from __future__ import annotations

import csv
import json
import math
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
OUT_JSON_PATH = TOOLS_DIR / "pozzi_dryrun.json"
OUT_CSV_PATH = TOOLS_DIR / "pozzi_dryrun.csv"

# Bounding box: Chioggia (sur ~45.18) hasta Torcello/Burano/Mestre sur (~45.52), 12.22..12.46
BBOX_SOUTH = 45.18
BBOX_WEST = 12.22
BBOX_NORTH = 45.52
BBOX_EAST = 12.46

DEDUP_RADIUS_METERS = 25.0
USER_AGENT = "MiaVenice-PozziDiscovery/1.0 (https://miavenice.local; contact=admin@miavenice.local)"

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def http_request_json(
    url: str,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 65,
) -> Any:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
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


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def fetch_osm_pozzi() -> list[dict[str, Any]]:
    bbox = f"{BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST}"
    query = f"""
[out:json][timeout:60];
(
  node["man_made"="water_well"]({bbox});
  way["man_made"="water_well"]({bbox});
  node["historic"="well"]({bbox});
  way["historic"="well"]({bbox});
  node["name"~"pozzo|vera da pozzo",i]({bbox});
  way["name"~"pozzo|vera da pozzo",i]({bbox});
  node["description"~"pozzo|vera da pozzo",i]({bbox});
  way["description"~"pozzo|vera da pozzo",i]({bbox});
);
out center tags;
""".strip()

    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_err: Exception | None = None
    data = None
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            print(f"   Consultando Overpass ({endpoint})...")
            data = http_request_json(endpoint, data=payload, timeout=70)
            if isinstance(data, dict) and "elements" in data:
                break
        except Exception as err:
            last_err = err
            print(f"   [aviso] Falló {endpoint}: {err}")

    if not isinstance(data, dict) or "elements" not in data:
        raise RuntimeError(f"No se pudo consultar Overpass: {last_err}")

    out: list[dict[str, Any]] = []
    seen_osm: set[str] = set()
    for el in data.get("elements", []):
        osm_type = el.get("type")
        osm_id = el.get("id")
        key = f"{osm_type}/{osm_id}"
        if key in seen_osm:
            continue
        seen_osm.add(key)

        lat = el.get("lat")
        lon = el.get("lon")
        if (lat is None or lon is None) and isinstance(el.get("center"), dict):
            lat = el["center"].get("lat")
            lon = el["center"].get("lon")
        if lat is None or lon is None:
            continue

        tags = el.get("tags") or {}
        # Descartar claramente vías/calles o paradas que contengan "pozzo" en el nombre sin ser un pozo
        if tags.get("highway") or tags.get("public_transport") or tags.get("railway") or tags.get("shop") or tags.get("amenity") in {"restaurant", "cafe", "bar", "hotel"}:
            if tags.get("man_made") != "water_well" and tags.get("historic") != "well":
                continue

        out.append(
            {
                "osm_ref": key,
                "lat": float(lat),
                "lon": float(lon),
                "tags": tags,
            }
        )
    return out


def parse_wkt_point(wkt: str) -> tuple[float, float] | None:
    m = re.search(r"Point\(\s*([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s*\)", wkt or "")
    if not m:
        return None
    return float(m.group(2)), float(m.group(1))


def extract_wiki_url(sitelink_url: str, lang: str) -> str | None:
    if not sitelink_url:
        return None
    m = re.search(r"/wiki/(.+)$", sitelink_url)
    if not m:
        return None
    title = urllib.parse.unquote(m.group(1))
    slug = urllib.parse.quote(title.replace(" ", "_"), safe="()_'-.,:")
    return f"https://{lang}.wikipedia.org/wiki/{slug}"


def fetch_wikidata_pozzi() -> list[dict[str, Any]]:
    sparql = f"""
SELECT DISTINCT ?item ?itemLabel ?coord ?p18 ?commonsCat ?articleIt ?articleEs ?articleEn
WHERE {{
  SERVICE wikibase:box {{
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point({BBOX_WEST} {BBOX_SOUTH})"^^geo:wktLiteral .
    bd:serviceParam wikibase:cornerNorthEast "Point({BBOX_EAST} {BBOX_NORTH})"^^geo:wktLiteral .
  }}
  {{
    ?item wdt:P31/wdt:P279* wd:Q43483 .
  }} UNION {{
    ?item rdfs:label ?lbl .
    FILTER(LANG(?lbl) IN ("it", "es", "en"))
    FILTER(REGEX(LCASE(STR(?lbl)), "vera da pozzo|^pozzo"))
  }}
  OPTIONAL {{ ?item wdt:P18 ?p18 . }}
  OPTIONAL {{ ?item wdt:P373 ?commonsCat . }}
  OPTIONAL {{ ?articleIt schema:about ?item ; schema:isPartOf <https://it.wikipedia.org/> . }}
  OPTIONAL {{ ?articleEs schema:about ?item ; schema:isPartOf <https://es.wikipedia.org/> . }}
  OPTIONAL {{ ?articleEn schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "it,es,en". }}
}}
""".strip()

    url = f"{SPARQL_ENDPOINT}?{urllib.parse.urlencode({'query': sparql, 'format': 'json'})}"
    data = http_request_json(
        url,
        headers={"Accept": "application/sparql-results+json"},
        timeout=65,
    )
    bindings = data.get("results", {}).get("bindings", [])

    by_qid: dict[str, dict[str, Any]] = {}
    for b in bindings:
        uri = b.get("item", {}).get("value", "")
        qid = uri.rsplit("/", 1)[-1]
        if not qid.startswith("Q"):
            continue
        coords = parse_wkt_point(b.get("coord", {}).get("value", ""))
        if not coords:
            continue
        lat, lon = coords
        label = b.get("itemLabel", {}).get("value", "").strip()
        if label.startswith("Q") and label[1:].isdigit():
            label = ""

        p18 = b.get("p18", {}).get("value", "").strip() or None
        commons_cat = b.get("commonsCat", {}).get("value", "").strip() or None

        ent = by_qid.get(qid)
        if ent is None:
            by_qid[qid] = {
                "wikidata_qid": qid,
                "label": label or None,
                "lat": lat,
                "lon": lon,
                "p18_image": p18,
                "commons_category": commons_cat,
                "wikipedia_it": extract_wiki_url(b.get("articleIt", {}).get("value", ""), "it"),
                "wikipedia_es": extract_wiki_url(b.get("articleEs", {}).get("value", ""), "es"),
                "wikipedia_en": extract_wiki_url(b.get("articleEn", {}).get("value", ""), "en"),
            }
        else:
            if not ent["p18_image"] and p18:
                ent["p18_image"] = p18
            if not ent["commons_category"] and commons_cat:
                ent["commons_category"] = commons_cat

    return list(by_qid.values())


def merge_osm_and_wikidata(
    osm_items: list[dict[str, Any]],
    wd_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    used_wd: set[str] = set()

    for osm in osm_items:
        tags = osm["tags"]
        osm_qid = tags.get("wikidata")
        best_wd = None
        best_dist = DEDUP_RADIUS_METERS + 1.0

        # 1. Emparejar por wikidata tag si coincide, si no por cercanía <= 25m
        for wd in wd_items:
            if osm_qid and wd["wikidata_qid"] == osm_qid:
                best_wd = wd
                best_dist = haversine_meters(osm["lat"], osm["lon"], wd["lat"], wd["lon"])
                break
            dist = haversine_meters(osm["lat"], osm["lon"], wd["lat"], wd["lon"])
            if dist <= DEDUP_RADIUS_METERS and dist < best_dist:
                best_wd = wd
                best_dist = dist

        if best_wd:
            used_wd.add(best_wd["wikidata_qid"])

        nombre = (
            tags.get("name")
            or tags.get("name:it")
            or (best_wd["label"] if best_wd else None)
            or None
        )
        wikidata_qid = osm_qid or (best_wd["wikidata_qid"] if best_wd else None)
        commons = tags.get("wikimedia_commons") or (best_wd["commons_category"] if best_wd else None)
        image_url = tags.get("image") or (best_wd["p18_image"] if best_wd else None)

        merged.append(
            {
                "fuente": "osm+wikidata" if best_wd else "osm",
                "osm_ref": osm["osm_ref"],
                "wikidata_qid": wikidata_qid,
                "nombre": nombre,
                "lat": round(osm["lat"], 6),
                "lon": round(osm["lon"], 6),
                "wikipedia_it": best_wd["wikipedia_it"] if best_wd else None,
                "wikipedia_es": best_wd["wikipedia_es"] if best_wd else None,
                "wikipedia_en": best_wd["wikipedia_en"] if best_wd else None,
                "imagen": image_url,
                "commons": commons,
                "tags_osm": tags,
            }
        )

    for wd in wd_items:
        if wd["wikidata_qid"] in used_wd:
            continue
        merged.append(
            {
                "fuente": "wikidata",
                "osm_ref": None,
                "wikidata_qid": wd["wikidata_qid"],
                "nombre": wd["label"],
                "lat": round(wd["lat"], 6),
                "lon": round(wd["lon"], 6),
                "wikipedia_it": wd["wikipedia_it"],
                "wikipedia_es": wd["wikipedia_es"],
                "wikipedia_en": wd["wikipedia_en"],
                "imagen": wd["p18_image"],
                "commons": wd["commons_category"],
                "tags_osm": {},
            }
        )

    return merged


def main() -> None:
    print("1. Consultando OpenStreetMap Overpass API...")
    osm_items = fetch_osm_pozzi()
    print(f"   -> {len(osm_items)} elementos en OSM.")

    print("2. Consultando Wikidata SPARQL...")
    wd_items = fetch_wikidata_pozzi()
    print(f"   -> {len(wd_items)} elementos en Wikidata.")

    print("3. Deduplicando por cercanía (<= 25 m) y QID...")
    merged = merge_osm_and_wikidata(osm_items, wd_items)

    OUT_JSON_PATH.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_cols = [
        "fuente",
        "osm_ref",
        "wikidata_qid",
        "nombre",
        "lat",
        "lon",
        "wikipedia_it",
        "wikipedia_es",
        "wikipedia_en",
        "imagen",
        "commons",
    ]
    with OUT_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_cols)
        writer.writeheader()
        for row in merged:
            writer.writerow({k: row.get(k) for k in csv_cols})

    con_nombre = sum(1 for r in merged if r.get("nombre"))
    con_qid = sum(1 for r in merged if r.get("wikidata_qid"))
    con_wiki_it = sum(1 for r in merged if r.get("wikipedia_it"))
    con_wiki_es = sum(1 for r in merged if r.get("wikipedia_es"))
    con_wiki_en = sum(1 for r in merged if r.get("wikipedia_en"))
    con_wiki_any = sum(
        1 for r in merged if r.get("wikipedia_it") or r.get("wikipedia_es") or r.get("wikipedia_en")
    )
    con_img = sum(1 for r in merged if r.get("imagen") or r.get("commons"))

    print("\n=== RESUMEN EXPLORACIÓN POZOS (VERE DA POZZO) ===")
    print(f"OSM encontrados:            {len(osm_items)}")
    print(f"Wikidata encontrados:       {len(wd_items)}")
    print(f"Total único deduplicado:    {len(merged)}")
    print(f"Con nombre propio:          {con_nombre}")
    print(f"Con wikidata_qid:           {con_qid}")
    print(f"Con Wikipedia (>=1 idioma): {con_wiki_any} (it: {con_wiki_it}, es: {con_wiki_es}, en: {con_wiki_en})")
    print(f"Con imagen o Commons:       {con_img}")
    print(f"JSON: {OUT_JSON_PATH}")
    print(f"CSV:  {OUT_CSV_PATH}")

    # 5 ejemplos representativos (priorizando los más ricos en metadatos + algunos OSM puros)
    rich = [r for r in merged if r.get("nombre") and (r.get("wikidata_qid") or r.get("imagen") or r.get("commons"))][:3]
    osm_only = [r for r in merged if r not in rich and r.get("tags_osm")][:2]
    examples = rich + osm_only

    print("\n=== 5 EJEMPLOS REALES ===")
    for ex in examples:
        print(
            f"- [{ex['fuente']}] {ex['nombre'] or '(sin nombre)'} | "
            f"coords=({ex['lat']}, {ex['lon']}) | QID={ex['wikidata_qid']} | "
            f"tags={json.dumps(ex['tags_osm'], ensure_ascii=False)}"
        )


if __name__ == "__main__":
    main()
