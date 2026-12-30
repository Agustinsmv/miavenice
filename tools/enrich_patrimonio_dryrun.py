#!/usr/bin/env python3
"""
Enriquecimiento en seco (SOLO LECTURA) de las filas geolocalizadas de
`public.lugares` con `capa = 'patrimonio'` en Supabase, cruzando con
Wikidata (SPARQL) y Wikipedia REST API (es -> it -> en).

NO ejecuta INSERT, UPDATE ni DELETE en Supabase.
Genera:
  - C:\\MiaVenice\\tools\\out\\patrimonio_196_preview.json
  - C:\\MiaVenice\\tools\\out\\patrimonio_196_resumen.md
"""

from __future__ import annotations

import difflib
import json
import math
import re
import ssl
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
OUT_DIR = TOOLS_DIR / "out"
PREVIEW_JSON_PATH = OUT_DIR / "patrimonio_196_preview.json"
SUMMARY_MD_PATH = OUT_DIR / "patrimonio_196_resumen.md"

SUPABASE_URL = "https://mknzipucvymxccboxabt.supabase.co"
SUPABASE_KEY = "sb_publishable_FVBG3CIDPOXX-uZ8D_mpBQ_NMQD5juW"

USER_AGENT = "MiaVenice-PatrimonioDryRun/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"

MAX_RADIUS_METERS = 120.0
WIKIPEDIA_DELAY_SEC = 0.12
MAX_EXTRACT_CHARS = 320

# QIDs prioritarios de patrimonio (iglesias, museos, palacios, teatros, monumentos, bienes culturales)
HERITAGE_P31_QIDS = {
    "Q16970",    # church building
    "Q163687",   # basilica
    "Q2977",     # cathedral
    "Q33506",    # museum
    "Q16560",    # palace
    "Q24354",    # theater
    "Q4989906",  # monument
    "Q570116",   # tourist attraction
    "Q35112127", # historic building
    "Q207694",   # art museum
    "Q1007870",  # art gallery
    "Q7075",     # library
    "Q44539",    # temple
    "Q15991303", # historic house museum
    "Q839954",   # archaeological site
    "Q23413",    # castle
    "Q153562",   # opera house
    "Q41253",    # movie theater
    "Q174782",   # square / campo
    "Q12280",    # bridge
    "Q860861",   # sculpture / artwork
    "Q41176",    # building
}

GENERIC_PREFIXES = (
    "chiesa di ",
    "chiesa della ",
    "chiesa dei ",
    "chiesa delle ",
    "chiesa del ",
    "chiesa ",
    "basilica di ",
    "basilica della ",
    "basilica dei ",
    "basilica ",
    "iglesia de ",
    "iglesia ",
    "church of ",
    "palazzo ",
    "palacio ",
    "museo ",
    "museum ",
    "teatro ",
    "theatre ",
    "theater ",
    "fondazione ",
    "scuola grande di ",
    "scuola grande ",
    "scuola di ",
    "galleria ",
    "monumento ",
)

STOP_WORDS = {
    "di", "del", "della", "dei", "degli", "delle", "da", "a", "al", "alla",
    "de", "la", "el", "los", "las", "y", "e", "the", "of", "and", "in",
    "il", "lo", "i", "gli", "le", "un", "una", "venezia", "venice", "venecia",
}


def get_ssl_context() -> ssl.SSLContext:
    # Entorno Windows con fecha adelantada: intentar contexto estándar y caer a unverified solo si falla verificación
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 30) -> Any:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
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


