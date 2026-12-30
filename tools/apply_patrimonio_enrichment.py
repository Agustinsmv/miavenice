"""Aplica en `public.lugares` (capa = 'patrimonio'):
1. Los 17 artículos limpios de Wikipedia (resolviendo langlinks es/en, wikidata_qid y extractos notas_historicas).
2. Los 8 enlaces limpios de conoscerevenezia.it en `fuentes_externas` (preservando fotos previas).
"""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import requests

WIKI_JSON = Path(r"C:\MiaVenice\Documentos\patrimonio_wikipedia_dryrun.json")
CV_JSON = Path(r"C:\MiaVenice\Documentos\patrimonio_cv_dryrun.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}

SKIP_WIKI_IDS = {9504}  # Museo di Torcello -> Torcello (isla)
CLEAN_CV_IDS = {9440, 9493, 9513, 9514, 9544, 9547, 9551, 12026}


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def fetch_wiki_summary(lang: str, title: str) -> str | None:
    if not title:
        return None
    slug = urllib.parse.quote(title.replace(" ", "_"), safe="()'")
    try:
        r = requests.get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{slug}", headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return None
        ext = (r.json().get("extract") or "").strip()
        if len(ext) > 420:
            ext = ext[:417].rsplit(" ", 1)[0] + "…"
        return ext or None
    except Exception:
        return None


def resolve_wiki_details(it_title: str) -> dict:
    r = requests.get(
        "https://it.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "titles": it_title,
            "prop": "langlinks|pageprops",
            "lllang": "es|en",
            "ppprop": "wikibase_item",
            "format": "json",
        },
        headers=HEADERS,
        timeout=15,
    ).json()
    pages = r.get("query", {}).get("pages", {})
    page = next(iter(pages.values()), {})
    qid = (page.get("pageprops") or {}).get("wikibase_item")
    lls = {ll["lang"]: ll["*"] for ll in page.get("langlinks", [])}
    es_title = lls.get("es")
    en_title = lls.get("en")

    return {
        "wikipedia_it": f"https://it.wikipedia.org/wiki/{urllib.parse.quote(it_title.replace(' ', '_'), safe='()\'')}",
        "wikipedia_es": f"https://es.wikipedia.org/wiki/{urllib.parse.quote(es_title.replace(' ', '_'), safe='()\'')}" if es_title else None,
        "wikipedia_en": f"https://en.wikipedia.org/wiki/{urllib.parse.quote(en_title.replace(' ', '_'), safe='()\'')}" if en_title else None,
        "wikidata_qid": qid,
        "notas_historicas_it": fetch_wiki_summary("it", it_title),
        "notas_historicas": fetch_wiki_summary("es", es_title) if es_title else None,
        "notas_historicas_en": fetch_wiki_summary("en", en_title) if en_title else None,
    }


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    wiki_items = [x for x in json.loads(WIKI_JSON.read_text(encoding="utf-8")) if x["id"] not in SKIP_WIKI_IDS]
    cv_items = [x for x in json.loads(CV_JSON.read_text(encoding="utf-8")) if x["id"] in CLEAN_CV_IDS]

    all_ids = sorted({str(x["id"]) for x in wiki_items} | {str(x["id"]) for x in cv_items})
    cur_resp = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "id,notas_historicas,notas_historicas_en,notas_historicas_it,wikidata_qid,fuentes_externas", "id": f"in.({','.join(all_ids)})"},
        headers=headers,
        timeout=20,
    )
    cur_resp.raise_for_status()
    cur_by_id = {row["id"]: row for row in cur_resp.json()}

    wiki_updated = 0
    for w in wiki_items:
        rid = w["id"]
        cur = cur_by_id.get(rid, {})
        det = resolve_wiki_details(w["wiki_it_title"])
        patch = {"wikipedia_it": det["wikipedia_it"]}
        if det["wikipedia_es"]:
            patch["wikipedia_es"] = det["wikipedia_es"]
        if det["wikipedia_en"]:
            patch["wikipedia_en"] = det["wikipedia_en"]
        if det["wikidata_qid"] and not cur.get("wikidata_qid"):
            patch["wikidata_qid"] = det["wikidata_qid"]
        if det["notas_historicas_it"] and not cur.get("notas_historicas_it"):
            patch["notas_historicas_it"] = det["notas_historicas_it"]
        if det["notas_historicas"] and not cur.get("notas_historicas"):
            patch["notas_historicas"] = det["notas_historicas"]
        if det["notas_historicas_en"] and not cur.get("notas_historicas_en"):
            patch["notas_historicas_en"] = det["notas_historicas_en"]

        pr = requests.patch(
            f"{url}/rest/v1/lugares",
            params={"id": f"eq.{rid}"},
            headers={**headers, "Prefer": "return=minimal"},
            json=patch,
            timeout=20,
        )
        pr.raise_for_status()
        wiki_updated += 1

    cv_updated = 0
    for c in cv_items:
        rid = c["id"]
        cur = cur_by_id.get(rid, {})
        cur_f = cur.get("fuentes_externas")
        cur_list = list(cur_f) if isinstance(cur_f, list) else []
        cleaned = [f for f in cur_list if isinstance(f, dict) and f.get("tipo") != "conoscerevenezia"]
        cleaned.append({
            "tipo": "conoscerevenezia",
            "titulo": c["cv_title"],
            "url": c["cv_url"],
        })
        pr = requests.patch(
            f"{url}/rest/v1/lugares",
            params={"id": f"eq.{rid}"},
            headers={**headers, "Prefer": "return=minimal"},
            json={"fuentes_externas": cleaned},
            timeout=20,
        )
        pr.raise_for_status()
        cv_updated += 1

    # Verificación en Supabase
    vr_w = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "id", "capa": "eq.patrimonio", "or": "(wikipedia_it.not.is.null,wikipedia_es.not.is.null,wikipedia_en.not.is.null)"},
        headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
        timeout=20,
    )
    vr_cv = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "id", "capa": "eq.patrimonio", "fuentes_externas": 'cs.[{"tipo":"conoscerevenezia"}]'},
        headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
        timeout=20,
    )
    print(f"Wikipedia actualizadas: {wiki_updated} | ConoscereVenezia actualizados: {cv_updated}")
    print(f"Patrimonio con Wikipedia ahora: {vr_w.headers.get('Content-Range', '')}")
    print(f"Patrimonio con ConoscereVenezia ahora: {vr_cv.headers.get('Content-Range', '')}")


if __name__ == "__main__":
    main()
