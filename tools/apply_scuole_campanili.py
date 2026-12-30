"""Inserta las 11 scuole históricas y 6 campanili reales en `public.lugares`
(`capa = 'patrimonio'`, `subtipo = 'scuola' | 'campanile'`), enriquecidos con
Wikipedia trilingüe, notas históricas y Conoscere Venezia.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
import urllib.parse
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DRY_JSON = Path(r"C:\MiaVenice\Documentos\scuole_campanili_dryrun.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}

SKIP_NAMES = {
    "Gelateria al campanile",
    "Calle de la Scuola",
    "Calle Gritti o del Campanile",
    "Calle del Campanil o dei Preti",
    "Ramo de la Scuola",
    "Scuola di Fisica",
    "Scuola Internazionale di Grafica",
    "Scuola Grande confraternita di San Teodoro",
    "Scuola Grande San Marco",
}


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def norm(s: str) -> str:
    s = html.unescape(s or "")
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def core_tokens(s: str) -> set[str]:
    stop = {"scuola", "grande", "piccola", "campanile", "torre", "ex", "la", "di", "del", "della", "dei", "degli", "delle", "san", "santa", "sant", "santo", "venezia"}
    return {t for t in norm(s).split() if len(t) >= 3 and t not in stop}


def fetch_cv_cat(cat_id: int) -> list[dict]:
    posts: dict[str, dict] = {}
    page = 1
    while page <= 8:
        url = f"https://www.conoscerevenezia.it/?cat={cat_id}" + (f"&paged={page}" if page > 1 else "")
        r = requests.get(url, headers=HEADERS, timeout=20)
        if r.status_code != 200:
            break
        soup = BeautifulSoup(r.text, "html.parser")
        found = 0
        for a in soup.select("h2 a[href*='?p='], h3 a[href*='?p='], .entry-title a[href*='?p=']"):
            link = (a.get("href") or "").split("#")[0]
            title = html.unescape(a.get_text(" ", strip=True))
            if link and title and link not in posts:
                posts[link] = {"title": title, "url": link, "tokens": core_tokens(title), "norm": norm(title)}
                found += 1
        if found == 0 or not soup.select("a.next, .nav-previous a"):
            break
        page += 1
    return list(posts.values())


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


def resolve_wiki(nombre: str, wiki_tag: str | None, lat: float, lon: float) -> dict:
    lang = "it"
    title = None
    if wiki_tag and ":" in wiki_tag:
        lang, title = wiki_tag.split(":", 1)
    elif wiki_tag:
        title = wiki_tag

    if not title:
        ntoks = core_tokens(nombre)
        r = requests.get(
            "https://it.wikipedia.org/w/api.php",
            params={"action": "query", "list": "geosearch", "gscoord": f"{lat}|{lon}", "gsradius": 80, "gslimit": 5, "format": "json"},
            headers=HEADERS,
            timeout=15,
        ).json()
        for g in r.get("query", {}).get("geosearch", []):
            gtoks = core_tokens(g.get("title", ""))
            if ntoks and (ntoks == gtoks or ntoks.issubset(gtoks)):
                lang = "it"
                title = g["title"]
                break

    if not title:
        return {}

    r = requests.get(
        f"https://{lang}.wikipedia.org/w/api.php",
        params={"action": "query", "titles": title, "prop": "langlinks|pageprops", "lllang": "es|en|it", "ppprop": "wikibase_item", "format": "json"},
        headers=HEADERS,
        timeout=15,
    ).json()
    page = next(iter(r.get("query", {}).get("pages", {}).values()), {})
    qid = (page.get("pageprops") or {}).get("wikibase_item")
    lls = {ll["lang"]: ll["*"] for ll in page.get("langlinks", [])}
    lls[lang] = title

    out: dict = {}
    if qid:
        out["wikidata_qid"] = qid
    for l_code, col_wiki, col_nota in (
        ("it", "wikipedia_it", "notas_historicas_it"),
        ("es", "wikipedia_es", "notas_historicas"),
        ("en", "wikipedia_en", "notas_historicas_en"),
    ):
        t_val = lls.get(l_code)
        if t_val:
            out[col_wiki] = f"https://{l_code}.wikipedia.org/wiki/{urllib.parse.quote(t_val.replace(' ', '_'), safe='()\'')}"
            summary = fetch_wiki_summary(l_code, t_val)
            if summary:
                out[col_nota] = summary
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

    raw = json.loads(DRY_JSON.read_text(encoding="utf-8"))
    chosen = [c for c in raw if c["nombre"] not in SKIP_NAMES]
    print(f"Monumentos seleccionados: {len(chosen)}")

    cv_scuole = fetch_cv_cat(11)
    cv_camp = fetch_cv_cat(1929)

    insert_rows = []
    for c in chosen:
        la, lo = float(c["latitud"]), float(c["longitud"])
        wiki_data = resolve_wiki(c["nombre"], c.get("wikipedia_tag"), la, lo)

        fuentes = []
        if c.get("cv_url") and c.get("cv_title"):
            fuentes.append({"tipo": "conoscerevenezia", "titulo": c["cv_title"], "url": c["cv_url"]})
        else:
            pool = cv_camp if c["kind"] == "campanile" else cv_scuole
            ntoks = core_tokens(c["nombre"])
            for p in pool:
                if ntoks and ntoks.issubset(p["tokens"]):
                    fuentes.append({"tipo": "conoscerevenezia", "titulo": p["title"], "url": p["url"]})
                    break

        row = {
            "capa": "patrimonio",
            "subtipo": c["kind"],
            "nombre": c["nombre"],
            "latitud": la,
            "longitud": lo,
            "geom": f"SRID=4326;POINT({lo} {la})",
            "fuente": "OpenStreetMap (ODbL)",
            "wikidata_qid": wiki_data.get("wikidata_qid") or c.get("wikidata"),
            "fuentes_externas": fuentes if fuentes else None,
            "wikipedia_it": wiki_data.get("wikipedia_it"),
            "wikipedia_es": wiki_data.get("wikipedia_es"),
            "wikipedia_en": wiki_data.get("wikipedia_en"),
            "notas_historicas_it": wiki_data.get("notas_historicas_it"),
            "notas_historicas": wiki_data.get("notas_historicas"),
            "notas_historicas_en": wiki_data.get("notas_historicas_en"),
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
        params={"select": "id", "capa": "eq.patrimonio"},
        headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
        timeout=20,
    )
    print(f"Insertados: {len(inserted)} | Con Wikipedia: {sum(1 for r in inserted if r.get('wikipedia_it') or r.get('wikipedia_en'))} | Con ConoscereVenezia: {sum(1 for r in inserted if r.get('fuentes_externas'))}")
    print(f"Total patrimonio en Supabase: {vr.headers.get('Content-Range', '')}")


if __name__ == "__main__":
    main()