def normalize_existing_url(raw_url: Any) -> tuple[str | None, bool]:
    """
    Limpia enlace_reserva:
    - Descarta 'No disponible', 'N/A', vacío.
    - Pasa a minúsculas si empieza por HTTP:// o HTTPS://.
    - Añade https:// si empieza por WWW. (y normaliza a minúsculas si venía en mayúsculas).
    Devuelve (url_limpia_o_None, fue_normalizada).
    """
    if raw_url is None:
        return None, False
    val = str(raw_url).strip()
    if not val or val.lower() in {"no disponible", "n/a", "null", "none", "-"}:
        return None, False

    if val.startswith(("HTTP://", "HTTPS://")):
        cleaned = val.lower()
        return cleaned, cleaned != val
    if val.upper().startswith("WWW."):
        cleaned = f"https://{val.lower()}"
        return cleaned, True
    if val.startswith(("http://", "https://")):
        return val, False
    if "." in val and " " not in val:
        cleaned = f"https://{val.lower()}"
        return cleaned, True
    return None, False


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_name(text: str, strip_generic: bool = False) -> str:
    s = strip_accents(text).lower().strip()
    s = s.replace("’", "'").replace("`", "'")
    s = re.sub(r"\bs\.\s*", "san ", s)
    s = re.sub(r"\bss\.\s*", "santi ", s)
    s = re.sub(r"[^a-z0-9\s']", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if strip_generic:
        for pref in GENERIC_PREFIXES:
            if s.startswith(pref):
                s = s[len(pref):].strip()
                break
        tokens = [t for t in s.split() if t not in STOP_WORDS]
        s = " ".join(tokens)
    return s


def name_similarity(a: str, b: str) -> float:
    na = normalize_name(a, strip_generic=False)
    nb = normalize_name(b, strip_generic=False)
    ca = normalize_name(a, strip_generic=True)
    cb = normalize_name(b, strip_generic=True)
    if not na or not nb:
        return 0.0
    if na == nb or (ca and cb and ca == cb):
        return 1.0
    r_full = difflib.SequenceMatcher(None, na, nb).ratio()
    r_core = difflib.SequenceMatcher(None, ca, cb).ratio() if ca and cb else 0.0
    contain_bonus = 0.0
    if ca and cb and len(ca) >= 5 and len(cb) >= 5 and (ca in cb or cb in ca):
        contain_bonus = 0.85
    return max(r_full, r_core, contain_bonus)


def fetch_supabase_patrimonio() -> list[dict[str, Any]]:
    cols = "id,nombre,subtipo,categoria,direccion,sestiere_oficial,latitud,longitud,enlace_reserva,notas_historicas"
    url = (
        f"{SUPABASE_URL}/rest/v1/lugares"
        f"?capa=eq.patrimonio&latitud=not.is.null&longitud=not.is.null"
        f"&select={cols}&order=id.asc&limit=1000"
    )
    rows = http_get_json(
        url,
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        },
    )
    return rows if isinstance(rows, list) else []


def parse_wkt_point(wkt: str) -> tuple[float, float] | None:
    m = re.search(r"Point\(\s*([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s*\)", wkt or "")
    if not m:
        return None
    lon, lat = float(m.group(1)), float(m.group(2))
    return lat, lon


def extract_wiki_title(sitelink_url: str) -> str | None:
    if not sitelink_url:
        return None
    m = re.search(r"/wiki/(.+)$", sitelink_url)
    if not m:
        return None
    return urllib.parse.unquote(m.group(1))


