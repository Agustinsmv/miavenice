"""Dry-run: cruza los lugares de `capa = 'patrimonio'` sin enlace a conoscerevenezia.it
con las categorías relevantes de conoscerevenezia.it (Chiese, Campanili, Scuole, Musei, Edifici pubblici, Palazzi).
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from pathlib import Path

import requests
from bs4 import BeautifulSoup

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\patrimonio_cv_dryrun.json")
CAT_IDS = [10, 1929, 11, 2777, 1712, 9]
HEADERS = {"User-Agent": "MiaVeniceBot/1.0"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\b(chiesa di|chiesa|scuola grande di|scuola di|scuola|campanile di|campanile|museo di|museo|palazzo|ex|sant'|santa|san|dei|delle|della|del|di|in|a)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_full(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_cv_posts() -> list[dict]:
    posts: dict[str, dict] = {}
    for cat in CAT_IDS:
        page = 1
        while page <= 12:
            url = f"https://www.conoscerevenezia.it/?cat={cat}" + (f"&paged={page}" if page > 1 else "")
            r = requests.get(url, headers=HEADERS, timeout=20)
            if r.status_code != 200:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            found_on_page = 0
            for a in soup.select("h2 a[href*='?p='], h3 a[href*='?p='], .entry-title a[href*='?p=']"):
                href = (a.get("href") or "").split("#")[0]
                title = a.get_text(" ", strip=True)
                if href and title and href not in posts:
                    posts[href] = {"title": title, "url": href, "cat": cat, "norm": norm(title), "norm_full": norm_full(title)}
                    found_on_page += 1
            if found_on_page == 0 or not soup.select("a.next, .nav-previous a"):
                break
            page += 1
    return list(posts.values())


def main() -> None:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    req = urllib.request.Request(
        f"{url}/rest/v1/lugares?capa=eq.patrimonio&select=id,nombre,subtipo,fuentes_externas&order=id.asc&limit=1000",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
    )
    rows = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))

    cv_posts = fetch_cv_posts()
    print(f"Articulos recogidos de ConoscereVenezia (cats {CAT_IDS}): {len(cv_posts)}")

    matches = []
    for r in rows:
        fuentes = r.get("fuentes_externas")
        if isinstance(fuentes, list) and any(isinstance(f, dict) and f.get("tipo") == "conoscerevenezia" for f in fuentes):
            continue
        nf = norm_full(r.get("nombre") or "")
        ns = norm(r.get("nombre") or "")
        if not ns or len(ns) < 4:
            continue

        best = None
        best_score = 0
        for p in cv_posts:
            if not p["norm"] or len(p["norm"]) < 4:
                continue
            score = 0
            if nf == p["norm_full"]:
                score = 100
            elif ns == p["norm"]:
                score = 85
            elif len(ns) >= 6 and (ns in p["norm"] or p["norm"] in ns):
                score = 60
            if score > best_score:
                best_score = score
                best = p
        if best and best_score >= 60:
            matches.append({
                "id": r["id"],
                "nombre": r["nombre"],
                "subtipo": r.get("subtipo"),
                "cv_title": best["title"],
                "cv_url": best["url"],
                "score": best_score,
            })

    OUT_JSON.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Patrimonio evaluado: {len(rows)} | Matches nuevos ConoscereVenezia (score>=60): {len(matches)}")
    for m in matches[:10]:
        print(f"  #{m['id']} {m['nombre']} -> {m['cv_title']} ({m['cv_url']}) [score={m['score']}]")


if __name__ == "__main__":
    main()
