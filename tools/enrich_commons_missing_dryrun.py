"""Dry-run: busca fotos libres (CC BY / CC BY-SA / CC0 / PD) geolocalizadas en Wikimedia Commons
para lugares de public.lugares sin artículo de Wikipedia y sin foto previa de Paolo Monti.
"""

from __future__ import annotations

import csv
import html
import json
import math
import re
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\commons_missing_dryrun.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\commons_missing_dryrun.csv")

TARGET_CAPAS = ("patrimonio", "campi", "puentes", "corti", "pozos", "teatri")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}
VALID_EXTS = (".jpg", ".jpeg", ".png", ".webp")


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
    if len(txt) > 60:
        txt = txt[:57].rstrip() + "..."
    return txt


def is_open_license(lic: str) -> bool:
    low = (lic or "").lower().strip()
    if not low:
        return False
    if "nc" in low or "nd" in low or "copyright" in low or "fair use" in low:
        return False
    return (
        low.startswith("cc by")
        or low.startswith("cc-by")
        or low.startswith("cc0")
        or "public domain" in low
        or low.startswith("pd")
    )


def has_paolo_monti(fuentes: object) -> bool:
    if not isinstance(fuentes, list):
        return False
    return any(isinstance(f, dict) and f.get("tipo") == "paolo_monti_beic" for f in fuentes)


def load_missing_lugares() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    for capa in TARGET_CAPAS:
        offset = 0
        while True:
            req = urllib.request.Request(
                f"{url}/rest/v1/lugares?capa=eq.{capa}&wikipedia_it=is.null&wikipedia_es=is.null&wikipedia_en=is.null&select=id,capa,nombre,sestiere_oficial,latitud,longitud,fuentes_externas&order=id.asc&limit=1000&offset={offset}",
                headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
            )
            batch = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
            for r in batch:
                if r.get("latitud") is None or r.get("longitud") is None:
                    continue
                if has_paolo_monti(r.get("fuentes_externas")):
                    continue
                rows.append(r)
            if len(batch) < 1000:
                break
            offset += 1000
    return rows


def search_commons_near(lugar: dict) -> dict | None:
    la = float(lugar["latitud"])
    lo = float(lugar["longitud"])
    params = {
        "action": "query",
        "generator": "geosearch",
        "ggsprimary": "all",
        "ggscoord": f"{la}|{lo}",
        "ggsradius": 20,
        "ggsnamespace": 6,
        "ggslimit": 6,
        "prop": "coordinates|imageinfo",
        "iiprop": "url|extmetadata",
        "iiextmetadatafilter": "LicenseShortName|Artist",
        "iiurlwidth": 480,
        "format": "json",
    }
    for attempt in range(3):
        try:
            resp = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=HEADERS, timeout=20)
            if resp.status_code == 429:
                time.sleep(1.0 + attempt)
                continue
            resp.raise_for_status()
            data = resp.json()
            break
        except Exception:
            if attempt == 2:
                return None
            time.sleep(0.5)
    else:
        return None

    pages = data.get("query", {}).get("pages", {})
    if not pages:
        return None

    best = None
    best_d = 999999.0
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
        if d <= 20.0 and d < best_d:
            best_d = d
            best = {
                "id": lugar["id"],
                "capa": lugar["capa"],
                "nombre": lugar["nombre"],
                "sestiere_oficial": lugar["sestiere_oficial"],
                "dist_m": round(d, 1),
                "file_title": title,
                "thumb_url": thumb,
                "commons_url": desc_url,
                "licencia": lic,
                "autor": artist or "Wikimedia Commons",
                "atribucion": f"{artist} ({lic})" if artist else lic,
            }
    return best


def main() -> None:
    lugares = load_missing_lugares()
    matches: list[dict] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(search_commons_near, l) for l in lugares]
        for fut in as_completed(futs):
            res = fut.result()
            if res:
                matches.append(res)

    matches.sort(key=lambda x: (x["capa"], x["id"]))
    capa_counts = Counter(m["capa"] for m in matches)

    OUT_JSON.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["id", "capa", "nombre", "sestiere_oficial", "dist_m", "file_title", "thumb_url", "commons_url", "licencia", "autor", "atribucion"],
        )
        w.writeheader()
        w.writerows(matches)

    print(f"Lugares evaluados (sin Wikipedia ni Paolo Monti): {len(lugares)}")
    print(f"Matches libres <= 20 m: {len(matches)}")
    print("Por capa:", dict(capa_counts))
    for m in matches[:8]:
        print(f"  #{m['id']} ({m['capa']}) {m['nombre']} -> {m['file_title']} ({m['dist_m']}m) [{m['licencia']}]")


if __name__ == "__main__":
    main()
