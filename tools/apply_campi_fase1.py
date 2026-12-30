"""Fase 1 (dry-run / apply): prepara e inserta en public.lugares (capa='campi')
los campi faltantes deduplicados (26 checklist + hasta 8 rescatados + 25 extras OSM).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\campi_fase1_missing_dryrun.json")
OUT_FINAL_JSON = Path(r"C:\MiaVenice\Documentos\campi_fase1_final_insert.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def load_existing_campi() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.campi&select=id,nombre,sestiere_oficial,isla,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
            rows.extend(batch)
            if len(batch) < 1000:
                break
            offset += 1000
    return rows


def rescue_8_from_osm(unmatched: list[dict]) -> list[dict]:
    headers = {"User-Agent": "MiaVeniceResearch/1.0"}
    variants = {
        "Campo San Marcuola": ("Campo San Marcuola", "Marcuola|Ermagora"),
        "Campo Santa Maria Maggiore": ("Campo Santa Maria Maggiore", "Santa Maria Maggiore"),
        "Campo San Piero": ("Campo San Pietro", "San Pietro|San Piero"),
        "Campo Sant'Anna": ("Campo Sant'Anna", "Sant'Anna|Sant’Anna"),
        "Campo San Daniel": ("Campo San Daniele", "San Daniele|San Daniel"),
        "Campo San Vio": ("Campo San Vio", "San Vio"),
        "Campo Nani o Barbarigo": ("Campo Nani o Barbaro", "Nani|Barbaro|Barbarigo"),
        "Campo Ruga": ("Campo Ruga", "Ruga"),
    }
    rescued: list[dict] = []
    for item in unmatched:
        title = item["checklist_title"]
        la0, lo0 = float(item["lat_ref"]), float(item["lon_ref"])
        clean_name, pat = variants.get(title, (title, title.replace("Campo ", "")))
        q = (
            f'[out:json][timeout:15];'
            f'nwr["name"~"{pat}",i]({la0-0.0025},{lo0-0.0025},{la0+0.0025},{lo0+0.0025});'
            f'out center tags;'
        )
        time.sleep(1.1)
        try:
            r = requests.post(
                "https://overpass-api.de/api/interpreter",
                data={"data": q},
                headers=headers,
                timeout=20,
            )
            r.raise_for_status()
            elements = r.json().get("elements", [])
        except Exception:
            elements = []

        best = None
        best_d = 999999.0
        for el in elements:
            tags = el.get("tags", {})
            if tags.get("highway") not in ("pedestrian", "footway", None) and not tags.get("place"):
                continue
            c = el.get("center") or {"lat": el.get("lat"), "lon": el.get("lon")}
            if c.get("lat") is None or c.get("lon") is None:
                continue
            dd = dist_m(la0, lo0, float(c["lat"]), float(c["lon"]))
            if dd < best_d:
                best_d = dd
                best = (el["type"], el["id"], tags.get("name") or clean_name, float(c["lat"]), float(c["lon"]))

        if best and best_d < 120:
            osm_type, osm_id, osm_name, lat, lon = best
            # Evitar nombres de puente/ramo si ya sabemos el nombre del campo
            final_name = osm_name if re.match(r"^(Campo|Campiello|Piazza)\s", osm_name, re.I) else clean_name
            rescued.append({
                "nombre": final_name,
                "sestiere_oficial": item["sestiere"],
                "latitud": round(lat, 7),
                "longitud": round(lon, 7),
                "fuente": "OpenStreetMap (ODbL)",
                "osm_ref": f"{osm_type}/{osm_id}",
                "origen": "rescued_8_osm",
            })
        else:
            rescued.append({
                "nombre": clean_name,
                "sestiere_oficial": item["sestiere"],
                "latitud": round(la0, 7),
                "longitud": round(lo0, 7),
                "fuente": "OpenStreetMap / checklist Venecia",
                "osm_ref": "",
                "origen": "rescued_8_ref",
            })
    return rescued


def resolve_isla(sestiere: str) -> str:
    low = (sestiere or "").strip().lower()
    if low in ("murano", "burano", "torcello", "lido", "pellestrina", "giudecca", "sacca fisola"):
        return sestiere
    return "Venecia"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Inserta en public.lugares")
    args = parser.parse_args()

    dry = json.loads(DRY_JSON.read_text(encoding="utf-8"))
    existing = load_existing_campi()
    existing_norms = {norm(r["nombre"]) for r in existing}

    # 1. Checklist limpios (26)
    seen_osm: set[str] = set()
    pool: list[dict] = []
    for x in dry["propuestos_checklist_osm"]:
        if x["osm_ref"] in seen_osm:
            continue
        if not re.match(r"^(Campo|Campiello|Piazza)\s", x["nombre"], re.I):
            continue
        seen_osm.add(x["osm_ref"])
        pool.append(x)

    # 2. Rescatar los 8 restantes
    rescued = rescue_8_from_osm(dry["checklist_sin_match_osm"])
    pool.extend(rescued)

    # 3. Añadir los 25 extras de OSM
    for x in dry["propuestos_extra_osm"]:
        if x.get("osm_ref") and x["osm_ref"] in seen_osm:
            continue
        if x.get("osm_ref"):
            seen_osm.add(x["osm_ref"])
        pool.append(x)

    # Deduplicación final contra existing (94) y dentro del pool
    final_records: list[dict] = []
    for item in pool:
        n_name = norm(item["nombre"])
        lat, lon = float(item["latitud"]), float(item["longitud"])
        dup_existing = n_name in existing_norms or any(
            dist_m(lat, lon, float(e["latitud"]), float(e["longitud"])) < 35 for e in existing
        )
        if dup_existing:
            continue
        dup_pool = any(
            norm(f["nombre"]) == n_name or dist_m(lat, lon, f["latitud"], f["longitud"]) < 35
            for f in final_records
        )
        if dup_pool:
            continue

        sest = (item.get("sestiere_oficial") or "").strip() or "Venecia"
        final_records.append({
            "capa": "campi",
            "subtipo": None,
            "publico": "todos",
            "nombre": item["nombre"],
            "sestiere_oficial": sest,
            "isla": resolve_isla(sest),
            "latitud": lat,
            "longitud": lon,
            "fuente": item.get("fuente") or "OpenStreetMap (ODbL)",
            "origen": item.get("origen", ""),
            "osm_ref": item.get("osm_ref", ""),
        })

    OUT_FINAL_JSON.write_text(json.dumps(final_records, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Existentes en public.lugares (campi): {len(existing)}")
    print(f"Nuevos campi deduplicados listos: {len(final_records)}")
    print("Por origen:", dict(Counter(r["origen"] for r in final_records)))
    print("Por sestiere_oficial:", dict(Counter(r["sestiere_oficial"] for r in final_records)))
    print(f"Total final esperado en public.lugares (campi): {len(existing) + len(final_records)}")
    print(f"Guardado en: {OUT_FINAL_JSON}")

    if not args.apply:
        print("DRY-RUN: pasa --apply para insertar en public.lugares.")
        return

    env = load_env()
    supa_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supa_url or not service_key:
        raise RuntimeError("Faltan credenciales en scripts/.env")

    insert_rows = [
        {
            "capa": r["capa"],
            "subtipo": r["subtipo"],
            "publico": r["publico"],
            "nombre": r["nombre"],
            "sestiere_oficial": r["sestiere_oficial"],
            "isla": r["isla"],
            "latitud": r["latitud"],
            "longitud": r["longitud"],
            "geom": f"SRID=4326;POINT({r['longitud']} {r['latitud']})",
            "fuente": r["fuente"],
        }
        for r in final_records
    ]

    inserted = 0
    for i in range(0, len(insert_rows), 50):
        chunk = insert_rows[i : i + 50]
        req = urllib.request.Request(
            f"{supa_url}/rest/v1/lugares",
            data=json.dumps(chunk).encode("utf-8"),
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status not in (200, 201):
                raise RuntimeError(f"HTTP {resp.status}")
            inserted += len(chunk)

    after = load_existing_campi()
    print(f"Insertados en public.lugares: {inserted}")
    print(f"Total verificado ahora en public.lugares (capa='campi'): {len(after)}")


if __name__ == "__main__":
    main()
