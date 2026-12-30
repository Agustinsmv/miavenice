"""Fase 1 (dry-run): compara los 475 ponti de ConoscereVenezia (mapa 8)
con public.lugares (capa='puentes') y busca faltantes en OpenStreetMap (ODbL).
"""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\puentes_fase1_missing_dryrun.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\puentes_fase1_missing_dryrun.csv")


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


def load_supabase_puentes() -> tuple[list[dict], list[dict]]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    def fetch_capa(capa: str) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        while True:
            req = urllib.request.Request(
                f"{url}/rest/v1/lugares?capa=eq.{capa}&select=id,nombre,sestiere_oficial,isla,latitud,longitud,notas_historicas,wikipedia_it,fuentes_externas&order=id.asc&limit=1000&offset={offset}",
                headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                batch = json.loads(resp.read().decode("utf-8"))
                rows.extend(batch)
                if len(batch) < 1000:
                    break
                offset += 1000
        return rows

    return fetch_capa("puentes"), fetch_capa("patrimonio")


def fetch_cv_ponti() -> list[dict]:
    r = requests.get(
        "https://www.conoscerevenezia.it/index.php",
        params={"rest_route": "/wpgmza/v1/markers", "filter": json.dumps({"map_id": 8})},
        headers={"User-Agent": "MiaVeniceResearch/1.0"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def fetch_osm_bridges() -> list[dict]:
    # Centro histórico + Giudecca + Murano + Burano + Torcello
    q = """[out:json][timeout:40];
(
  way["bridge"]["name"](45.410,12.295,45.500,12.435);
  node["man_made"="bridge"]["name"](45.410,12.295,45.500,12.435);
);
out center tags;"""
    r = requests.post(
        "https://overpass-api.de/api/interpreter",
        data={"data": q},
        headers={"User-Agent": "MiaVeniceResearch/1.0"},
        timeout=45,
    )
    r.raise_for_status()
    elements = r.json().get("elements", [])
    dedup: list[dict] = []
    for el in elements:
        tags = el.get("tags", {})
        name = (tags.get("name") or "").strip()
        c = el.get("center") or {"lat": el.get("lat"), "lon": el.get("lon")}
        lat, lon = c.get("lat"), c.get("lon")
        if not name or lat is None or lon is None:
            continue
        # Evitar puentes ferroviarios o de autopista si vienen
        if tags.get("railway") or tags.get("highway") in ("motorway", "trunk", "primary"):
            continue
        n_name = norm(name)
        if any(dist_m(lat, lon, x["lat"], x["lon"]) < 35 and norm(x["name"]) == n_name for x in dedup):
            continue
        dedup.append({
            "osm_type": el["type"],
            "osm_id": el["id"],
            "name": name,
            "lat": round(float(lat), 7),
            "lon": round(float(lon), 7),
            "wikidata": tags.get("wikidata", ""),
        })
    return dedup


def infer_sestiere_and_isla(lat: float, lon: float, ref_rows: list[dict]) -> tuple[str, str]:
    best_d = 999999.0
    best_s, best_i = "Venecia", "Venecia"
    for r in ref_rows:
        if not r.get("sestiere_oficial"):
            continue
        d = dist_m(lat, lon, float(r["latitud"]), float(r["longitud"]))
        if d < best_d:
            best_d = d
            best_s = r["sestiere_oficial"]
            best_i = r.get("isla") or "Venecia"
    return best_s, best_i


def main() -> None:
    mv_puentes, mv_patrimonio = load_supabase_puentes()
    cv_ponti = fetch_cv_ponti()
    osm_bridges = fetch_osm_bridges()

    ref_rows = mv_puentes + mv_patrimonio
    mv_by_norm = {norm(r["nombre"]): r for r in mv_puentes}

    matched_mv_ids: set[int] = set()
    cv_missing: list[dict] = []

    for m in cv_ponti:
        la1, lo1 = float(m["lat"]), float(m["lng"])
        t_norm = norm(m["title"])
        found = mv_by_norm.get(t_norm)
        if found and dist_m(la1, lo1, float(found["latitud"]), float(found["longitud"])) > 200:
            found = None
        if not found:
            for r in mv_puentes:
                if dist_m(la1, lo1, float(r["latitud"]), float(r["longitud"])) < 35:
                    found = r
                    break
        if found:
            matched_mv_ids.add(found["id"])
        else:
            cv_missing.append(m)

    # Cruzar cv_missing con OSM
    candidates: list[dict] = []
    unresolved: list[dict] = []
    seen_osm: set[str] = set()

    for m in cv_missing:
        la1, lo1 = float(m["lat"]), float(m["lng"])
        t_norm = norm(m["title"])
        best_osm = None
        best_score = 999999.0
        for o in osm_bridges:
            d = dist_m(la1, lo1, o["lat"], o["lon"])
            if d < 75:
                name_match = norm(o["name"]) == t_norm or any(
                    tok in norm(o["name"]) for tok in t_norm.split() if len(tok) > 3
                )
                score = d - (40 if name_match else 0)
                if score < best_score:
                    best_score = score
                    best_osm = (o, d)
        if best_osm:
            o, d = best_osm
            osm_ref = f"{o['osm_type']}/{o['osm_id']}"
            if osm_ref in seen_osm:
                continue
            seen_osm.add(osm_ref)
            sest, isla = infer_sestiere_and_isla(o["lat"], o["lon"], ref_rows)
            candidates.append({
                "nombre": o["name"],
                "sestiere_oficial": sest,
                "isla": isla,
                "latitud": o["lat"],
                "longitud": o["lon"],
                "fuente": "OpenStreetMap (ODbL)",
                "osm_ref": osm_ref,
                "osm_wikidata": o["wikidata"],
                "checklist_ref": m["title"],
                "dist_checklist_m": round(d, 1),
            })
        else:
            unresolved.append({
                "checklist_title": m["title"],
                "lat_ref": round(la1, 7),
                "lon_ref": round(lo1, 7),
            })

    payload = {
        "existentes_public_lugares_puentes": len(mv_puentes),
        "cv_ponti_total": len(cv_ponti),
        "cv_con_link": sum(1 for m in cv_ponti if (m.get("link") or "").strip()),
        "matched_en_miavenice": len(matched_mv_ids),
        "cv_faltantes": len(cv_missing),
        "propuestos_osm": candidates,
        "sin_match_osm": unresolved,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "nombre", "sestiere_oficial", "isla", "latitud", "longitud",
                "fuente", "osm_ref", "osm_wikidata", "checklist_ref", "dist_checklist_m",
            ],
        )
        w.writeheader()
        w.writerows(candidates)

    print(f"Existentes en public.lugares (puentes): {len(mv_puentes)}")
    print(f"  Con notas_historicas: {sum(1 for r in mv_puentes if (r.get('notas_historicas') or '').strip())}")
    print(f"  Con wikipedia_it: {sum(1 for r in mv_puentes if (r.get('wikipedia_it') or '').strip())}")
    print(f"Total ponti en ConoscereVenezia (mapa 8): {len(cv_ponti)} (con link: {payload['cv_con_link']})")
    print(f"Ya cubiertos en MiaVenice: {len(matched_mv_ids)}")
    print(f"Faltantes según checklist: {len(cv_missing)}")
    print(f"  -> Resueltos con OSM (< 75 m): {len(candidates)}")
    print(f"  -> Sin match OSM (< 75 m): {len(unresolved)}")
    print("Por sestiere (candidatos OSM):", dict(Counter(c["sestiere_oficial"] for c in candidates)))
    if candidates:
        print("Muestra candidatos:", [(c["nombre"], c["sestiere_oficial"], c["osm_ref"]) for c in candidates[:6]])
    if unresolved:
        print("Muestra sin match OSM:", [u["checklist_title"] for u in unresolved[:8]])


if __name__ == "__main__":
    main()
