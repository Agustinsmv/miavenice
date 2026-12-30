"""Genera tassini_fuentes_externas.json desde caché/CSV locales y valida el GeoJSON."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from urllib.parse import unquote

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
GEOJSON_PATH = DOCS_DIR / "tassini_palacios_capa.geojson"
NO_GEO_PATH = DOCS_DIR / "tassini_palacios_no_geolocalizados.json"
CSV_GEO_PATH = DOCS_DIR / "tassini_palacios_geo_candidatos.csv"
CSV_WIKI_REV_PATH = DOCS_DIR / "tassini_ambiguos_wikipedia_revision.csv"
CACHE_DIR = DOCS_DIR / "wikipedia_ambiguos_cache"
OUT_PATH = DOCS_DIR / "tassini_fuentes_externas.json"


def short_extract(text: str, max_len: int = 240) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) <= max_len:
        return clean
    cut = clean[:max_len].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "…"


def extract_urls_balanced(text: str) -> list[str]:
    urls: list[str] = []
    for m in re.finditer(r"https?://[^\s<>]+", text or ""):
        u = m.group(0).rstrip(".,;:")
        # Si termina en ')' pero hay más ')' que '(' en la URL, recortar el ')' externo
        while u.endswith(")") and u.count(")") > u.count("("):
            u = u[:-1]
        urls.append(u)
    return urls


def classify_url(url: str, fallback_title: str = "") -> tuple[str, str, str]:
    low = url.lower()
    if "wikipedia.org/wiki/" in low:
        m = re.search(r"https?://([a-z]{2})\.wikipedia\.org/wiki/(.+)", url, re.I)
        lang = m.group(1).lower() if m else "it"
        title = unquote(m.group(2)).replace("_", " ") if m else fallback_title
        return "wikipedia", lang, title
    if "conoscerevenezia.it" in low:
        return "conoscerevenezia", "it", fallback_title or "Conoscere Venezia"
    if "venice.jc-r.net" in low:
        return "otra", "en", fallback_title or "Venice Architecture (J.-Ch. Rößler)"
    if "labiennale.org" in low:
        lang = "en" if "/en/" in low else "it"
        return "otra", lang, fallback_title or "La Biennale di Venezia"
    return "otra", "it", fallback_title or "Fuente externa"


def main() -> None:
    geojson = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    no_geo = json.loads(NO_GEO_PATH.read_text(encoding="utf-8"))

    # Validar GeoJSON intacto
    features = geojson.get("features", [])
    assert len(features) == 92, f"Esperado 92 features, hay {len(features)}"
    geo_nums = {f["properties"]["numero"] for f in features}
    assert 47 not in geo_nums and 76 not in geo_nums, "#47 o #76 no deben estar en el GeoJSON"
    for f in features:
        p = f["properties"]
        assert p.get("descripcion_es") and p.get("descripcion_en") and p.get("descripcion_it"), (
            f"Falta descripción trilingüe en #{p.get('numero')}"
        )

    assert len(no_geo) == 2, f"Esperado 2 en no_geolocalizados, hay {len(no_geo)}"

    # Cargar caché local de Wikipedia por URL y por título normalizado
    cache_by_url: dict[str, dict] = {}
    cache_by_lang_title: dict[tuple[str, str], dict] = {}
    if CACHE_DIR.exists():
        for p in CACHE_DIR.glob("*.json"):
            data = json.loads(p.read_text(encoding="utf-8"))
            u = (data.get("url") or "").strip()
            if u:
                cache_by_url[u] = data
            key = ((data.get("lang") or "").lower(), (data.get("title") or "").strip().lower())
            if key[0] and key[1]:
                cache_by_lang_title[key] = data

    # Cargar revisión Wikipedia por (numero, qid)
    rev_by_num_qid: dict[tuple[int, str], list[dict]] = {}
    if CSV_WIKI_REV_PATH.exists():
        with open(CSV_WIKI_REV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                num = int(r["numero"])
                qid = (r.get("qid_evaluado") or "").strip()
                if qid and (r.get("url_wiki") or "").strip():
                    rev_by_num_qid.setdefault((num, qid), []).append(r)

    # Cargar notas de geo_candidatos
    geo_csv_by_num: dict[int, dict] = {}
    with open(CSV_GEO_PATH, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            geo_csv_by_num[int(r["numero"])] = r

    # Índice maestro de los 94 palacios (ordenado por numero)
    all_records: list[tuple[int, dict]] = []
    for f in features:
        p = f["properties"]
        all_records.append((int(p["numero"]), {
            "wikidata_qid": (p.get("wikidata_qid") or "").strip() or None,
            "nombre_it": p.get("nombre_it") or "",
        }))
    for item in no_geo:
        all_records.append((int(item["numero"]), {
            "wikidata_qid": None,
            "nombre_it": item.get("nombre_it") or "",
        }))
    all_records.sort(key=lambda x: x[0])

    out: dict[str, dict] = {}
    with_sources = 0
    without_sources = 0

    for num, meta in all_records:
        qid = meta["wikidata_qid"]
        fuentes: list[dict] = []
        seen_urls: set[str] = set()

        # 1) Fuentes desde tassini_ambiguos_wikipedia_revision.csv (solo si coincide QID verificado)
        if qid and (num, qid) in rev_by_num_qid:
            for r in rev_by_num_qid[(num, qid)]:
                u = r["url_wiki"].strip()
                if u in seen_urls:
                    continue
                seen_urls.add(u)
                lang = (r.get("idioma_wiki") or "it").strip().lower()
                title = (r.get("titulo_wiki") or meta["nombre_it"]).strip()
                cached = cache_by_url.get(u) or cache_by_lang_title.get((lang, title.lower()))
                extracto = short_extract(cached.get("extract", "")) if cached else (r.get("nota_corta") or "").strip()
                fuentes.append({
                    "tipo": "wikipedia",
                    "idioma": lang,
                    "titulo": title,
                    "url": u,
                    "extracto_corto": extracto,
                })

        # 2) Fuentes explícitas validadas manualmente en geo_candidatos.csv (notas)
        csv_row = geo_csv_by_num.get(num, {})
        for u in extract_urls_balanced(csv_row.get("notas", "")):
            if u in seen_urls:
                continue
            seen_urls.add(u)
            tipo, lang, title = classify_url(u, meta["nombre_it"])
            cached = cache_by_url.get(u) or cache_by_lang_title.get((lang, title.lower()))
            extracto = short_extract(cached.get("extract", "")) if cached else ""
            fuentes.append({
                "tipo": tipo,
                "idioma": lang,
                "titulo": title,
                "url": u,
                "extracto_corto": extracto,
            })

        if fuentes:
            with_sources += 1
        else:
            without_sources += 1

        out[str(num)] = {
            "wikidata_qid": qid,
            "fuentes": fuentes,
        }

    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    geojson_bytes = GEOJSON_PATH.stat().st_size
    fuentes_bytes = OUT_PATH.stat().st_size
    print(f"Validación GeoJSON: {len(features)} features (#47/#76 fuera: OK, descripciones trilingües: OK)")
    print(f"Tamaño {GEOJSON_PATH.name}: {geojson_bytes:,} bytes ({geojson_bytes / 1024:.1f} KB)")
    print(f"Tamaño {OUT_PATH.name}: {fuentes_bytes:,} bytes ({fuentes_bytes / 1024:.1f} KB)")
    print(f"Total palacios indexados: {len(out)}")
    print(f"Con al menos 1 fuente externa: {with_sources}")
    print(f"Sin fuente externa (fuentes: []): {without_sources}")


if __name__ == "__main__":
    main()
