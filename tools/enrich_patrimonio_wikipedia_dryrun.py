#!/usr/bin/env python3
"""
Enriquecimiento en seco (SOLO LECTURA) de enlaces Wikidata/Wikipedia para las
filas de `public.lugares` (`capa = 'patrimonio'`) sin web válida en
`enlace_reserva` (vacía, NULL o "No disponible").

Reutiliza la lógica de `enrich_patrimonio_dryrun.py` (SPARQL wikibase:box) y
`enrich_patrimonio_rescue.py` (`wbsearchentities` + `wbgetentities`) usando
nombre y coordenadas para evitar homónimos fuera de Venecia/laguna.

NO ejecuta INSERT, UPDATE ni DELETE en Supabase.
Genera:
  - C:\\MiaVenice\\tools\\out\\patrimonio_wikipedia_dryrun.json
  - C:\\MiaVenice\\tools\\out\\patrimonio_wikipedia_dryrun.csv
"""

from __future__ import annotations

import csv
import json
import sys
import urllib.parse
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_dryrun as dry  # noqa: E402
import enrich_patrimonio_rescue as rescue  # noqa: E402

OUT_DIR = TOOLS_DIR / "out"
OUT_JSON_PATH = OUT_DIR / "patrimonio_wikipedia_dryrun.json"
OUT_CSV_PATH = OUT_DIR / "patrimonio_wikipedia_dryrun.csv"

SPARQL_SEARCH_RADIUS_METERS = 250.0


