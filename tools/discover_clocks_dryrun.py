"""Dry-run: cruza los 15 relojes públicos de OpenStreetMap (amenity=clock) + Torre dell'Orologio
de Piazza San Marco con los lugares cercanos de public.lugares y el catálogo de
orologi pubblici de conoscerevenezia.it.
"""

from __future__ import annotations

import html
import json
import math
import re
import unicodedata
import urllib.request
from pathlib import Path

import requests
from bs4 import BeautifulSoup

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\relojes_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}


def norm(s: str) -> str:
    s = html.unescape(s or "")
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_reference_places() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    for capa in ("campi", "puentes", "patrimonio", "corti"):
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.{capa}&select=id,capa,nombre,sestiere_oficial,latitud,longitud&limit=1000",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        rows.extend(json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8")))
    return [r for r in rows if r.get("latitud") is not None and r.get("longitud") is not None]


def fetch_cv_orologi() -> list[dict]:
    posts: dict[str, dict] = {}
    for page in range(1, 6):
        url = f"https://www.conoscerevenezia.it/?s=orologio" + (f"&paged={page}" if page > 1 else "")
        r = requests.get(url, headers=HEADERS, timeout=20)
        if r.status_code != 200:
            break
        soup = BeautifulSoup(r.text, "html.parser")
        found = 0
        for a in soup.select("h2 a[href*='?p='], h3 a[href*='?p='], .entry-title a[href*='?p=']"):
            href = (a.get("href") or "").split("#")[0]
            title = html.unescape(a.get_text(" ", strip=True))
            if href and title and href not in posts:
                posts[href] = {"title": title, "url": href, "norm": norm(title)}
                found += 1
        if found == 0 or not soup.select("a.next, .nav-previous a"):
            break
    return list(posts.values())


def main() -> None:
    refs = load_reference_places()
    cv_posts = fetch_cv_orologi()
    print(f"Articulos ConoscereVenezia (orologio): {len(cv_posts)}")

    q = """
    [out:json][timeout:30];
    (
      node["amenity"="clock"](45.40,12.28,45.47,12.40);
      way["amenity"="clock"](45.40,12.28,45.47,12.40);
      node["man_made"="clock"](45.40,12.28,45.47,12.40);
    );
    out center tags;
    """
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, headers=HEADERS, timeout=35).json()
    els = r.get("elements", [])

    candidates = []
    for e in els:
        la = float(e.get("lat") or (e.get("center") or {}).get("lat"))
        lo = float(e.get("lon") or (e.get("center") or {}).get("lon"))
        t = e.get("tags") or {}

        # Buscar lugar cercano para nombrar el reloj y heredar sestiere
        nearest = min(refs, key=lambda x: dist_m(la, lo, float(x["latitud"]), float(x["longitud"])))
        nd = dist_m(la, lo, float(nearest["latitud"]), float(nearest["longitud"]))
        place_label = nearest["nombre"] if nd <= 120 else (nearest.get("sestiere_oficial") or "Venezia")
        sestiere = nearest.get("sestiere_oficial")

        details = []
        if t.get("display") == "analog":
            details.append("analógico")
        if t.get("faces"):
            details.append(f"{t['faces']} caras" if t["faces"] != "1" else "1 cara")
        if t.get("support") in ("wall", "wall_mounted"):
            details.append("en fachada")
        elif t.get("support") == "pole":
            details.append("en poste")

        # Cruce ConoscereVenezia
        p_norm = norm(place_label)
        p_tokens = {w for w in p_norm.split() if len(w) >= 4 and w not in ("campo", "ponte", "corte", "chiesa", "santa", "santo", "san")}
        cv_match = None
        for p in cv_posts:
            if "orologi" in p["norm"] and p_tokens and any(w in p["norm"] for w in p_tokens):
                cv_match = p
                break

        candidates.append({
            "osm_id": e["id"],
            "nombre": f"Reloj público · {place_label}",
            "sestiere_oficial": sestiere,
            "latitud": round(la, 6),
            "longitud": round(lo, 6),
            "detalle": ", ".join(details) if details else "Reloj público",
            "cv_title": cv_match["title"] if cv_match else None,
            "cv_url": cv_match["url"] if cv_match else None,
        })

    # Añadir Torre dell'Orologio de Piazza San Marco (monumento histórico ausente en BD centro)
    candidates.insert(0, {
        "osm_id": "san_marco_torre_orologio",
        "nombre": "Torre dell'Orologio (Piazza San Marco)",
        "sestiere_oficial": "San Marco",
        "latitud": 45.43462,
        "longitud": 12.33889,
        "detalle": "Reloj astronómico renacentista (1499)",
        "cv_title": "La Torre dell’Orologio in Piazza San Marco",
        "cv_url": "https://www.conoscerevenezia.it/?p=66812",
        "wikipedia_it": "https://it.wikipedia.org/wiki/Torre_dell'Orologio_(Venezia)",
    })

    OUT_JSON.write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Candidatos totales: {len(candidates)} | Con enlace ConoscereVenezia: {sum(1 for c in candidates if c.get('cv_url'))}")
    for c in candidates:
        print(f"  {c['nombre']} ({c['sestiere_oficial']}) [{c['detalle']}] -> cv={c.get('cv_url')}")


if __name__ == "__main__":
    main()
