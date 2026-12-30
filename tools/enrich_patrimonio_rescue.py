#!/usr/bin/env python3
"""
Rescate en seco (SOLO LECTURA) de:
1. Las 28 filas geolocalizadas de `patrimonio` que quedaron SIN MATCH en el primer dry-run,
   buscando en Wikidata (`wbsearchentities` + `wbgetentities`) sin límite de 120 m y
   en Wikipedia REST API (`es -> it -> en`).
2. Los 4 aciertos claros de confianza MEDIA confirmados manualmente:
   - 9462: M9 Museo 900 -> Q64143684
   - 9476: Duomo di San Lorenzo Martire -> Q3716364
   - 9621: Oratorio dell'Annunziata -> Q3355126
   - 9626: Oratorio Briati -> Q70112034
3. Triaje de las 23 filas potencialmente visitables sin coordenadas (`Albo_Comunale_Local`)
   para decidir si se geocodifican o pasan a Noialtri.

NO ejecuta ningún UPDATE en Supabase.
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
PREVIEW_196_PATH = TOOLS_DIR / "out" / "patrimonio_196_preview.json"
RESCUE_JSON_PATH = TOOLS_DIR / "patrimonio_rescue_preview.json"
RESCUE_MD_PATH = TOOLS_DIR / "patrimonio_rescue_resumen.md"

SUPABASE_URL = "https://mknzipucvymxccboxabt.supabase.co"
SUPABASE_KEY = "sb_publishable_FVBG3CIDPOXX-uZ8D_mpBQ_NMQD5juW"
USER_AGENT = "MiaVenice-PatrimonioRescue/1.0 (https://miavenice.local; contact=admin@miavenice.local)"

CONFIRMED_MEDIA_QIDS: dict[int, str] = {
    9462: "Q64143684",  # M9 Museo 900
    9476: "Q3716364",   # Duomo di San Lorenzo Martire
    9621: "Q3355126",   # Oratorio dell'Annunziata
    9626: "Q70112034",  # Oratorio Briati
}

EXCLUDED_MEDIA_IDS = {9442, 9467, 11911}  # Museo del Calcio, Atelier Galleria, El gato de Ciòsa

MAX_EXTRACT_CHARS = 320
API_DELAY_SEC = 0.15

VISITABLE_KW = (
    "chiesa", "basilica", "palazzo", "museo", "teatro", "monumento",
    "galleria", "biblioteca", "scuola grande", "fondazione", "cinema",
    "castello", "torre", "campanile", "ponte", "artwork", "museum",
    "theatre", "place of worship",
)
CIVIC_EXCLUDE_KW = ("associazione", "comitato", "aps", "onlus", "asd")


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> Any:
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


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_name(text: str) -> str:
    s = strip_accents(text).lower().strip()
    s = re.sub(r"\([^)]*\)", " ", s)  # quitar paréntesis como "(Visita)" o "(Sala Grande)"
    s = re.sub(r"[^a-z0-9\s']", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def name_similarity(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    r = difflib.SequenceMatcher(None, na, nb).ratio()
    if len(na) >= 6 and len(nb) >= 6 and (na in nb or nb in na):
        r = max(r, 0.86)
    return r


def normalize_url(raw_url: Any) -> str | None:
    if not raw_url:
        return None
    val = str(raw_url).strip()
    if not val or val.lower() in {"no disponible", "n/a", "null", "none", "-"}:
        return None
    if val.startswith(("HTTP://", "HTTPS://")):
        return val.lower()
    if val.upper().startswith("WWW."):
        return f"https://{val.lower()}"
    if val.startswith(("http://", "https://")):
        return val
    return None


def trim_extract(text: str, max_chars: int = MAX_EXTRACT_CHARS) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    out = ""
    for sent in sentences[:3]:
        cand = f"{out} {sent}".strip() if out else sent
        if len(cand) <= max_chars:
            out = cand
        else:
            break
    if out:
        return out
    return clean[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."


def fetch_wikipedia_extract(wiki_titles: dict[str, str | None]) -> tuple[str | None, str | None]:
    for lang in ("es", "it", "en"):
        title = wiki_titles.get(lang)
        if not title:
            continue
        encoded = urllib.parse.quote(title.replace(" ", "_"), safe="")
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded}"
        try:
            data = http_get_json(url, timeout=15)
            raw = str(data.get("extract") or "").strip()
            time.sleep(API_DELAY_SEC)
            if raw:
                return trim_extract(raw), lang
        except Exception:
            time.sleep(API_DELAY_SEC)
    return None, None


def wb_search_candidates(query: str, lang: str = "it") -> list[str]:
    params = urllib.parse.urlencode(
        {
            "action": "wbsearchentities",
            "format": "json",
            "language": lang,
            "uselang": lang,
            "limit": "8",
            "search": query,
        }
    )
    url = f"https://www.wikidata.org/w/api.php?{params}"
    try:
        data = http_get_json(url, timeout=15)
        time.sleep(API_DELAY_SEC)
        return [item["id"] for item in data.get("search", []) if item.get("id")]
    except Exception:
        return []


def wb_get_entities(qids: list[str]) -> dict[str, dict[str, Any]]:
    if not qids:
        return {}
    params = urllib.parse.urlencode(
        {
            "action": "wbgetentities",
            "format": "json",
            "ids": "|".join(qids[:50]),
            "props": "labels|descriptions|claims|sitelinks",
            "languages": "it|es|en",
        }
    )
    url = f"https://www.wikidata.org/w/api.php?{params}"
    try:
        data = http_get_json(url, timeout=20)
        time.sleep(API_DELAY_SEC)
        return data.get("entities", {})
    except Exception:
        return {}


def parse_entity_details(ent: dict[str, Any]) -> dict[str, Any]:
    qid = ent.get("id")
    labels = [
        ent.get("labels", {}).get(l, {}).get("value", "").strip()
        for l in ("it", "es", "en")
        if ent.get("labels", {}).get(l, {}).get("value")
    ]
    descs = " ".join(
        ent.get("descriptions", {}).get(l, {}).get("value", "")
        for l in ("it", "es", "en")
    ).lower()

    claims = ent.get("claims", {})
    lat, lon = None, None
    p625 = claims.get("P625", [])
    if p625:
        dv = p625[0].get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if isinstance(dv, dict) and "latitude" in dv and "longitude" in dv:
            lat, lon = float(dv["latitude"]), float(dv["longitude"])

    website = None
    p856 = claims.get("P856", [])
    if p856:
        website = normalize_url(p856[0].get("mainsnak", {}).get("datavalue", {}).get("value"))

    sitelinks = ent.get("sitelinks", {})
    wiki = {
        "es": sitelinks.get("eswiki", {}).get("title"),
        "it": sitelinks.get("itwiki", {}).get("title"),
        "en": sitelinks.get("enwiki", {}).get("title"),
    }
    return {
        "qid": qid,
        "labels": labels,
        "descs": descs,
        "lat": lat,
        "lon": lon,
        "website": website,
        "wiki": wiki,
    }


def is_in_venice_area(details: dict[str, Any]) -> bool:
    lat, lon = details.get("lat"), details.get("lon")
    if lat is not None and lon is not None:
        return 45.15 <= lat <= 45.60 and 12.15 <= lon <= 12.60
    descs = details.get("descs", "")
    return any(k in descs for k in ("venezia", "venice", "venecia", "mestre", "chioggia", "lido", "torcello", "pellestrina", "veneto"))


def rescue_sin_match_row(row: dict[str, Any]) -> dict[str, Any]:
    nombre = str(row.get("nombre") or "").strip()
    sestiere = str(row.get("sestiere_oficial") or "").strip()
    clean_q = re.sub(r"\([^)]*\)", "", nombre).strip()

    queries = [clean_q]
    if sestiere and sestiere.lower() not in clean_q.lower():
        queries.append(f"{clean_q} {sestiere}")
    if "venezia" not in clean_q.lower():
        queries.append(f"{clean_q} Venezia")

    candidate_qids: list[str] = []
    for q in queries:
        for qid in wb_search_candidates(q, lang="it"):
            if qid not in candidate_qids:
                candidate_qids.append(qid)
        if len(candidate_qids) >= 8:
            break

    entities = wb_get_entities(candidate_qids[:10])
    rlat, rlon = float(row["latitud"]), float(row["longitud"])

    best = None
    best_score = -1.0
    best_dist = None

    for qid in candidate_qids:
        raw_ent = entities.get(qid)
        if not raw_ent:
            continue
        det = parse_entity_details(raw_ent)
        if not is_in_venice_area(det):
            continue
        sim = max((name_similarity(nombre, lbl) for lbl in det["labels"]), default=0.0)
        if sim < 0.55:
            continue
        dist = haversine_meters(rlat, rlon, det["lat"], det["lon"]) if det["lat"] is not None else None
        # Penalizar levemente si está a más de 3 km (salvo Torcello/Lido que tenían coords aproximadas)
        dist_bonus = 0.1 if (dist is not None and dist <= 2500) else 0.0
        score = sim + dist_bonus
        if score > best_score:
            best_score = score
            best = det
            best_dist = dist

    if best is None:
        return {
            "id": row["id"],
            "origen": "sin_match_rescue",
            "nombre": nombre,
            "sestiere_oficial": sestiere,
            "confianza": "sin match",
            "wikidata_id": None,
            "distancia_m": None,
            "enlace_reserva_propuesta": normalize_url(row.get("enlace_reserva")),
            "notas_historicas_propuestas": None,
            "fuente": None,
        }

    ext, lang = fetch_wikipedia_extract(best["wiki"])
    prop_web = normalize_url(row.get("enlace_reserva")) or best.get("website")
    fuente = f"Wikidata {best['qid']}" + (f" / Wikipedia {lang}" if lang else "")

    return {
        "id": row["id"],
        "origen": "sin_match_rescue",
        "nombre": nombre,
        "sestiere_oficial": sestiere,
        "confianza": "rescatada" if (ext or prop_web) else "match_sin_texto",
        "wikidata_id": best["qid"],
        "etiqueta_wikidata": best["labels"][0] if best["labels"] else None,
        "distancia_m": round(best_dist, 1) if best_dist is not None else None,
        "enlace_reserva_propuesta": prop_web,
        "notas_historicas_propuestas": ext,
        "fuente": fuente,
    }


def fetch_visitable_no_coords() -> list[dict[str, Any]]:
    url = (
        f"{SUPABASE_URL}/rest/v1/lugares"
        f"?capa=eq.patrimonio&or=(latitud.is.null,longitud.is.null)"
        f"&select=id,nombre,subtipo,categoria,direccion,sestiere_oficial,enlace_reserva,redes_sociales&limit=2000"
    )
    rows = http_get_json(url, headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"})
    visitable: list[dict[str, Any]] = []
    for r in rows:
        txt = " ".join(str(r.get(k) or "") for k in ("nombre", "subtipo", "categoria")).lower()
        if any(k in txt for k in VISITABLE_KW) and not any(k in txt for k in CIVIC_EXCLUDE_KW):
            visitable.append(r)
    return visitable


def main() -> None:
    if not PREVIEW_196_PATH.exists():
        raise FileNotFoundError(f"Falta {PREVIEW_196_PATH}")

    preview_196 = json.loads(PREVIEW_196_PATH.read_text(encoding="utf-8"))
    sin_match_items = [p for p in preview_196 if p.get("confianza") == "sin match"]
    confirmed_media_items = [p for p in preview_196 if p["id"] in CONFIRMED_MEDIA_QIDS]

    print(f"1. Rescatando {len(sin_match_items)} filas SIN MATCH vía wbsearchentities...")
    rescued_results: list[dict[str, Any]] = []
    for idx, item in enumerate(sin_match_items, start=1):
        row = {"id": item["id"], **item["actual"]}
        res = rescue_sin_match_row(row)
        rescued_results.append(res)
        print(f"   [{idx:2d}/{len(sin_match_items)}] {row['nombre']} -> {res['wikidata_id'] or 'sin match'} ({res['confianza']})")

    print(f"\n2. Procesando {len(confirmed_media_items)} filas MEDIA confirmadas...")
    media_entities = wb_get_entities(list(CONFIRMED_MEDIA_QIDS.values()))
    confirmed_results: list[dict[str, Any]] = []
    for item in confirmed_media_items:
        rid = item["id"]
        qid = CONFIRMED_MEDIA_QIDS[rid]
        a = item["actual"]
        det = parse_entity_details(media_entities.get(qid, {"id": qid}))
        ext, lang = fetch_wikipedia_extract(det["wiki"])
        dist = haversine_meters(float(a["latitud"]), float(a["longitud"]), det["lat"], det["lon"]) if det["lat"] is not None else None
        prop_web = normalize_url(a.get("enlace_reserva")) or det.get("website")
        fuente = f"Wikidata {qid}" + (f" / Wikipedia {lang}" if lang else "")
        confirmed_results.append(
            {
                "id": rid,
                "origen": "media_confirmada",
                "nombre": a["nombre"],
                "sestiere_oficial": a.get("sestiere_oficial"),
                "confianza": "confirmada",
                "wikidata_id": qid,
                "etiqueta_wikidata": det["labels"][0] if det["labels"] else None,
                "distancia_m": round(dist, 1) if dist is not None else None,
                "enlace_reserva_propuesta": prop_web,
                "notas_historicas_propuestas": ext,
                "fuente": fuente,
            }
        )

    print("\n3. Extrayendo triaje de las filas potencialmente visitables sin coordenadas...")
    visitable_no_coords = fetch_visitable_no_coords()
    print(f"   -> {len(visitable_no_coords)} filas potencialmente visitables del Albo_Comunale_Local.")

    output_payload = {
        "media_confirmadas": confirmed_results,
        "rescate_sin_match": rescued_results,
        "triaje_visitables_sin_coords": visitable_no_coords,
    }
    RESCUE_JSON_PATH.write_text(json.dumps(output_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Generar Markdown de revisión
    rescued_ok = [r for r in rescued_results if r["wikidata_id"]]
    md = [
        "# Rescate de Patrimonio (en seco) y Triaje Albo Comunale",
        "",
        f"- **MEDIA confirmadas:** {len(confirmed_results)} (excluidos falsos positivos: IDs {sorted(EXCLUDED_MEDIA_IDS)})",
        f"- **SIN MATCH rescatadas con Wikidata:** {len(rescued_ok)} / {len(rescued_results)}",
        f"- **Visitables sin coordenadas (triaje Albo_Comunale_Local):** {len(visitable_no_coords)}",
        "",
        "## 1. Aciertos MEDIA confirmados (4)",
        "",
        "| ID | Nombre | Wikidata | Dist (m) | Web | Fuente |",
        "|---:|---|---|---:|---|---|",
    ]
    for r in confirmed_results:
        md.append(f"| {r['id']} | {r['nombre']} | {r['wikidata_id']} | {r['distancia_m']} | {r['enlace_reserva_propuesta'] or '—'} | {r['fuente']} |")

    md += [
        "",
        f"## 2. Rescate de las 28 filas SIN MATCH ({len(rescued_ok)} con candidato Wikidata)",
        "",
        "| ID | Nombre | Sestiere | Wikidata | Etiqueta WD | Dist (m) | Web | Fuente |",
        "|---:|---|---|---|---|---:|---|---|",
    ]
    for r in rescued_results:
        md.append(
            f"| {r['id']} | {r['nombre']} | {r['sestiere_oficial'] or '—'} | "
            f"{r['wikidata_id'] or '—'} | {r.get('etiqueta_wikidata') or '—'} | "
            f"{r['distancia_m'] if r['distancia_m'] is not None else '—'} | "
            f"{r['enlace_reserva_propuesta'] or '—'} | {r['fuente'] or '—'} |"
        )

    md += [
        "",
        f"## 3. Triaje de las {len(visitable_no_coords)} filas potencialmente visitables sin coordenadas (`Albo_Comunale_Local`)",
        "",
        "| ID | Nombre | Subtipo | Dirección | Web / Redes |",
        "|---:|---|---|---|---|",
    ]
    for r in visitable_no_coords:
        wr = r.get("enlace_reserva") or r.get("redes_sociales") or "—"
        md.append(f"| {r['id']} | {r.get('nombre')} | {r.get('subtipo') or '—'} | {r.get('direccion') or '—'} | {wr} |")

    RESCUE_MD_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nGuardados:\n  - {RESCUE_JSON_PATH}\n  - {RESCUE_MD_PATH}")


if __name__ == "__main__":
    main()
