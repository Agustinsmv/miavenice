"""Dry-run para los 220 lugares actuales de `capa = 'patrimonio'`:
1. Busca los listados completos de Chiese y Palazzi en conoscerevenezia.it (incluyendo
   las páginas índice/mapa dentro de ?cat=10 y ?cat=9) y cruza enlaces nuevos sin falsos positivos.
2. Propone una unificación limpia y homogénea de `subtipo` para los 220 registros.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

import requests
from bs4 import BeautifulSoup

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\patrimonio_full_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0"}

STOPWORDS = {
    "chiesa", "basilica", "cattedrale", "duomo", "oratorio", "cappella", "santuario",
    "museo", "galleria", "palazzo", "ca", "fondazione", "istituto", "ex",
    "di", "del", "della", "dei", "degli", "delle", "da", "in", "a", "al", "alla", "ai", "alle", "e",
    "san", "sant", "santa", "santi", "ss", "venezia", "mestre", "murano", "burano", "torcello", "lido",
}

DETAIL_SKIP = (
    "monumento funebre", "crocifisso", "tetrarchi", "pala d", "dipinto",
    "affresco", "mappa delle", "bassorilievo", "capitelo", "vera da pozzo",
    "campanile", "andata del doge", "insegne della",
)


def clean_text(s: str) -> str:
    s = html.unescape(s or "")
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def core_tokens(s: str) -> set[str]:
    return {t for t in clean_text(s).split() if len(t) >= 3 and t not in STOPWORDS}


def strip_prefix(s: str) -> str:
    t = clean_text(s)
    t = re.sub(r"^(chiesa|basilica|ex chiesa|palazzo|museo|galleria|oratorio|cappella)\s+(di|dei|delle|della|del|degli|in|a)?\s*", "", t)
    return t.strip()


def collect_cv_links() -> dict[str, dict]:
    posts: dict[str, dict] = {}
    # 1. Categorías Chiese (10), Palazzi (9), Musei (2777), Edifici pubblici (1712)
    index_pages = []
    for cat in (10, 9, 2777, 1712):
        for page in range(1, 15):
            url = f"https://www.conoscerevenezia.it/?cat={cat}" + (f"&paged={page}" if page > 1 else "")
            r = requests.get(url, headers=HEADERS, timeout=20)
            if r.status_code != 200:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            found = 0
            for a in soup.select("h2 a[href*='?p='], h3 a[href*='?p='], .entry-title a[href*='?p=']"):
                href = (a.get("href") or "").split("#")[0]
                title = html.unescape(a.get_text(" ", strip=True))
                if not href or not title:
                    continue
                found += 1
                if "mappa" in title.lower() or "elenco" in title.lower() or "chiese di venezia" in title.lower() or "palazzi" in title.lower():
                    index_pages.append(href)
                if href not in posts:
                    posts[href] = {"title": title, "url": href, "clean": clean_text(title), "stripped": strip_prefix(title), "tokens": core_tokens(title)}
            if found == 0 or not soup.select("a.next, .nav-previous a"):
                break

    # 2. Extraer enlaces dentro de las páginas índice/mapa encontradas (ej. mapa de chiese / palazzi)
    for idx_url in dict.fromkeys(index_pages[:12]):
        try:
            r = requests.get(idx_url, headers=HEADERS, timeout=20)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.select(".entry-content a[href*='?p='], .td-post-content a[href*='?p='], article a[href*='?p=']"):
                href = (a.get("href") or "").split("#")[0]
                title = html.unescape(a.get_text(" ", strip=True))
                if href and title and len(title) >= 4 and href not in posts:
                    posts[href] = {"title": title, "url": href, "clean": clean_text(title), "stripped": strip_prefix(title), "tokens": core_tokens(title)}
        except Exception:
            continue
    return posts


def normalize_subtipo(nombre: str, raw_sub: str | None) -> str:
    n = clean_text(nombre)
    st = (raw_sub or "").strip()
    stl = st.lower()

    if stl in ("place of worship", "iglesia", "santuario", "convento", "instituto religioso"):
        if "convento" in stl or "convento" in n:
            return "Convento"
        if "santuario" in stl or "santuario" in n:
            return "Santuario"
        return "Iglesia"
    if stl in ("museum", "museo", "museo arqueológico"):
        return "Museo"
    if stl == "gallery":
        return "Galería"
    if stl == "artwork":
        return "Obra de arte"
    if stl in ("theatre", "teatro cinema"):
        return "Teatro"
    if stl in ("cinema", "sede festival cinema"):
        return "Cine"
    if stl == "clock":
        return "Reloj histórico"
    if stl == "cimitero monumentale":
        return "Cementerio monumental"
    if stl in ("monumento storico", "muros históricos", "centro storico"):
        return "Monumento histórico"
    if stl == "piazza principale":
        return "Plaza histórica"
    if stl == "sitio biográfico":
        return "Casa / Sitio histórico"
    if "giorgio" in stl:
        return "Centro cultural"

    # Inferir si es null o "No disponible"
    if any(w in n for w in ("chiesa", "basilica", "duomo", "cattedrale", "oratorio", "cappella", "san ", "santa ", "sant ", "santi ", "madonna ", "redentore", "gesuati", "carmini", "frari", "scalzi")):
        if "palazzo" not in n and "museo" not in n and "biblioteca" not in n and "arsenale" not in n:
            return "Iglesia"
    if any(w in n for w in ("palazzo", "ca ", "ca'", "procuratie", "fondaco", "villa ", "casa ")):
        return "Palacio"
    if any(w in n for w in ("museo", "pinacoteca", "collezione", "fondazione", "galleria", "guggenheim", "correr", "querini")):
        return "Museo"
    if any(w in n for w in ("sinagoga", "bet chabad")):
        return "Sinagoga"
    if any(w in n for w in ("biblioteca", "marciana")):
        return "Biblioteca"
    if any(w in n for w in ("arsenale", "forte ", "torre", "mura")):
        return "Monumento histórico"
    return "Patrimonio histórico"


def main() -> None:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    req = urllib.request.Request(
        f"{url}/rest/v1/lugares?capa=eq.patrimonio&select=id,nombre,subtipo,fuentes_externas&order=id.asc&limit=1000",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
    )
    rows = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8"))
    posts = list(collect_cv_links().values())
    print(f"Articulos/enlaces recogidos de ConoscereVenezia: {len(posts)}")

    cv_matches = []
    subtipo_changes = []
    subtipo_dist: Counter[str] = Counter()

    for r in rows:
        nombre = r.get("nombre") or ""
        new_sub = normalize_subtipo(nombre, r.get("subtipo"))
        subtipo_dist[new_sub] += 1
        if new_sub != (r.get("subtipo") or ""):
            subtipo_changes.append({"id": r["id"], "nombre": nombre, "old_subtipo": r.get("subtipo"), "new_subtipo": new_sub})

        fuentes = r.get("fuentes_externas")
        if isinstance(fuentes, list) and any(isinstance(f, dict) and f.get("tipo") == "conoscerevenezia" for f in fuentes):
            continue

        nc = clean_text(nombre)
        ns = strip_prefix(nombre)
        ntoks = core_tokens(nombre)
        if not ntoks:
            continue

        best = None
        best_score = 0
        for p in posts:
            if any(w in p["clean"] for w in DETAIL_SKIP):
                continue
            score = 0
            if nc == p["clean"]:
                score = 100
            elif ns and ns == p["stripped"] and len(ns) >= 5:
                score = 95
            elif ntoks == p["tokens"]:
                score = 90
            elif len(ntoks) >= 2 and ntoks.issubset(p["tokens"]):
                score = 80
            if score > best_score:
                best_score = score
                best = p
        if best and best_score >= 80:
            cv_matches.append({
                "id": r["id"],
                "nombre": nombre,
                "cv_title": best["title"],
                "cv_url": best["url"],
                "score": best_score,
            })

    OUT_JSON.write_text(json.dumps({"cv_matches": cv_matches, "subtipo_changes": subtipo_changes}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Patrimonio evaluado: {len(rows)}")
    print(f"Nuevos enlaces ConoscereVenezia (score>=80): {len(cv_matches)}")
    for m in cv_matches[:12]:
        print(f"  #{m['id']} {m['nombre']} -> {m['cv_title']} ({m['cv_url']}) [{m['score']}]")
    print(f"Subtipos a normalizar: {len(subtipo_changes)} | Distribucion final: {dict(subtipo_dist)}")


if __name__ == "__main__":
    main()
