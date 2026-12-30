"""Prepara en seco (dry-run) el dataset limpio de fuentes públicas de agua desde OSM
cruzado con los enlaces ?p=... de ConoscereVenezia (mapa 1, ?p=1183).
"""

from __future__ import annotations

import json
import math
import re
import urllib.request
from collections import Counter
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\agua_osm_clean_dryrun.json")


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_ref_lugares() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    for capa in ("campi", "puentes", "patrimonio"):
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.{capa}&select=nombre,sestiere_oficial,isla,latitud,longitud&limit=1000",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        rows.extend(json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8")))
    return rows


def main() -> None:
    headers = {"User-Agent": "MiaVeniceResearch/1.0"}
    q = '[out:json][timeout:30];node["amenity"="drinking_water"](45.410,12.295,45.495,12.435);out;'
    osm = requests.post(
        "https://overpass-api.de/api/interpreter",
        data={"data": q},
        headers=headers,
        timeout=35,
    ).json().get("elements", [])

    cv_fountains = requests.get(
        "https://www.conoscerevenezia.it/index.php",
        params={"rest_route": "/wpgmza/v1/markers", "filter": json.dumps({"map_id": 1})},
        headers=headers,
        timeout=30,
    ).json()

    ref_rows = load_ref_lugares()

    clean: list[dict] = []
    sest_counts: Counter[str] = Counter()
    with_cv = 0

    for el in osm:
        lat = el.get("lat")
        lon = el.get("lon")
        if lat is None or lon is None:
            continue
        lat, lon = round(float(lat), 7), round(float(lon), 7)

        # Sestiere/isla por referencia más cercana
        best_d = 999999.0
        best_s, best_i, best_place = "Venecia", "Venecia", ""
        for r in ref_rows:
            if not r.get("sestiere_oficial") or r["sestiere_oficial"] in ("Centro Storico", "Varios"):
                continue
            d = dist_m(lat, lon, float(r["latitud"]), float(r["longitud"]))
            if d < best_d:
                best_d = d
                best_s = r["sestiere_oficial"]
                best_i = r.get("isla") or "Venecia"
                best_place = r.get("nombre") or ""

        # Cruce con ConoscereVenezia mapa 1 (< 35 m)
        fuentes = []
        seen_urls = set()
        cv_title = ""
        for m in cv_fountains:
            d_cv = dist_m(lat, lon, float(m["lat"]), float(m["lng"]))
            if d_cv < 35:
                if not cv_title:
                    cv_title = (m.get("title") or "").strip()
                u = (m.get("link") or "").strip()
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    fuentes.append({
                        "tipo": "conoscerevenezia",
                        "idioma": "it",
                        "titulo": m["title"],
                        "url": u,
                    })

        if fuentes:
            with_cv += 1

        osm_name = (el.get("tags", {}).get("name") or "").strip()
        nombre = osm_name or (f"Fontanella · {cv_title}" if cv_title else f"Fontanella · {best_place or best_s}")
        sest_counts[best_s] += 1

        clean.append({
            "osm_id": el["id"],
            "capa": "agua",
            "subtipo": "Agua Potable Gratuita",
            "publico": "todos",
            "nombre": nombre,
            "sestiere_oficial": best_s,
            "isla": best_i,
            "latitud": lat,
            "longitud": lon,
            "fuente": "OpenStreetMap (ODbL)",
            "fuentes_externas": fuentes or None,
        })

    OUT_JSON.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Total fuentes OSM preparadas en seco: {len(clean)}")
    print(f"Cruzan con enlace ConoscereVenezia (< 35 m): {with_cv}")
    print("Por sestiere_oficial:", dict(sest_counts))
    print(f"Guardado en: {OUT_JSON}")


if __name__ == "__main__":
    main()
