"""Fase 1 (dry-run): descubre campi faltantes en public.lugares desde OSM Overpass.

Usa la lista de 123 campi de ConoscereVenezia (mapa 69) únicamente como
checklist de completitud, obteniendo coordenadas y nombres desde OpenStreetMap
(ODbL) sin escribir en Supabase ni modificar web/.
"""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
import urllib.request
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\campi_fase1_missing_dryrun.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\campi_fase1_missing_dryrun.csv")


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


def load_supabase_campi_and_patrimonio() -> tuple[list[dict], list[dict]]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    def fetch_capa(capa: str) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        while True:
            req = urllib.request.Request(
                f"{url}/rest/v1/lugares?capa=eq.{capa}&select=id,nombre,sestiere_oficial,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
                headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                batch = json.loads(resp.read().decode("utf-8"))
                rows.extend(batch)
                if len(batch) < 1000:
                    break
                offset += 1000
        return rows

    return fetch_capa("campi"), fetch_capa("patrimonio")


def fetch_cv_checklist() -> list[dict]:
    r = requests.get(
        "https://www.conoscerevenezia.it/index.php",
        params={"rest_route": "/wpgmza/v1/markers", "filter": json.dumps({"map_id": 69})},
        headers={"User-Agent": "MiaVeniceResearch/1.0"},
        timeout=25,
    )
    r.raise_for_status()
    markers = r.json()
    for m in markers:
        desc = re.sub(r"<[^>]+>", "", m.get("description") or "").strip()
        m["_sest"] = desc.split(" - ")[-1].strip() if " - " in desc else ""
    return markers


def fetch_osm_campi() -> list[dict]:
    q = """[out:json][timeout:30];
(
  nwr["place"="square"]["name"](45.410,12.295,45.465,12.375);
  nwr["highway"="pedestrian"]["area"="yes"]["name"~"^(Campo|Campiello|Piazza|Piazzetta|Piazzale) ",i](45.410,12.295,45.465,12.375);
);
out center tags;"""
    r = requests.post(
        "https://overpass-api.de/api/interpreter",
        data={"data": q},
        headers={"User-Agent": "MiaVeniceResearch/1.0"},
        timeout=35,
    )
    r.raise_for_status()
    elements = r.json().get("elements", [])

    # Deduplicar por nombre normalizado + cercanía (< 60 m), prefiriendo way/relation sobre node
    by_key: list[dict] = []
    prio = {"relation": 3, "way": 2, "node": 1}
    elements.sort(key=lambda e: prio.get(e["type"], 0), reverse=True)

    for el in elements:
        tags = el.get("tags", {})
        name = (tags.get("name") or "").strip()
        c = el.get("center") or {"lat": el.get("lat"), "lon": el.get("lon")}
        lat, lon = c.get("lat"), c.get("lon")
        if not name or lat is None or lon is None:
            continue
        n_name = norm(name)
        dup = False
        for existing in by_key:
            if dist_m(lat, lon, existing["lat"], existing["lon"]) < 60 and (
                norm(existing["name"]) == n_name or n_name in norm(existing["name"]) or norm(existing["name"]) in n_name
            ):
                dup = True
                break
        if not dup:
            by_key.append({
                "osm_type": el["type"],
                "osm_id": el["id"],
                "name": name,
                "lat": round(float(lat), 7),
                "lon": round(float(lon), 7),
                "place": tags.get("place", ""),
                "wikidata": tags.get("wikidata", ""),
                "wikipedia": tags.get("wikipedia", ""),
            })
    return by_key


def infer_sestiere(lat: float, lon: float, all_lugares: list[dict], fallback: str = "") -> str:
    if fallback:
        return "Giudecca" if "giudecca" in fallback.lower() else fallback
    best_d = 999999.0
    best_s = ""
    for r in all_lugares:
        if not r.get("sestiere_oficial"):
            continue
        d = dist_m(lat, lon, float(r["latitud"]), float(r["longitud"]))
        if d < best_d:
            best_d = d
            best_s = r["sestiere_oficial"]
    return best_s


def main() -> None:
    mv_campi, mv_patrimonio = load_supabase_campi_and_patrimonio()
    cv_markers = fetch_cv_checklist()
    osm_campi = fetch_osm_campi()

    mv_by_norm = {norm(r["nombre"]): r for r in mv_campi}
    all_ref = mv_campi + mv_patrimonio

    # 1. Identificar los 36 de la checklist que faltan en mv_campi
    cv_missing = []
    for m in cv_markers:
        t_norm = norm(m["title"])
        la, lo = float(m["lat"]), float(m["lng"])
        found = mv_by_norm.get(t_norm)
        if not found:
            for r in mv_campi:
                if dist_m(la, lo, float(r["latitud"]), float(r["longitud"])) < 75:
                    found = r
                    break
        if not found:
            cv_missing.append(m)

    # 2. Cruzar los faltantes de la checklist contra OSM
    candidates: list[dict] = []
    used_osm_keys: set[tuple[str, int]] = set()
    unresolved_checklist: list[dict] = []

    for m in cv_missing:
        la, lo = float(m["lat"]), float(m["lng"])
        t_norm = norm(m["title"])
        best_osm = None
        best_score = 999999.0
        for o in osm_campi:
            d = dist_m(la, lo, o["lat"], o["lon"])
            if d < 120:
                # Preferir coincidencia de nombre o menor distancia
                name_match = norm(o["name"]) == t_norm or any(
                    tok in norm(o["name"]) for tok in t_norm.split() if len(tok) > 3
                )
                score = d - (50 if name_match else 0)
                if score < best_score:
                    best_score = score
                    best_osm = (o, d)
        if best_osm:
            o, d = best_osm
            used_osm_keys.add((o["osm_type"], o["osm_id"]))
            # Comprobar si ya existe en patrimonio
            pat_dup = [
                p for p in mv_patrimonio
                if dist_m(o["lat"], o["lon"], float(p["latitud"]), float(p["longitud"])) < 45
                and any(tok in norm(p["nombre"]) for tok in norm(o["name"]).split() if len(tok) > 3)
            ]
            candidates.append({
                "nombre": o["name"],
                "sestiere_oficial": infer_sestiere(o["lat"], o["lon"], all_ref, m["_sest"]),
                "latitud": o["lat"],
                "longitud": o["lon"],
                "fuente": "OpenStreetMap (ODbL)",
                "osm_ref": f"{o['osm_type']}/{o['osm_id']}",
                "osm_wikidata": o["wikidata"],
                "checklist_ref": m["title"],
                "dist_checklist_m": round(d, 1),
                "posible_en_patrimonio": f"{pat_dup[0]['id']}:{pat_dup[0]['nombre']}" if pat_dup else "",
                "origen": "checklist_osm",
            })
        else:
            unresolved_checklist.append({
                "checklist_title": m["title"],
                "sestiere": m["_sest"],
                "lat_ref": round(la, 7),
                "lon_ref": round(lo, 7),
            })

    # 3. Candidatos extra de OSM (Campo / Campiello / Piazza) no en mv_campi ni ya añadidos
    extra_osm: list[dict] = []
    for o in osm_campi:
        if (o["osm_type"], o["osm_id"]) in used_osm_keys:
            continue
        if not re.match(r"^(Campo|Campiello|Piazza|Piazzetta|Piazzale)\s+", o["name"], re.I):
            continue
        near_mv = any(dist_m(o["lat"], o["lon"], float(r["latitud"]), float(r["longitud"])) < 60 for r in mv_campi)
        near_cand = any(dist_m(o["lat"], o["lon"], c["latitud"], c["longitud"]) < 60 for c in candidates)
        if not near_mv and not near_cand:
            extra_osm.append({
                "nombre": o["name"],
                "sestiere_oficial": infer_sestiere(o["lat"], o["lon"], all_ref),
                "latitud": o["lat"],
                "longitud": o["lon"],
                "fuente": "OpenStreetMap (ODbL)",
                "osm_ref": f"{o['osm_type']}/{o['osm_id']}",
                "osm_wikidata": o["wikidata"],
                "checklist_ref": "",
                "dist_checklist_m": "",
                "posible_en_patrimonio": "",
                "origen": "extra_osm",
            })

    payload = {
        "existentes_public_lugares_campi": len(mv_campi),
        "osm_total_plazas": len(osm_campi),
        "checklist_faltantes": len(cv_missing),
        "propuestos_checklist_osm": candidates,
        "checklist_sin_match_osm": unresolved_checklist,
        "propuestos_extra_osm": extra_osm,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    all_csv = candidates + extra_osm
    fieldnames = [
        "nombre", "sestiere_oficial", "latitud", "longitud", "fuente",
        "osm_ref", "osm_wikidata", "checklist_ref", "dist_checklist_m",
        "posible_en_patrimonio", "origen",
    ]
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(all_csv)

    print(f"Existentes en public.lugares (campi): {len(mv_campi)}")
    print(f"Plazas/campi leídos de OSM Overpass: {len(osm_campi)}")
    print(f"Faltantes según checklist (123): {len(cv_missing)}")
    print(f"  -> Resueltos con OSM exacto: {len(candidates)}")
    print(f"  -> Sin match OSM < 120 m: {len(unresolved_checklist)}")
    print(f"Extras adicionales en OSM (no en checklist ni en 94 actuales): {len(extra_osm)}")
    print(f"Salida: {OUT_JSON} y {OUT_CSV}")
    if unresolved_checklist:
        print("SIN MATCH OSM:", [(u["checklist_title"], u["sestiere"]) for u in unresolved_checklist])


if __name__ == "__main__":
    main()
