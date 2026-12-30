"""Dry-run: busca fotos libres (CC BY / CC BY-SA / CC0 / PD) en Wikimedia Commons
para los 15 relojes públicos de `capa = 'relojes'` sin Wikipedia.
Prioriza fotos cuyo título mencione reloj/orologio/clock/uhr dentro de <= 35 m,
y si no, la foto libre más cercana <= 20 m.
"""

from __future__ import annotations

import html
import json
import math
import re
import urllib.request
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\relojes_photos_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}
VALID_EXTS = (".jpg", ".jpeg", ".png", ".webp")
CLOCK_WORDS = ("orolog", "clock", "uhr", "horloge", "reloj", "campanil")


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def strip_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    txt = html.unescape(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:57].rstrip() + "..." if len(txt) > 60 else txt


def is_open_license(lic: str) -> bool:
    low = (lic or "").lower().strip()
    if not low or "nc" in low or "nd" in low or "copyright" in low or "fair use" in low:
        return False
    return low.startswith("cc by") or low.startswith("cc-by") or low.startswith("cc0") or "public domain" in low or low.startswith("pd")


def main() -> None:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    req = urllib.request.Request(
        f"{url}/rest/v1/lugares?capa=eq.relojes&wikipedia_it=is.null&select=id,nombre,latitud,longitud&order=id.asc",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
    )
    rows = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))

    matches = []
    for r in rows:
        la, lo = float(r["latitud"]), float(r["longitud"])
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "geosearch",
                "ggsprimary": "all",
                "ggscoord": f"{la}|{lo}",
                "ggsradius": 35,
                "ggsnamespace": 6,
                "ggslimit": 15,
                "prop": "coordinates|imageinfo",
                "iiprop": "url|extmetadata",
                "iiextmetadatafilter": "LicenseShortName|Artist",
                "iiurlwidth": 480,
                "format": "json",
            },
            headers=HEADERS,
            timeout=20,
        ).json()
        pages = resp.get("query", {}).get("pages", {})
        best_clock = None
        best_clock_d = 999.0
        best_near = None
        best_near_d = 999.0

        for p in pages.values():
            title = p.get("title") or ""
            if not title.lower().endswith(VALID_EXTS):
                continue
            coords = p.get("coordinates") or []
            if not coords:
                continue
            ii = (p.get("imageinfo") or [{}])[0]
            thumb = ii.get("thumburl") or ii.get("url")
            desc_url = ii.get("descriptionurl")
            if not thumb:
                continue
            ext = ii.get("extmetadata") or {}
            lic = strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
            if not is_open_license(lic):
                continue
            artist = strip_html((ext.get("Artist") or {}).get("value", ""))
            d = dist_m(la, lo, float(coords[0]["lat"]), float(coords[0]["lon"]))
            item = {
                "id": r["id"],
                "nombre": r["nombre"],
                "dist_m": round(d, 1),
                "file_title": title,
                "thumb_url": thumb,
                "commons_url": desc_url,
                "licencia": lic,
                "atribucion": f"{artist} ({lic})" if artist else lic,
            }
            if any(w in title.lower() for w in CLOCK_WORDS) and d < best_clock_d:
                best_clock_d = d
                best_clock = {**item, "tipo_match": "reloj_especifico"}
            elif d <= 20.0 and d < best_near_d:
                best_near_d = d
                best_near = {**item, "tipo_match": "entorno_cercano"}

        chosen = best_clock or best_near
        if chosen:
            matches.append(chosen)

    OUT_JSON.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Relojes evaluados: {len(rows)} | Con foto libre: {len(matches)}")
    for m in matches:
        print(f"  #{m['id']} {m['nombre']} -> [{m['tipo_match']}] {m['file_title']} ({m['dist_m']}m)")


if __name__ == "__main__":
    main()
