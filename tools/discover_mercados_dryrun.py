"""Dry-run: agrupa los mercados únicos de `TK_2216171_ELENCO_GRUPPO_E_01012021.csv`,
los cruza con lo ya existente en `public.lugares` y con `amenity=marketplace` en OSM.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import requests

CSV_PATH = Path(r"C:\MiaVenice\dati\TK_2216171_ELENCO_GRUPPO_E_01012021.csv")
CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\mercados_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def main() -> None:
    txt_csv = CSV_PATH.read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(txt_csv.splitlines(), delimiter=";"))

    grouped: dict[str, dict] = {}
    for r in rows:
        name = (r.get("desc_oggetto_padre_new") or "").strip() or (r.get("mercato") or "").strip()
        if not name:
            continue
        if name not in grouped:
            grouped[name] = {
                "nombre_dati": name,
                "puestos": 0,
                "vias": Counter(),
                "tipos": Counter(),
            }
        grouped[name]["puestos"] += 1
        via = (r.get("descrvia") or "").strip()
        if via:
            grouped[name]["vias"][via] += 1
        tp = (r.get("descrcommercio") or "").strip()
        if tp:
            grouped[name]["tipos"][tp] += 1

    print(f"Filas en GRUPPO_E: {len(rows)} | Mercados/agrupaciones unicas: {len(grouped)}")
    for m in sorted(grouped.values(), key=lambda x: -x["puestos"]):
        top_via = m["vias"].most_common(1)[0][0] if m["vias"] else ""
        print(f"  [{m['puestos']:3d} puestos] {m['nombre_dati']} | via={top_via}")

    # Consultar existentes en Supabase
    cfg = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', cfg).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', cfg).group(1)
    req = urllib.request.Request(
        f"{url}/rest/v1/lugares?or=(nombre.ilike.*mercat*,subtipo.ilike.*market*,subtipo.ilike.*mercad*)&select=id,capa,nombre,subtipo,latitud,longitud",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
    )
    bd_markets = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    print(f"\nExistentes en Supabase (mercat*/market*): {len(bd_markets)}")
    for b in bd_markets:
        print(f"  [BD #{b['id']}] ({b['capa']} / {b.get('subtipo')}) {b['nombre']}")

    # Consultar OSM amenity=marketplace en Venecia + Laguna + Mestre
    q = """
    [out:json][timeout:30];
    (
      node["amenity"="marketplace"](45.40,12.20,45.55,12.45);
      way["amenity"="marketplace"](45.40,12.20,45.55,12.45);
      relation["amenity"="marketplace"](45.40,12.20,45.55,12.45);
    );
    out center tags;
    """
    osm = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, headers=HEADERS, timeout=35).json()
    els = osm.get("elements", [])
    print(f"\nOSM amenity=marketplace: {len(els)}")
    osm_out = []
    for e in els:
        t = e.get("tags") or {}
        la = e.get("lat") or (e.get("center") or {}).get("lat")
        lo = e.get("lon") or (e.get("center") or {}).get("lon")
        osm_out.append({"osm_id": e["id"], "name": t.get("name"), "lat": la, "lon": lo, "opening_hours": t.get("opening_hours")})
        print(f"  OSM #{e['id']} {t.get('name')} ({la}, {lo}) hours={t.get('opening_hours')}")

    OUT_JSON.write_text(
        json.dumps(
            {
                "dati_markets": [
                    {
                        "nombre_dati": m["nombre_dati"],
                        "puestos": m["puestos"],
                        "top_vias": [v for v, _ in m["vias"].most_common(3)],
                    }
                    for m in sorted(grouped.values(), key=lambda x: -x["puestos"])
                ],
                "bd_markets": bd_markets,
                "osm_markets": osm_out,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
