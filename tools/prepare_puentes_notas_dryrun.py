"""Fase 5 (dry-run): obtiene resúmenes breves desde MediaWiki API (it/es/en)
para los 14 puentes verificados con artículo de Wikipedia.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import unquote

import requests

FASE2_JSON = Path(r"C:\MiaVenice\Documentos\puentes_fase2_wikipedia_dryrun.json")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\puentes_fase5_notas_dryrun.json")


def trim_sentences(text: str, max_sentences: int = 2, max_chars: int = 420) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", clean)
    chosen = " ".join(parts[:max_sentences]).strip()
    if len(chosen) > max_chars:
        chosen = chosen[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return chosen


def extract_title(wiki_url: str | None, expected_lang: str) -> str | None:
    if not wiki_url:
        return None
    m = re.match(rf"https?://{expected_lang}\.wikipedia\.org/wiki/(.+)", wiki_url)
    if not m:
        return None
    return unquote(m.group(1)).replace("_", " ")


def fetch_batch_extracts(lang: str, titles: list[str]) -> dict[str, str]:
    clean_titles = list(dict.fromkeys([t for t in titles if t]))
    if not clean_titles:
        return {}
    headers = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}
    out: dict[str, str] = {}
    for i in range(0, len(clean_titles), 15):
        batch = clean_titles[i : i + 15]
        resp = requests.get(
            f"https://{lang}.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": "|".join(batch),
                "prop": "extracts",
                "exintro": 1,
                "exlimit": 20,
                "explaintext": 1,
                "redirects": 1,
                "format": "json",
            },
            headers=headers,
            timeout=20,
        )
        if resp.status_code != 200 or not resp.text.strip():
            continue
        q = resp.json().get("query", {})
        norm_map = {x["from"]: x["to"] for x in q.get("normalized", [])}
        redir_map = {x["from"]: x["to"] for x in q.get("redirects", [])}
        pages = {p["title"]: p.get("extract", "") for p in q.get("pages", {}).values() if "missing" not in p}
        for orig in batch:
            t1 = norm_map.get(orig, orig)
            t2 = redir_map.get(t1, t1)
            if t2 in pages:
                out[orig] = trim_sentences(pages[t2])
    return out


def main() -> None:
    rows = json.loads(FASE2_JSON.read_text(encoding="utf-8"))
    verified = [
        r for r in rows
        if (r["confianza"] == "high" and r["dist_m"] is not None) or r["id"] == 12934
    ]

    it_titles = [extract_title(r.get("wikipedia_it"), "it") for r in verified]
    es_titles = [extract_title(r.get("wikipedia_es"), "es") for r in verified]
    en_titles = [extract_title(r.get("wikipedia_en"), "en") for r in verified]

    it_map = fetch_batch_extracts("it", [t for t in it_titles if t])
    es_map = fetch_batch_extracts("es", [t for t in es_titles if t])
    en_map = fetch_batch_extracts("en", [t for t in en_titles if t])

    draft: list[dict] = []
    for r, t_it, t_es, t_en in zip(verified, it_titles, es_titles, en_titles):
        draft.append({
            "id": r["id"],
            "nombre": r["nombre"],
            "sestiere_oficial": r["sestiere_oficial"],
            "wikidata_qid": r["wikidata_qid"],
            "notas_historicas_it": it_map.get(t_it) or None,
            "notas_historicas": es_map.get(t_es) or None,
            "notas_historicas_en": en_map.get(t_en) or None,
        })

    OUT_JSON.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Total puentes evaluados: {len(draft)}")
    print("Con resumen IT:", sum(1 for x in draft if x["notas_historicas_it"]))
    print("Con resumen ES directo:", sum(1 for x in draft if x["notas_historicas"]))
    print("Con resumen EN directo:", sum(1 for x in draft if x["notas_historicas_en"]))
    for x in draft[:3]:
        print(f"\n--- #{x['id']} {x['nombre']} ---")
        print("  IT:", (x["notas_historicas_it"] or "")[:140])
        print("  ES:", (x["notas_historicas"] or "-")[:140])
        print("  EN:", (x["notas_historicas_en"] or "-")[:140])


if __name__ == "__main__":
    main()
