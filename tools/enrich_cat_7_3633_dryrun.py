"""Cruza las categorías WP ?cat=7 (Ponti) y ?cat=3633 (Campi) de ConoscereVenezia
con los puentes y campi de public.lugares que aún no tienen `fuentes_externas`.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
import urllib.request
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\campi_puentes_cat_dryrun.json")


def norm(s: str) -> str:
    s = html.unescape(s or "")
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_wp_category(cat_id: int) -> list[dict]:
    headers = {"User-Agent": "MiaVeniceResearch/1.0"}
    posts: list[dict] = []
    page = 1
    while True:
        r = requests.get(
            "https://www.conoscerevenezia.it/index.php",
            params={
                "rest_route": "/wp/v2/posts",
                "categories": cat_id,
                "per_page": 100,
                "page": page,
                "_fields": "id,link,title",
            },
            headers=headers,
            timeout=25,
        )
        if r.status_code == 400:
            break
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        for p in batch:
            raw_title = html.unescape((p.get("title") or {}).get("rendered") or "").strip()
            posts.append({
                "wp_id": p["id"],
                "title": raw_title,
                "url": f"https://www.conoscerevenezia.it/?p={p['id']}",
                "link_full": p.get("link", ""),
            })
        total_pages = int(r.headers.get("X-WP-TotalPages", "1"))
        if page >= total_pages:
            break
        page += 1
    return posts


def load_lugares_capa(capa: str) -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.{capa}&select=id,nombre,sestiere_oficial,fuentes_externas&order=id.asc&limit=1000&offset={offset}",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
            rows.extend(batch)
            if len(batch) < 1000:
                break
            offset += 1000
    return rows


def match_missing(rows: list[dict], wp_posts: list[dict], prefix_strip: str) -> tuple[list[dict], int]:
    missing = [r for r in rows if not r.get("fuentes_externas")]
    # Indexar posts por título normalizado completo y también por título antes de coma/guión
    by_norm: dict[str, list[dict]] = {}
    for p in wp_posts:
        # Ej: "Campo San Polo, nel Sestiere di San Polo" -> "Campo San Polo"
        short_t = re.split(r"\s*,\s*nel\s+Sestiere|\s*,\s*a\s+|\s+-\s+", p["title"], flags=re.I)[0].strip()
        for key in {norm(p["title"]), norm(short_t)}:
            if key:
                by_norm.setdefault(key, []).append(p)

    found: list[dict] = []
    for r in missing:
        n_full = norm(r["nombre"])
        cands = by_norm.get(n_full, [])
        if not cands:
            # Probar variantes ortográficas comunes
            alt = n_full.replace("de la ", "della ").replace("de le ", "delle ").replace("de l ", "dell ").replace("gheto", "ghetto")
            cands = by_norm.get(alt, [])
        if len(cands) == 1:
            p = cands[0]
            found.append({
                "id": r["id"],
                "nombre": r["nombre"],
                "sestiere_oficial": r["sestiere_oficial"],
                "fuentes_externas": [
                    {
                        "tipo": "conoscerevenezia",
                        "idioma": "it",
                        "titulo": p["title"],
                        "url": p["url"],
                    }
                ],
            })
        elif len(cands) > 1:
            # Desambiguar por sestiere en el título si aparece
            sest_norm = norm(r.get("sestiere_oficial") or "")
            sest_hits = [p for p in cands if sest_norm and sest_norm in norm(p["title"])]
            if len(sest_hits) == 1:
                p = sest_hits[0]
                found.append({
                    "id": r["id"],
                    "nombre": r["nombre"],
                    "sestiere_oficial": r["sestiere_oficial"],
                    "fuentes_externas": [
                        {
                            "tipo": "conoscerevenezia",
                            "idioma": "it",
                            "titulo": p["title"],
                            "url": p["url"],
                        }
                    ],
                })
    return found, len(missing)


def main() -> None:
    posts_ponti = fetch_wp_category(7)
    posts_campi = fetch_wp_category(3633)

    puentes = load_lugares_capa("puentes")
    campi = load_lugares_capa("campi")

    new_puentes, miss_p = match_missing(puentes, posts_ponti, "ponte")
    new_campi, miss_c = match_missing(campi, posts_campi, "campo")

    OUT_JSON.write_text(
        json.dumps({"puentes_nuevos": new_puentes, "campi_nuevos": new_campi}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"WP cat=7 (Ponti): {len(posts_ponti)} posts | Puentes sin fuente: {miss_p} | Nuevos matches: {len(new_puentes)}")
    for x in new_puentes[:5]:
        print("  PUENTE:", x["id"], x["nombre"], "->", x["fuentes_externas"][0]["url"])

    print(f"WP cat=3633 (Campi): {len(posts_campi)} posts | Campi sin fuente: {miss_c} | Nuevos matches: {len(new_campi)}")
    for x in new_campi[:8]:
        print("  CAMPO:", x["id"], x["nombre"], "->", x["fuentes_externas"][0]["url"])


if __name__ == "__main__":
    main()
