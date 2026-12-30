"""Dry-run Fase 1 para `capa = 'patrimonio'`:
1. Obtiene todos los artículos de conoscerevenezia.it en categorías relevantes
   (Chiese=10, Campanili=1929, Scuole=11, Musei=2777, Edifici pubblici=1712, Palazzi=9)
   vía WP REST API (o fallback HTML).
2. Cruza con precisión (sin falsos positivos por palabras sueltas) contra los lugares de
   `capa = 'patrimonio'` que aún no tienen `conoscerevenezia` en `fuentes_externas`.
"""

from __future__ import annotations

import html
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

STOPWORDS = {
    "chiesa", "basilica", "cattedrale", "duomo", "oratorio", "cappella", "santuario",
    "scuola", "grande", "piccola", "campanile", "museo", "galleria", "palazzo",
    "fondazione", "istituto", "ex", "di", "del", "della", "dei", "degli", "delle",
    "da", "in", "a", "al", "alla", "ai", "alle", "e", "san", "sant", "santa", "santi",
    "venezia", "mestre", "murano", "burano", "torcello", "lido",
}


def clean_text(s: str) -> str:
    s = html.unescape(s or "")
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def core_tokens(s: str) -> list[str]:
    return [t for t in clean_text(s).split() if len(t) >= 3 and t not in STOPWORDS]


def strip_generic_prefix(s: str) -> str:
    t = clean_text(s)
    t = re.sub(r"^(chiesa|basilica|scuola grande|scuola|campanile|museo|palazzo|ex chiesa)\s+(di|dei|delle|della|del|degli|in|a)?\s*", "", t)
    return t.strip()


def fetch_wp_posts() -> list[dict]:
    posts: dict[str, dict] = {}
    for cat in CAT_IDS:
        page = 1
        while page <= 15:
            url = f"https://www.conoscerevenezia.it/?cat={cat}" + (f"&paged={page}" if page > 1 else "")
            r = requests.get(url, headers=HEADERS, timeout=20)
            if r.status_code != 200:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            found = 0
            for a in soup.select("h2 a[href*='?p='], h3 a[href*='?p='], .entry-title a[href*='?p=']"):
                link = (a.get("href") or "").split("#")[0]
                title = html.unescape(a.get_text(" ", strip=True))
                if link and title and link not in posts:
                    posts[link] = {
                        "title": title,
                        "url": link,
                        "cat": cat,
                        "clean": clean_text(title),
                        "stripped": strip_generic_prefix(title),
                        "tokens": set(core_tokens(title)),
                    }
                    found += 1
            if found == 0 or not soup.select("a.next, .nav-previous a"):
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

    posts = fetch_wp_posts()
    print(f"Articulos WP REST API (cats {CAT_IDS}): {len(posts)}")

    matches = []
    for r in rows:
        fuentes = r.get("fuentes_externas")
        if isinstance(fuentes, list) and any(isinstance(f, dict) and f.get("tipo") == "conoscerevenezia" for f in fuentes):
            continue
        nombre = r.get("nombre") or ""
        nc = clean_text(nombre)
        ns = strip_generic_prefix(nombre)
        ntoks = set(core_tokens(nombre))
        if not ntoks:
            continue

        best = None
        best_score = 0
        for p in posts:
            # Evitar cruzar articulos de detalles internos ("Crocifisso", "Monumento funebre", "Tetrarchi")
            if any(w in p["clean"] for w in ("monumento funebre", "crocifisso", "tetrarchi", "pala d", "dipinto", "affresco", "mappa delle")):
                continue
            score = 0
            if nc == p["clean"]:
                score = 100
            elif ns and ns == p["stripped"] and len(ns) >= 5:
                score = 95
            elif ntoks and ntoks == p["tokens"]:
                score = 90
            elif ntoks and ntoks.issubset(p["tokens"]) and len(ntoks) >= 2:
                score = 80
            elif ns and len(ns) >= 8 and (p["clean"].startswith(nc) or p["stripped"].startswith(ns)):
                score = 75
            if score > best_score:
                best_score = score
                best = p

        if best and best_score >= 75:
            matches.append({
                "id": r["id"],
                "nombre": nombre,
                "subtipo": r.get("subtipo"),
                "cv_title": best["title"],
                "cv_url": best["url"],
                "score": best_score,
            })

    OUT_JSON.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Patrimonio total: {len(rows)} | Nuevos matches seguros ConoscereVenezia (score>=75): {len(matches)}")
    for m in matches[:20]:
        print(f"  #{m['id']} {m['nombre']} -> {m['cv_title']} ({m['cv_url']}) [{m['score']}]")


if __name__ == "__main__":
    main()