def fetch_wikidata_venice_entities() -> list[dict[str, Any]]:
    """
    Descarga en un único SPARQL (usando el índice geoespacial wikibase:box)
    las entidades en el ámbito de Venecia (12.15..12.60, 45.15..45.60)
    con etiqueta, P31, P856 y sitelinks es/it/en.
    """
    sparql = """
SELECT ?item ?itemLabel ?labelEs ?labelIt ?labelEn ?coord ?website ?p31
       ?articleEs ?articleIt ?articleEn
WHERE {
  SERVICE wikibase:box {
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(12.15 45.15)"^^geo:wktLiteral .
    bd:serviceParam wikibase:cornerNorthEast "Point(12.60 45.60)"^^geo:wktLiteral .
  }
  OPTIONAL { ?item wdt:P31 ?p31 . }
  OPTIONAL { ?item wdt:P856 ?website . }
  OPTIONAL { ?item rdfs:label ?labelEs FILTER(LANG(?labelEs) = "es") }
  OPTIONAL { ?item rdfs:label ?labelIt FILTER(LANG(?labelIt) = "it") }
  OPTIONAL { ?item rdfs:label ?labelEn FILTER(LANG(?labelEn) = "en") }
  OPTIONAL {
    ?articleEs schema:about ?item ; schema:isPartOf <https://es.wikipedia.org/> .
  }
  OPTIONAL {
    ?articleIt schema:about ?item ; schema:isPartOf <https://it.wikipedia.org/> .
  }
  OPTIONAL {
    ?articleEn schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> .
  }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "it,es,en". }
}
""".strip()

    url = f"{SPARQL_ENDPOINT}?{urllib.parse.urlencode({'query': sparql, 'format': 'json'})}"
    data = http_get_json(url, headers={"Accept": "application/sparql-results+json"}, timeout=60)
    bindings = data.get("results", {}).get("bindings", [])

    entities_by_qid: dict[str, dict[str, Any]] = {}
    for b in bindings:
        item_uri = b.get("item", {}).get("value", "")
        qid = item_uri.rsplit("/", 1)[-1]
        if not qid.startswith("Q"):
            continue
        coords = parse_wkt_point(b.get("coord", {}).get("value", ""))
        if not coords:
            continue
        lat, lon = coords

        p31_uri = b.get("p31", {}).get("value", "")
        p31_qid = p31_uri.rsplit("/", 1)[-1] if p31_uri else ""

        ent = entities_by_qid.get(qid)
        if ent is None:
            labels = []
            for lk in ("labelIt", "labelEs", "labelEn", "itemLabel"):
                lv = b.get(lk, {}).get("value", "").strip()
                if lv and lv not in labels and not lv.startswith("Q"):
                    labels.append(lv)
            p31_set = {p31_qid} if p31_qid.startswith("Q") else set()
            ent = {
                "qid": qid,
                "labels": labels,
                "lat": lat,
                "lon": lon,
                "p31": p31_set,
                "is_heritage": bool(p31_set & HERITAGE_P31_QIDS),
                "website": b.get("website", {}).get("value", "").strip() or None,
                "wiki": {
                    "es": extract_wiki_title(b.get("articleEs", {}).get("value", "")),
                    "it": extract_wiki_title(b.get("articleIt", {}).get("value", "")),
                    "en": extract_wiki_title(b.get("articleEn", {}).get("value", "")),
                },
            }
            entities_by_qid[qid] = ent
        else:
            if p31_qid.startswith("Q"):
                ent["p31"].add(p31_qid)
                if p31_qid in HERITAGE_P31_QIDS:
                    ent["is_heritage"] = True
            if not ent["website"]:
                w = b.get("website", {}).get("value", "").strip()
                if w:
                    ent["website"] = w

    return list(entities_by_qid.values())


