"""Inserta los 16 relojes públicos de Venecia (15 OSM + Torre dell'Orologio de San Marco)
en `public.lugares` con `capa = 'relojes'`.
"""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\relojes_dryrun.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}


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


def resolve_torre_wiki() -> dict:
    it_title = "Torre dell'Orologio (Venezia)"
    r = requests.get(
        "https://it.wikipedia.org/w/api.php",
        params={"action": "query", "titles": it_title, "prop": "langlinks|pageprops", "lllang": "es|en", "ppprop": "wikibase_item", "format": "json"},
        headers=HEADERS,
        timeout=15,
    ).json()
    page = next(iter(r.get("query", {}).get("pages", {}).values()), {})
    qid = (page.get("pageprops") or {}).get("wikibase_item")
    lls = {ll["lang"]: ll["*"] for ll in page.get("langlinks", [])}
    lls["it"] = it_title

    out: dict = {"wikidata_qid": qid}
    for l_code, col_wiki, col_nota in (
        ("it", "wikipedia_it", "notas_historicas_it"),
        ("es", "wikipedia_es", "notas_historicas"),
        ("en", "wikipedia_en", "notas_historicas_en"),
    ):
        t_val = lls.get(l_code)
        if t_val:
            out[col_wiki] = f"https://{l_code}.wikipedia.org/wiki/{urllib.parse.quote(t_val.replace(' ', '_'), safe='()\'')}"
            out[col_nota] = fetch_wiki_summary(l_code, t_val)
        else:
            out[col_wiki] = None
            out[col_nota] = None
    return out


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    items = json.loads(DRY_JSON.read_text(encoding="utf-8"))
    torre_wiki = resolve_torre_wiki()

    insert_rows = []
    for c in items:
        is_torre = c["osm_id"] == "san_marco_torre_orologio"
        cv_url = c.get("cv_url")
        cv_title = c.get("cv_title")
        # Descartar el falso positivo de ?p=9837 en Santi Giovanni e Paolo / Elemosinario
        if cv_url and "9837" in cv_url:
            cv_url = None
            cv_title = None

        fuentes = [{"tipo": "conoscerevenezia", "titulo": cv_title, "url": cv_url}] if cv_url and cv_title else None

        row = {
            "capa": "relojes",
            "subtipo": "Reloj histórico" if is_torre else "Reloj público",
            "nombre": c["nombre"],
            "sestiere_oficial": c.get("sestiere_oficial"),
            "latitud": float(c["latitud"]),
            "longitud": float(c["longitud"]),
            "geom": f"SRID=4326;POINT({c['longitud']} {c['latitud']})",
            "fuente": "OpenStreetMap (ODbL)",
            "fuentes_externas": fuentes,
            "wikidata_qid": torre_wiki.get("wikidata_qid") if is_torre else None,
            "wikipedia_it": torre_wiki.get("wikipedia_it") if is_torre else None,
            "wikipedia_es": torre_wiki.get("wikipedia_es") if is_torre else None,
            "wikipedia_en": torre_wiki.get("wikipedia_en") if is_torre else None,
            "notas_historicas_it": torre_wiki.get("notas_historicas_it") if is_torre else c.get("detalle"),
            "notas_historicas": torre_wiki.get("notas_historicas") if is_torre else c.get("detalle"),
            "notas_historicas_en": torre_wiki.get("notas_historicas_en") if is_torre else None,
        }
        insert_rows.append(row)

    resp = requests.post(
        f"{url}/rest/v1/lugares",
        headers={**headers, "Prefer": "return=representation"},
        json=insert_rows,
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"{resp.status_code}: {resp.text}")
    inserted = resp.json()

    vr = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "id", "capa": "eq.relojes"},
        headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
        timeout=20,
    )
    print(f"Insertados: {len(inserted)} | Total relojes en Supabase: {vr.headers.get('Content-Range', '')}")


if __name__ == "__main__":
    main()
