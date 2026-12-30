"""Dry-run: busca fotos históricas de Paolo Monti (BEIC, CC BY-SA 4.0) en Wikimedia Commons
únicamente para lugares de public.lugares que NO tienen artículo de Wikipedia.
"""

from __future__ import annotations

import csv
import json
import math
import re
import urllib.request
from collections import Counter
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\paolo_monti_missing_dryrun.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\paolo_monti_missing_dryrun.csv")

TARGET_CAPAS = ("patrimonio", "campi", "puentes", "corti", "pozos", "teatri")


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def fetch_paolo_monti_geolocated() -> list[dict]:
    headers = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}
    out: list[dict] = []
    cont: dict = {}
    while True:
        params = {
            "action": "query",
            "generator": "categorymembers",
            "gcmtitle": "Category:Images of Venice by Paolo Monti",
            "gcmtype": "file",
            "gcmlimit": 50,
            "prop": "coordinates|imageinfo",
            "iiprop": "url",
            "iiurlwidth": 480,
            "format": "json",
            **cont,
        }
        r = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=headers, timeout=25).json()
        for p in r.get("query", {}).get("pages", {}).values():
            coords = p.get("coordinates", [])
            if not coords:
                continue
            ii = (p.get("imageinfo") or [{}])[0]
            thumb = ii.get("thumburl") or ii.get("url")
            desc_url = ii.get("descriptionurl")
            if not thumb:
                continue
            out.append({
                "title": p.get("title"),
                "lat": float(coords[0]["lat"]),
                "lon": float(coords[0]["lon"]),
                "thumb_url": thumb,
                "commons_url": desc_url,
            })
        if "continue" not in r:
            break
        cont = r["continue"]
    return out


def load_lugares_without_wiki() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    for capa in TARGET_CAPAS:
        offset = 0
        while True:
            req = urllib.request.Request(
                f"{url}/rest/v1/lugares?capa=eq.{capa}&wikipedia_it=is.null&wikipedia_es=is.null&wikipedia_en=is.null&select=id,capa,nombre,sestiere_oficial,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
                headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
            )
            batch = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
            rows.extend(batch)
            if len(batch) < 1000:
                break
            offset += 1000
    return rows


def main() -> None:
    pm_photos = fetch_paolo_monti_geolocated()
    lugares = load_lugares_without_wiki()

    matches: list[dict] = []
    capa_counts: Counter[str] = Counter()

    for r in lugares:
        if r.get("latitud") is None or r.get("longitud") is None:
            continue
        la, lo = float(r["latitud"]), float(r["longitud"])
        best = None
        best_d = 999999.0
        for pm in pm_photos:
            d = dist_m(la, lo, pm["lat"], pm["lon"])
            if d < 20.0 and d < best_d:
                best_d = d
                best = pm
        if best:
            capa_counts[r["capa"]] += 1
            matches.append({
                "id": r["id"],
                "capa": r["capa"],
                "nombre": r["nombre"],
                "sestiere_oficial": r["sestiere_oficial"],
                "dist_m": round(best_d, 1),
                "file_title": best["title"],
                "thumb_url": best["thumb_url"],
                "commons_url": best["commons_url"],
                "atribucion": "Paolo Monti / BEIC (CC BY-SA 4.0)",
            })

    OUT_JSON.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["id", "capa", "nombre", "sestiere_oficial", "dist_m", "file_title", "thumb_url", "commons_url", "atribucion"],
        )
        w.writeheader()
        w.writerows(matches)

    print(f"Fotos Paolo Monti geolocalizadas: {len(pm_photos)}")
    print(f"Lugares sin Wikipedia evaluados ({', '.join(TARGET_CAPAS)}): {len(lugares)}")
    print(f"Matches < 20 m: {len(matches)}")
    print("Por capa:", dict(capa_counts))
    for m in matches[:6]:
        print(f"  #{m['id']} ({m['capa']}) {m['nombre']} -> {m['file_title']} ({m['dist_m']}m)")


if __name__ == "__main__":
    main()
