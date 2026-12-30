#!/usr/bin/env python3
"""
Auditoría en modo SOLO LECTURA contra Wikipedia (it/es) y Wikidata para las 35 filas
de `C:\\MiaVenice\\Documentos\\tassini_palacios_ambiguos_manual.csv`.

Guarda artículos completos en `C:\\MiaVenice\\Documentos\\wikipedia_ambiguos_cache\\`
y genera `C:\\MiaVenice\\Documentos\\tassini_ambiguos_wikipedia_revision.csv`.
NO modifica BD ni `C:\\MiaVenice\\web\\`.
"""

from __future__ import annotations

import csv
import json
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_rescue as rescue  # noqa: E402
import sweep_tassini_ambiguos_osm as osm_sw  # noqa: E402

IN_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_ambiguos_manual.csv")
IN_JSON = Path(r"C:\MiaVenice\Documentos\tassini_palacios_trilingue.json")
CACHE_DIR = Path(r"C:\MiaVenice\Documentos\wikipedia_ambiguos_cache")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\tassini_ambiguos_wikipedia_revision.csv")

USER_AGENT = "MiaVenice-TassiniWikiAudit/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
API_DELAY = 0.18

SESTIERI = ("San Marco", "Castello", "Cannaregio", "Dorsoduro", "San Polo", "Santa Croce")
USE_KEYWORDS = (
    "hotel", "albergo", "museo", "comune di venezia", "municipio", "fondazione",
    "università", "ca' foscari", "demolit", "atterrat", "scompars", "ridotto",
)


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def http_get_json(url: str, timeout: int = 20) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            with urllib.request.urlopen(req, context=ssl._create_unverified_context(), timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        raise


def mw_search(query: str, lang: str = "it") -> str | None:
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": "3",
            "format": "json",
        }
    )
    url = f"https://{lang}.wikipedia.org/w/api.php?{params}"
    try:
        data = http_get_json(url)
        time.sleep(API_DELAY)
        hits = data.get("query", {}).get("search", [])
        for h in hits:
            title = str(h.get("title") or "").strip()
            low = title.lower()
            if any(k in low for k in ("palazzo", "ca'", "casa", "procuratie", "fondaco", "dandolo", "foscari")):
                return title
        return str(hits[0]["title"]).strip() if hits else None
    except Exception:
        return None


def fetch_wiki_full(lang: str, title: str) -> dict[str, Any] | None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{lang}_{title}")[:120] + ".json"
    cache_file = CACHE_DIR / safe_name
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    params = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "extracts|coordinates",
            "explaintext": "1",
            "titles": title,
            "redirects": "1",
            "format": "json",
        }
    )
    url = f"https://{lang}.wikipedia.org/w/api.php?{params}"
    try:
        data = http_get_json(url)
        time.sleep(API_DELAY)
        pages = data.get("query", {}).get("pages", {})
        for pid, pinfo in pages.items():
            if pid == "-1" or "missing" in pinfo:
                return None
            coords = pinfo.get("coordinates") or []
            lat = coords[0].get("lat") if coords else None
            lon = coords[0].get("lon") if coords else None
            res = {
                "lang": lang,
                "title": pinfo.get("title") or title,
                "url": f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote((pinfo.get('title') or title).replace(' ', '_'), safe='()_,-.:')}",
                "extract": pinfo.get("extract") or "",
                "lat": lat,
                "lon": lon,
            }
            cache_file.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
            return res
    except Exception:
        return None
    return None


def in_sestiere_bbox(lat: float | None, lon: float | None, sestiere: str | None) -> bool:
    if lat is None or lon is None:
        return False
    bbox = osm_sw.SESTIERE_BBOX.get(sestiere or "", osm_sw.DEFAULT_BBOX)
    # Margen leve de 0.0015 grados (~150 m) en bordes entre sestieri
    return (bbox[0] - 0.0015) <= lat <= (bbox[2] + 0.0015) and (bbox[1] - 0.0015) <= lon <= (bbox[3] + 0.0015)