def fetch_patrimonio_without_web() -> list[dict[str, Any]]:
    """Lee todas las filas de `capa = 'patrimonio'` y filtra las que no tienen web válida."""
    cols = (
        "id,nombre,subtipo,categoria,direccion,sestiere_oficial,"
        "latitud,longitud,enlace_reserva"
    )
    all_rows: list[dict[str, Any]] = []
    offset = 0
    limit = 1000
    while True:
        url = (
            f"{dry.SUPABASE_URL}/rest/v1/lugares"
            f"?capa=eq.patrimonio&select={cols}&order=id.asc&limit={limit}&offset={offset}"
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

    return [
        row for row in all_rows
        if dry.normalize_existing_url(row.get("enlace_reserva"))[0] is None
    ]


def build_wikipedia_url(lang: str, title: str | None) -> str | None:
    if not title:
        return None
    slug = urllib.parse.quote(title.strip().replace(" ", "_"), safe="()_'-.,:")
    return f"https://{lang}.wikipedia.org/wiki/{slug}"


def pick_priority_wikipedia(wiki_urls: dict[str, str | None]) -> str | None:
    """Prioriza it.wikipedia.org -> es.wikipedia.org -> en.wikipedia.org."""
    for lang in ("it", "es", "en"):
        if wiki_urls.get(lang):
            return wiki_urls[lang]
    return None


def search_sparql_candidate(
    row: dict[str, Any],
    wd_entities: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str, float, float | None]:
    """Busca candidato cercano en entidades SPARQL descargadas para el área de Venecia."""
    lat_raw = row.get("latitud")
    lon_raw = row.get("longitud")
    if lat_raw is None or lon_raw is None:
        return None, "none", 0.0, None

    rlat, rlon = float(lat_raw), float(lon_raw)
    rname = str(row.get("nombre") or "")

    best_ent = None
    best_score = -1.0
    best_sim = 0.0
    best_dist: float | None = None

    for ent in wd_entities:
        if abs(ent["lat"] - rlat) > 0.004 or abs(ent["lon"] - rlon) > 0.005:
            continue
        dist = dry.haversine_meters(rlat, rlon, ent["lat"], ent["lon"])
        if dist > SPARQL_SEARCH_RADIUS_METERS:
            continue

        sim = max((dry.name_similarity(rname, lbl) for lbl in ent["labels"]), default=0.0)
        if sim < 0.38:
            continue

        has_wiki = any(ent["wiki"].get(l) for l in ("it", "es", "en"))
        heritage_bonus = 0.08 if ent["is_heritage"] else 0.0
        wiki_bonus = 0.04 if has_wiki else 0.0
        dist_bonus = 0.05 * (1.0 - dist / SPARQL_SEARCH_RADIUS_METERS)
        score = sim + heritage_bonus + wiki_bonus + dist_bonus

        if score > best_score:
            best_score = score
            best_ent = ent
            best_sim = sim
            best_dist = dist

    if best_ent is None or best_dist is None:
        return None, "none", 0.0, None

    if best_dist <= 120.0 and (
        best_sim >= 0.72
        or (best_sim >= 0.60 and best_ent["is_heritage"] and best_dist <= 80.0)
    ):
        conf = "high"
    elif best_dist <= 200.0 and (
        best_sim >= 0.48
        or (best_sim >= 0.38 and best_ent["is_heritage"] and best_dist <= 120.0)
    ):
        conf = "medium"
    elif best_sim >= 0.45:
        conf = "low"
    else:
        return None, "none", 0.0, None

    return best_ent, conf, best_sim, best_dist


def search_wb_fallback(row: dict[str, Any]) -> tuple[dict[str, Any] | None, str, float, float | None]:
    """Fallback con wbsearchentities + wbgetentities acotado al área de Venecia/laguna."""
    nombre = str(row.get("nombre") or "").strip()
    sestiere = str(row.get("sestiere_oficial") or "").strip()
    clean_q = nombre.split("(")[0].strip() if "(" in nombre else nombre

    queries = [clean_q]
    if sestiere and sestiere.lower() not in clean_q.lower():
        queries.append(f"{clean_q} {sestiere}")
    if "venezia" not in clean_q.lower():
        queries.append(f"{clean_q} Venezia")

    candidate_qids: list[str] = []
    for q in queries:
        for qid in rescue.wb_search_candidates(q, lang="it"):
            if qid not in candidate_qids:
                candidate_qids.append(qid)
        if len(candidate_qids) >= 8:
            break

    if not candidate_qids:
        return None, "none", 0.0, None

    entities = rescue.wb_get_entities(candidate_qids[:10])
    lat_raw = row.get("latitud")
    lon_raw = row.get("longitud")
    has_row_coords = lat_raw is not None and lon_raw is not None
    rlat = float(lat_raw) if has_row_coords else None
    rlon = float(lon_raw) if has_row_coords else None

    best_det = None
    best_score = -1.0
    best_sim = 0.0
    best_dist: float | None = None

    for qid in candidate_qids:
        raw_ent = entities.get(qid)
        if not raw_ent:
            continue
        det = rescue.parse_entity_details(raw_ent)
        if not rescue.is_in_venice_area(det):
            continue

        sim = max((dry.name_similarity(nombre, lbl) for lbl in det["labels"]), default=0.0)
        if sim < 0.55:
            continue

        dist: float | None = None
        if has_row_coords and det["lat"] is not None and det["lon"] is not None:
            dist = dry.haversine_meters(rlat, rlon, det["lat"], det["lon"])  # type: ignore[arg-type]

        has_wiki = any(det["wiki"].get(l) for l in ("it", "es", "en"))
        dist_bonus = 0.12 if (dist is not None and dist <= 1500.0) else 0.0
        wiki_bonus = 0.05 if has_wiki else 0.0
        score = sim + dist_bonus + wiki_bonus
        if score > best_score:
            best_score = score
            best_det = det
            best_sim = sim
            best_dist = dist

    if best_det is None:
        return None, "none", 0.0, None

    if best_dist is not None:
        if best_dist <= 250.0 and best_sim >= 0.85:
            conf = "high"
        elif best_dist <= 1500.0 and best_sim >= 0.72:
            conf = "medium"
        elif best_dist <= 5000.0 and best_sim >= 0.65:
            conf = "low"
        else:
            conf = "low" if best_sim >= 0.75 else "none"
    else:
        conf = "low" if best_sim >= 0.70 else "none"

    if conf == "none":
        return None, "none", 0.0, None

    return best_det, conf, best_sim, best_dist


def main() -> None:
    print("1. Leyendo filas de public.lugares (capa='patrimonio') sin enlace_reserva válido...")
    rows = fetch_patrimonio_without_web()
    print(f"   -> {len(rows)} filas sin web obtenidas.")

    print("2. Descargando entidades de Wikidata para el área de Venecia (SPARQL)...")
    wd_entities = dry.fetch_wikidata_venice_entities()
    print(f"   -> {len(wd_entities)} entidades Wikidata con coordenadas en la laguna.")

    results: list[dict[str, Any]] = []
    counts = {"high": 0, "medium": 0, "low": 0, "none": 0}
    wiki_counts = {"it": 0, "es": 0, "en": 0, "any": 0}

    print("3. Buscando candidatos Wikidata/Wikipedia (SPARQL cercano + fallback wbsearchentities)...")
    for idx, row in enumerate(rows, start=1):
        match, conf, _sim, dist = search_sparql_candidate(row, wd_entities)

        # Si no hubo match cercano o el match SPARQL no tenía ningún artículo Wikipedia y era débil,
        # intentar fallback con wbsearchentities acotado a Venecia/laguna.
        if match is None:
            match, conf, _sim, dist = search_wb_fallback(row)

        counts[conf] += 1

        if match is not None:
            wiki_raw = match["wiki"]
            wiki_urls = {
                "it": build_wikipedia_url("it", wiki_raw.get("it")),
                "es": build_wikipedia_url("es", wiki_raw.get("es")),
                "en": build_wikipedia_url("en", wiki_raw.get("en")),
            }
            for lang in ("it", "es", "en"):
                if wiki_urls[lang]:
                    wiki_counts[lang] += 1
            if any(wiki_urls.values()):
                wiki_counts["any"] += 1

            record = {
                "id": row["id"],
                "nombre": row["nombre"],
                "latitud": row.get("latitud"),
                "longitud": row.get("longitud"),
                "wikidata_qid": match["qid"],
                "wikidata_label": match["labels"][0] if match["labels"] else None,
                "wikipedia_it": wiki_urls["it"],
                "wikipedia_es": wiki_urls["es"],
                "wikipedia_en": wiki_urls["en"],
                "wikipedia_prioritaria": pick_priority_wikipedia(wiki_urls),
                "distancia_metros_al_item": round(dist, 1) if dist is not None else None,
                "confianza": conf,
            }
        else:
            record = {
                "id": row["id"],
                "nombre": row["nombre"],
                "latitud": row.get("latitud"),
                "longitud": row.get("longitud"),
                "wikidata_qid": None,
                "wikidata_label": None,
                "wikipedia_it": None,
                "wikipedia_es": None,
                "wikipedia_en": None,
                "wikipedia_prioritaria": None,
                "distancia_metros_al_item": None,
                "confianza": "none",
            }

        results.append(record)
        if idx % 30 == 0 or idx == len(rows):
            print(f"   Procesadas {idx}/{len(rows)}...")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_fields = [
        "id",
        "nombre",
        "latitud",
        "longitud",
        "wikidata_qid",
        "wikidata_label",
        "wikipedia_it",
        "wikipedia_es",
        "wikipedia_en",
        "wikipedia_prioritaria",
        "distancia_metros_al_item",
        "confianza",
    ]
    with OUT_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(results)

    print("\n=== RESUMEN DRY-RUN WIKIPEDIA (PATRIMONIO SIN WEB) ===")
    print(f"Total filas analizadas: {len(results)}")
    print(f"  - high:   {counts['high']}")
    print(f"  - medium: {counts['medium']}")
    print(f"  - low:    {counts['low']}")
    print(f"  - none:   {counts['none']}")
    print(
        f"Artículos Wikipedia encontrados -> total con >=1: {wiki_counts['any']} "
        f"(it: {wiki_counts['it']}, es: {wiki_counts['es']}, en: {wiki_counts['en']})"
    )
    print(f"JSON guardado en: {OUT_JSON_PATH}")
    print(f"CSV guardado en:  {OUT_CSV_PATH}")

    high_examples = [r for r in results if r["confianza"] == "high" and r["wikipedia_prioritaria"]][:3]
    med_examples = [r for r in results if r["confianza"] == "medium" and r["wikipedia_prioritaria"]][:2]
    if len(high_examples) + len(med_examples) < 5:
        extra = [
            r for r in results
            if r["confianza"] in ("high", "medium")
            and r not in high_examples
            and r not in med_examples
        ]
        for r in extra:
            if len(high_examples) + len(med_examples) >= 5:
                break
            med_examples.append(r)

    print("\n=== 5 EJEMPLOS REALES (HIGH Y MEDIUM) ===")
    for ex in high_examples + med_examples:
        print(
            f"- [{ex['confianza'].upper()}] id={ex['id']} | {ex['nombre']} | "
            f"QID={ex['wikidata_qid']} | dist={ex['distancia_metros_al_item']} m | "
            f"wiki_it={ex['wikipedia_it']} | wiki_es={ex['wikipedia_es']} | wiki_en={ex['wikipedia_en']}"
        )


if __name__ == "__main__":
    main()
