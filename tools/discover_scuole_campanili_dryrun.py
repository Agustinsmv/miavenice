"""Dry-run: audita `scuole` y `campanili` existentes en `public.lugares` y descubre
los faltantes reales en Venecia vía OpenStreetMap (Overpass), cruzándolos con
conoscerevenezia.it (?cat=11, ?cat=1929) y it.wikipedia.org.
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
OUT_JSON = Path(r"C:\MiaVenice\Documentos\scuole_campanili_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}

MODERN_SCHOOL_SKIP = (
    "primaria", "infanzia", "media", "secondaria", "materna", "elementare",
    "superiore", "liceo", "istituto comprensivo", "asilo", "nido", "guida",
    "lingue", "musica", "danza", "nuoto", "vela", "calcio", "sport", "cucina",
    "sub", "international", "europea",
)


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


def load_existing_lugares() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?select=id,capa,nombre,subtipo,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        batch = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8"))
        rows.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000
    return rows


def fetch_overpass() -> list[dict]:
    q = """
    [out:json][timeout:45];
    (
      node["tower:type"="bell_tower"](45.40,12.28,45.47,12.40);
      way["tower:type"="bell_tower"](45.40,12.28,45.47,12.40);
      node["name"~"Campanil",i](45.40,12.28,45.47,12.40);
      way["name"~"Campanil",i](45.40,12.28,45.47,12.40);
      node["name"~"Scuola",i](45.40,12.28,45.47,12.40);
      way["name"~"Scuola",i](45.40,12.28,45.47,12.40);
      relation["name"~"Scuola",i](45.40,12.28,45.47,12.40);
    );
    out center tags;
    """
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r.json().get("elements", [])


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
                posts[link] = {"title": title, "url": link, "norm": norm(title)}
                found += 1
        if found == 0 or not soup.select("a.next, .nav-previous a"):
            break
        page += 1
    return list(posts.values())


def main() -> None:
    existing = load_existing_lugares()
    existing_scuole = [r for r in existing if "scuol" in norm(r.get("nombre") or "") or "scuol" in norm(r.get("subtipo") or "")]
    existing_camp = [r for r in existing if "campanil" in norm(r.get("nombre") or "") or "campan" in norm(r.get("subtipo") or "")]
    print(f"Existentes en BD -> scuole: {len(existing_scuole)} | campanili: {len(existing_camp)}")
    for r in existing_scuole + existing_camp:
        print(f"  [BD #{r['id']}] ({r['capa']} / {r.get('subtipo')}) {r['nombre']}")

    elements = fetch_overpass()
    cv_scuole = fetch_cv_cat(11)
    cv_camp = fetch_cv_cat(1929)
    print(f"ConoscereVenezia -> Scuole (?cat=11): {len(cv_scuole)} | Campanili (?cat=1929): {len(cv_camp)}")

    candidates = []
    seen_names: set[str] = set()

    for el in elements:
        tags = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name:
            continue
        n = norm(name)
        lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue

        is_camp = tags.get("tower:type") == "bell_tower" or "campanil" in n
        is_scuola = "scuola" in n and not any(w in n for w in MODERN_SCHOOL_SKIP)
        if not is_camp and not is_scuola:
            continue
        if is_scuola and (tags.get("amenity") in ("school", "kindergarten", "college", "university", "driving_school")):
            if "grande" not in n and "confraternita" not in n and not tags.get("historic") and not tags.get("tourism"):
                continue

        kind = "campanile" if is_camp else "scuola"
        if f"{kind}:{n}" in seen_names:
            continue
        seen_names.add(f"{kind}:{n}")

        # Deduplicar contra BD existente
        dup = False
        for ex in existing:
            if ex.get("latitud") is None or ex.get("longitud") is None:
                continue
            d = dist_m(float(lat), float(lon), float(ex["latitud"]), float(ex["longitud"]))
            ex_n = norm(ex.get("nombre") or "")
            if (d < 35 and (kind in ex_n or n in ex_n or ex_n in n)) or n == ex_n:
                dup = True
                break
        if dup:
            continue

        # Cruce con ConoscereVenezia
        cv_pool = cv_camp if kind == "campanile" else cv_scuole
        cv_match = None
        core = re.sub(r"^(campanile|scuola grande|scuola)\s+(di|dei|delle|della|del|degli)?\s*", "", n).strip()
        for p in cv_pool:
            if len(core) >= 5 and core in p["norm"]:
                cv_match = p
                break

        candidates.append({
            "kind": kind,
            "nombre": name,
            "latitud": round(float(lat), 6),
            "longitud": round(float(lon), 6),
            "wikipedia_tag": tags.get("wikipedia"),
            "wikidata": tags.get("wikidata"),
            "cv_title": cv_match["title"] if cv_match else None,
            "cv_url": cv_match["url"] if cv_match else None,
        })

    OUT_JSON.write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    sc_cnt = sum(1 for c in candidates if c["kind"] == "scuola")
    ca_cnt = sum(1 for c in candidates if c["kind"] == "campanile")
    print(f"Nuevos candidatos OSM deduplicados -> scuole: {sc_cnt} | campanili: {ca_cnt}")
    for c in candidates:
        print(f"  [{c['kind']}] {c['nombre']} | wiki={c['wikipedia_tag']} | cv={c['cv_url']}")


if __name__ == "__main__":
    main()