def analyze_article(
    row: dict[str, str],
    jrec: dict[str, Any],
    wiki: dict[str, Any],
    qid_coords: tuple[float | None, float | None],
) -> dict[str, Any]:
    text = wiki.get("extract") or ""
    norm_text = strip_accents(text).lower()

    expected_sest = osm_sw.infer_sestiere(row) or ""
    found_sestieri = [s for s in SESTIERI if re.search(rf"\b{re.escape(s.lower())}\b", norm_text)]

    signals: list[str] = []
    if found_sestieri:
        signals.append("sestieri:" + ",".join(found_sestieri))

    # Vía / parroquia / N.A.
    na = (row.get("numero_anagrafico") or "").strip()
    na_hit = False
    if na:
        for npart in re.split(r"[,;/\s-]+", na):
            if len(npart) >= 2 and re.search(rf"\b{re.escape(npart)}\b", norm_text):
                na_hit = True
                signals.append(f"N.A.{npart}")
                break

    via = strip_accents((row.get("canal_o_calle_principal") or "").lower())
    via_tokens = [t for t in re.split(r"[\s,.'-]+", via) if len(t) >= 4 and t not in {"calle", "campo", "fondamenta", "riva", "canal", "grande"}]
    via_hit = any(t in norm_text for t in via_tokens)
    if via_hit:
        signals.append(f"via:{row.get('canal_o_calle_principal')}")

    parr = strip_accents((row.get("parroquia_normalizada") or "").lower())
    parr_tokens = [t for t in re.split(r"[\s,.'-]+", parr) if len(t) >= 4 and t not in {"campo", "santa", "santo", "santi", "chiesa", "della", "delle"}]
    parr_hit = any(t in norm_text for t in parr_tokens)
    if parr_hit:
        signals.append(f"parroquia:{row.get('parroquia_normalizada')}")

    uses = [kw for kw in USE_KEYWORDS if kw in norm_text]
    if uses:
        signals.append("uso:" + ",".join(uses[:3]))

    # Linajes / denominaciones
    fams = [strip_accents(f).lower() for f in (jrec.get("propietarios_y_familias") or []) if len(f) >= 4]
    fam_hits = [f for f in fams if f in norm_text]
    if fam_hits:
        signals.append("linaje:" + ",".join(fam_hits[:2]))

    # Detección de mezcla de palacios o conflicto de sestiere
    sest_conflict = bool(
        expected_sest
        and found_sestieri
        and expected_sest not in found_sestieri
    )
    multi_sest_conflict = bool(
        expected_sest
        and len(found_sestieri) >= 2
        and expected_sest in found_sestieri
        and re.search(r"\b(?:omonim|altri palazzi|due palazzi|non va confuso)\b", norm_text)
    )
    # Caso específico Dandolo / Danieli vs Farsetti / Riva del Carbon
    danieli_conflict = (
        "danieli" in norm_text
        and "farsetti" not in norm_text
        and expected_sest != "Castello"
    )

    lat_w = wiki.get("lat") if wiki.get("lat") is not None else qid_coords[0]
    lon_w = wiki.get("lon") if wiki.get("lon") is not None else qid_coords[1]

    if sest_conflict or multi_sest_conflict or danieli_conflict:
        verdict = "conflicto_sestiere_o_uso"
        req_hum = "si"
        lat_out, lon_out = "", ""
        reason_parts = []
        if sest_conflict:
            reason_parts.append(f"esperado {expected_sest}, artículo cita {'/'.join(found_sestieri)}")
        if multi_sest_conflict:
            reason_parts.append("artículo mezcla o advierte homónimos")
        if danieli_conflict:
            reason_parts.append("artículo describe Hotel Danieli (Castello)")
        nota = "; ".join(reason_parts)
    elif (expected_sest and expected_sest in found_sestieri) and (na_hit or via_hit or parr_hit or fam_hits):
        verdict = "coincide_fuerte"
        if lat_w is not None and lon_w is not None and in_sestiere_bbox(float(lat_w), float(lon_w), expected_sest):
            lat_out, lon_out = round(float(lat_w), 7), round(float(lon_w), 7)
            req_hum = "no"
            nota = "Sestiere y ubicación/linaje coinciden en texto y coordenadas"
        else:
            lat_out, lon_out = "", ""
            req_hum = "si"
            nota = "Texto coincide pero faltan coordenadas verificadas en bbox del sestiere"
    else:
        verdict = "posible_homonimo"
        req_hum = "si"
        lat_out, lon_out = "", ""
        nota = "Coincidencia parcial o sin confirmación suficiente de parroquia/vía"

    return {
        "veredicto_texto": verdict,
        "senales_encontradas": " | ".join(signals),
        "lat_wiki": lat_out,
        "lon_wiki": lon_out,
        "requiere_revision_humana": req_hum,
        "nota_corta": nota,
    }