def trim_extract(text: str, max_chars: int = MAX_EXTRACT_CHARS) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return ""
    # Tomar como máximo 2-3 frases sin exceder max_chars
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    out = ""
    for sent in sentences[:3]:
        candidate = f"{out} {sent}".strip() if out else sent
        if len(candidate) <= max_chars:
            out = candidate
        else:
            break
    if out:
        return out
    cut = clean[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:")
    return f"{cut}..."


def fetch_wikipedia_extract(wiki_titles: dict[str, str | None], cache: dict[tuple[str, str], str | None]) -> tuple[str | None, str | None]:
    for lang in ("es", "it", "en"):
        title = wiki_titles.get(lang)
        if not title:
            continue
        cache_key = (lang, title)
        if cache_key in cache:
            ext = cache[cache_key]
            if ext:
                return ext, lang
            continue

        encoded_title = urllib.parse.quote(title.replace(" ", "_"), safe="")
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"
        try:
            data = http_get_json(url, timeout=15)
            raw_ext = str(data.get("extract") or "").strip()
            trimmed = trim_extract(raw_ext) if raw_ext else None
            cache[cache_key] = trimmed
            time.sleep(WIKIPEDIA_DELAY_SEC)
            if trimmed:
                return trimmed, lang
        except Exception:
            cache[cache_key] = None
            time.sleep(WIKIPEDIA_DELAY_SEC)
    return None, None


def find_best_match(row: dict[str, Any], wd_entities: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str, float, float]:
    rlat, rlon = float(row["latitud"]), float(row["longitud"])
    rname = str(row.get("nombre") or "")

    best_ent = None
    best_score = -1.0
    best_sim = 0.0
    best_dist = 9999.0

    for ent in wd_entities:
        if abs(ent["lat"] - rlat) > 0.002 or abs(ent["lon"] - rlon) > 0.0025:
            continue
        dist = haversine_meters(rlat, rlon, ent["lat"], ent["lon"])
        if dist > MAX_RADIUS_METERS:
            continue
        sim = max((name_similarity(rname, lbl) for lbl in ent["labels"]), default=0.0)
        if sim < 0.35:
            continue
        heritage_bonus = 0.08 if ent["is_heritage"] else 0.0
        dist_bonus = 0.05 * (1.0 - dist / MAX_RADIUS_METERS)
        score = sim + heritage_bonus + dist_bonus
        if score > best_score:
            best_score = score
            best_ent = ent
            best_sim = sim
            best_dist = dist

    if best_ent is None:
        return None, "sin match", 0.0, 0.0

    if best_sim >= 0.72 or (best_sim >= 0.60 and best_ent["is_heritage"] and best_dist <= 80.0):
        confidence = "alta"
    elif best_sim >= 0.45 or (best_sim >= 0.38 and best_ent["is_heritage"]):
        confidence = "media"
    else:
        return None, "sin match", 0.0, 0.0

    return best_ent, confidence, best_sim, best_dist


def main() -> None:
    print("1. Leyendo filas geolocalizadas de public.lugares (capa='patrimonio')...")
    rows = fetch_supabase_patrimonio()
    print(f"   -> {len(rows)} filas obtenidas.")

    print("2. Descargando entidades de Wikidata para Venecia (SPARQL)...")
    wd_entities = fetch_wikidata_venice_entities()
    print(f"   -> {len(wd_entities)} entidades Wikidata con coordenadas en el área.")

    wiki_cache: dict[tuple[str, str], str | None] = {}
    preview: list[dict[str, Any]] = []

    stats = {
        "total": len(rows),
        "alta": 0,
        "media": 0,
        "sin_match": 0,
        "urls_existentes_normalizadas": 0,
        "webs_nuevas": 0,
        "notas_nuevas": 0,
        "wiki_langs": {"es": 0, "it": 0, "en": 0},
    }

    print("3. Cruzando filas con Wikidata y Wikipedia REST API...")
    for idx, row in enumerate(rows, start=1):
        clean_existing_url, was_normalized = normalize_existing_url(row.get("enlace_reserva"))
        if was_normalized:
            stats["urls_existentes_normalizadas"] += 1

        ent, confidence, sim, dist = find_best_match(row, wd_entities)

        proposed_web = clean_existing_url
        web_source = "existente_normalizada" if clean_existing_url else None
        proposed_notes = row.get("notas_historicas") or None
        notes_lang = None
        fuente_enriquecimiento = None

        if ent is not None:
            if confidence == "alta":
                stats["alta"] += 1
            else:
                stats["media"] += 1

            if not proposed_web and ent.get("website"):
                norm_wd_web, _ = normalize_existing_url(ent["website"])
                if norm_wd_web:
                    proposed_web = norm_wd_web
                    web_source = f"Wikidata {ent['qid']} (P856)"
                    stats["webs_nuevas"] += 1

            if not proposed_notes:
                ext, lang = fetch_wikipedia_extract(ent["wiki"], wiki_cache)
                if ext:
                    proposed_notes = ext
                    notes_lang = lang
                    stats["notas_nuevas"] += 1
                    if lang in stats["wiki_langs"]:
                        stats["wiki_langs"][lang] += 1

            fuente_parts = [f"Wikidata {ent['qid']}"]
            if notes_lang:
                fuente_parts.append(f"Wikipedia {notes_lang}")
            fuente_enriquecimiento = " / ".join(fuente_parts)
        else:
            stats["sin_match"] += 1

        preview.append(
            {
                "id": row["id"],
                "actual": {
                    "nombre": row.get("nombre"),
                    "subtipo": row.get("subtipo"),
                    "categoria": row.get("categoria"),
                    "direccion": row.get("direccion"),
                    "sestiere_oficial": row.get("sestiere_oficial"),
                    "latitud": row.get("latitud"),
                    "longitud": row.get("longitud"),
                    "enlace_reserva": row.get("enlace_reserva"),
                    "notas_historicas": row.get("notas_historicas"),
                },
                "confianza": confidence,
                "match": {
                    "wikidata_id": ent["qid"],
                    "etiquetas": ent["labels"],
                    "distancia_m": round(dist, 1),
                    "similitud": round(sim, 3),
                    "es_patrimonio_p31": ent["is_heritage"],
                }
                if ent
                else None,
                "propuesta": {
                    "enlace_reserva": proposed_web,
                    "origen_web": web_source,
                    "notas_historicas": proposed_notes,
                    "fuente": fuente_enriquecimiento,
                },
            }
        )

        if idx % 40 == 0 or idx == len(rows):
            print(f"   Procesadas {idx}/{len(rows)}...")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_JSON_PATH.write_text(json.dumps(preview, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Generar resumen Markdown legible para revisión manual
    md_lines = [
        "# Dry-run de enriquecimiento: Patrimonio (196 geolocalizadas)",
        "",
        f"- **Total revisadas:** {stats['total']}",
        f"- **Match alta confianza:** {stats['alta']}",
        f"- **Match media confianza:** {stats['media']}",
        f"- **Sin match:** {stats['sin_match']}",
        f"- **URLs existentes normalizadas:** {stats['urls_existentes_normalizadas']}",
        f"- **Webs nuevas aportadas (Wikidata P856):** {stats['webs_nuevas']}",
        f"- **Notas históricas propuestas (Wikipedia):** {stats['notas_nuevas']} "
        f"(es={stats['wiki_langs']['es']}, it={stats['wiki_langs']['it']}, en={stats['wiki_langs']['en']})",
        "",
        "## Muestra de matches (primeros 30)",
        "",
        "| ID | Nombre | Confianza | Wikidata | Dist (m) | Web propuesta | Fuente notas |",
        "|---:|---|---|---|---:|---|---|",
    ]
    for item in [p for p in preview if p["match"]][:30]:
        m = item["match"]
        pr = item["propuesta"]
        md_lines.append(
            f"| {item['id']} | {item['actual']['nombre']} | {item['confianza']} | "
            f"{m['wikidata_id']} | {m['distancia_m']} | {pr['enlace_reserva'] or '—'} | "
            f"{pr['fuente'] or '—'} |"
        )
    SUMMARY_MD_PATH.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("\n=== RESUMEN DRY-RUN PATRIMONIO ===")
    print(f"  Total revisadas               : {stats['total']}")
    print(f"  Match confianza ALTA          : {stats['alta']}")
    print(f"  Match confianza MEDIA         : {stats['media']}")
    print(f"  Sin match                     : {stats['sin_match']}")
    print(f"  URLs existentes normalizadas  : {stats['urls_existentes_normalizadas']}")
    print(f"  Webs nuevas aportadas (P856)  : {stats['webs_nuevas']}")
    print(
        f"  Notas históricas rellenadas   : {stats['notas_nuevas']} "
        f"(es={stats['wiki_langs']['es']}, it={stats['wiki_langs']['it']}, en={stats['wiki_langs']['en']})"
    )
    print(f"  Preview JSON : {PREVIEW_JSON_PATH}")
    print(f"  Resumen MD   : {SUMMARY_MD_PATH}")


if __name__ == "__main__":
    main()