def main() -> None:
    with IN_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        amb_rows = list(csv.DictReader(fh))
    json_by_num = {
        int(r["numero"]): r
        for r in json.loads(IN_JSON.read_text(encoding="utf-8"))
    }

    # Recopilar todos los QIDs candidatos en notas
    all_qids: list[str] = []
    qids_by_num: dict[int, list[str]] = {}
    for r in amb_rows:
        num = int(r["numero"])
        qs = list(dict.fromkeys(re.findall(r"\b(Q\d+)\b", r.get("notas") or "")))
        qids_by_num[num] = qs
        all_qids.extend(qs)

    unique_qids = list(dict.fromkeys(all_qids))
    print(f"1. Consultando wbgetentities para {len(unique_qids)} QIDs candidatos de las {len(amb_rows)} filas...")
    ent_map: dict[str, dict[str, Any]] = {}
    for i in range(0, len(unique_qids), 50):
        raw_ents = rescue.wb_get_entities(unique_qids[i : i + 50])
        for qid, raw in raw_ents.items():
            ent_map[qid] = rescue.parse_entity_details(raw)

    out_rows: list[dict[str, Any]] = []
    verdict_counts: Counter[str] = Counter()
    conflicts: list[dict[str, Any]] = []

    print("2. Leyendo artículos completos en Wikipedia (it/es) y analizando...")
    for idx, r in enumerate(amb_rows, start=1):
        num = int(r["numero"])
        jrec = json_by_num.get(num, {})
        qids = qids_by_num.get(num, [])

        chosen_qid = ""
        wiki_data = None
        qid_coords: tuple[float | None, float | None] = (None, None)

        # Evaluar QIDs candidatos que tengan sitelink it o es
        for q in qids:
            det = ent_map.get(q)
            if not det:
                continue
            for lang in ("it", "es"):
                title = det["wiki"].get(lang)
                if title:
                    w = fetch_wiki_full(lang, title)
                    if w:
                        chosen_qid = q
                        wiki_data = w
                        qid_coords = (det.get("lat"), det.get("lon"))
                        break
            if wiki_data:
                break

        # Fallback: búsqueda MediaWiki si no hubo QID con artículo
        if not wiki_data:
            sest = osm_sw.infer_sestiere(r) or "Venezia"
            q_str = f"{r['nombre_principal']} {sest} Venezia"
            for lang in ("it", "es"):
                t_found = mw_search(q_str, lang=lang)
                if t_found:
                    w = fetch_wiki_full(lang, t_found)
                    if w:
                        wiki_data = w
                        break

        if not wiki_data:
            verdict = "sin_articulo"
            out_rec = {
                "numero": num,
                "nombre_principal": r["nombre_principal"],
                "sestiere_normalizado": osm_sw.infer_sestiere(r) or r.get("sestiere_normalizado", ""),
                "numero_anagrafico": r.get("numero_anagrafico", ""),
                "qid_evaluado": chosen_qid,
                "idioma_wiki": "",
                "titulo_wiki": "",
                "url_wiki": "",
                "veredicto_texto": verdict,
                "senales_encontradas": "",
                "lat_wiki": "",
                "lon_wiki": "",
                "requiere_revision_humana": "si",
                "nota_corta": "Sin artículo en it/es Wikipedia para los candidatos",
            }
        else:
            analysis = analyze_article(r, jrec, wiki_data, qid_coords)
            verdict = analysis["veredicto_texto"]
            out_rec = {
                "numero": num,
                "nombre_principal": r["nombre_principal"],
                "sestiere_normalizado": osm_sw.infer_sestiere(r) or r.get("sestiere_normalizado", ""),
                "numero_anagrafico": r.get("numero_anagrafico", ""),
                "qid_evaluado": chosen_qid,
                "idioma_wiki": wiki_data["lang"],
                "titulo_wiki": wiki_data["title"],
                "url_wiki": wiki_data["url"],
                **analysis,
            }

        verdict_counts[verdict] += 1
        if verdict == "conflicto_sestiere_o_uso":
            conflicts.append(out_rec)
        out_rows.append(out_rec)

        if idx % 10 == 0 or idx == len(amb_rows):
            print(f"   Procesadas {idx}/{len(amb_rows)}...")

    fields = [
        "numero",
        "nombre_principal",
        "sestiere_normalizado",
        "numero_anagrafico",
        "qid_evaluado",
        "idioma_wiki",
        "titulo_wiki",
        "url_wiki",
        "veredicto_texto",
        "senales_encontradas",
        "lat_wiki",
        "lon_wiki",
        "requiere_revision_humana",
        "nota_corta",
    ]
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(out_rows)

    print("\n=== RESUMEN AUDITORIA WIKIPEDIA (35 AMBIGUOS) ===")
    print(f"Salida CSV: {OUT_CSV}")
    print(f"Caché artículos: {CACHE_DIR}")
    print("Conteo por veredicto_texto:")
    for k, v in verdict_counts.most_common():
        print(f"  - {k}: {v}")

    print(f"\n=== CASOS CONFLICTO_SESTIERE_O_USO ({len(conflicts)}) ===")
    for c in conflicts:
        print(
            f"  - #{c['numero']:02d} {c['nombre_principal']} ({c['sestiere_normalizado']}) | "
            f"QID={c['qid_evaluado']} '{c['titulo_wiki']}' -> {c['nota_corta']}"
        )


if __name__ == "__main__":
    main()
