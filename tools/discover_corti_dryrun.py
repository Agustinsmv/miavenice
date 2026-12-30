"""Fase 1 (dry-run): descubre corti y sotoporteghi públicos desde OSM Overpass,
usando conoscerevenezia.it/?p=1906 (mapa 7) únicamente como checklist y cruce de URL.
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
OUT_JSON = Path(r"C:\MiaVenice\Documentos\corti_fase1_dryrun.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\corti_fase1_dryrun.csv")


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


def load_existing() -> tuple[list[dict], list[dict]]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    def fetch_capa(capa: str) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        while True:
            req = urllib.request.Request(
                f"{url}/rest/v1/lugares?capa=eq.{capa}&select=id,nombre,sestiere_oficial,isla,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
                headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
            )
            batch = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
            rows.extend(batch)
            if len(batch) < 1000:
                break
            offset += 1000
        return rows

    return fetch_capa("campi"), fetch_capa("patrimonio")


def main() -> None:
    headers = {"User-Agent": "MiaVeniceResearch/1.0"}
    cv_corti = requests.get(
        "https://www.conoscerevenezia.it/index.php",
        params={"rest_route": "/wpgmza/v1/markers", "filter": json.dumps({"map_id": 7})},
        headers=headers,
        timeout=30,
    ).json()

    # OSM Overpass: Corti, Corteselle, Sotoporteghi peatonales / plazas públicas
    q = """[out:json][timeout:40];
(
  nwr["highway"~"^(pedestrian|footway)$"]["name"~"^(Corte|Cortesela|Cortesella|Sotoportego) ",i](45.410,12.295,45.495,12.435);
  nwr["place"="square"]["name"~"^(Corte|Cortesela|Cortesella) ",i](45.410,12.295,45.495,12.435);
);
out center tags;"""
    elements = requests.post(
        "https://overpass-api.de/api/interpreter",
        data={"data": q},
        headers=headers,
        timeout=45,
    ).json().get("elements", [])

    # Deduplicar tramos OSM por nombre normalizado y proximidad (< 60 m)
    prio = {"relation": 3, "way": 2, "node": 1}
    elements.sort(key=lambda e: prio.get(e["type"], 0), reverse=True)

    osm_dedup: list[dict] = []
    for el in elements:
        tags = el.get("tags", {})
        if tags.get("access") == "private":
            continue
        name = (tags.get("name") or "").strip()
        c = el.get("center") or {"lat": el.get("lat"), "lon": el.get("lon")}
        if not name or c.get("lat") is None or c.get("lon") is None:
            continue
        lat, lon = round(float(c["lat"]), 7), round(float(c["lon"]), 7)
        n_name = norm(name)
        if any(
            norm(x["name"]) == n_name and dist_m(lat, lon, x["lat"], x["lon"]) < 60
            for x in osm_dedup
        ):
            continue
        osm_dedup.append({
            "osm_ref": f"{el['type']}/{el['id']}",
            "name": name,
            "lat": lat,
            "lon": lon,
            "wikidata": tags.get("wikidata", ""),
        })

    mv_campi, mv_patrimonio = load_existing()
    ref_rows = mv_campi + mv_patrimonio
    existing_norms = {norm(r["nombre"]) for r in ref_rows}

    def get_sest_isla(lat: float, lon: float) -> tuple[str, str]:
        best_d, best_s, best_i = 999999.0, "Venecia", "Venecia"
        for r in ref_rows:
            if not r.get("sestiere_oficial") or r["sestiere_oficial"] in ("Centro Storico", "Varios"):
                continue
            d = dist_m(lat, lon, float(r["latitud"]), float(r["longitud"]))
            if d < best_d:
                best_d, best_s, best_i = d, r["sestiere_oficial"], r.get("isla") or "Venecia"
        return best_s, best_i

    # Cruzar osm_dedup contra cv_corti (< 50 m) y excluir duplicados ya en mv_campi
    candidates_checklist: list[dict] = []
    candidates_extra_osm: list[dict] = []
    sest_counts: Counter[str] = Counter()

    for o in osm_dedup:
        if norm(o["name"]) in existing_norms or any(
            dist_m(o["lat"], o["lon"], float(c["latitud"]), float(c["longitud"])) < 25 for c in mv_campi
        ):
            continue
        sest, isla = get_sest_isla(o["lat"], o["lon"])
        if sest == "Fuera de Perímetro":
            continue

        # Buscar match en checklist CV (?p=1906)
        cv_hit = None
        best_d = 999999.0
        for m in cv_corti:
            d = dist_m(o["lat"], o["lon"], float(m["lat"]), float(m["lng"]))
            if d < 50 and d < best_d:
                best_d = d
                cv_hit = m

        fuentes = None
        if cv_hit and (cv_hit.get("link") or "").strip():
            u = cv_hit["link"].strip()
            if "p=5003" not in u and "p=1906" not in u:
                fuentes = [{"tipo": "conoscerevenezia", "idioma": "it", "titulo": cv_hit["title"], "url": u}]

        rec = {
            "nombre": o["name"],
            "sestiere_oficial": sest,
            "isla": isla,
            "latitud": o["lat"],
            "longitud": o["lon"],
            "fuente": "OpenStreetMap (ODbL)",
            "osm_ref": o["osm_ref"],
            "wikidata_qid": o["wikidata"] or None,
            "en_checklist_cv": bool(cv_hit),
            "cv_title": cv_hit["title"] if cv_hit else "",
            "fuentes_externas": fuentes,
        }
        sest_counts[sest] += 1
        if cv_hit:
            candidates_checklist.append(rec)
        else:
            candidates_extra_osm.append(rec)

    payload = {
        "cv_corti_total": len(cv_corti),
        "osm_dedup_total": len(osm_dedup),
        "candidatos_en_checklist_cv": len(candidates_checklist),
        "candidatos_con_link_cv": sum(1 for r in candidates_checklist if r["fuentes_externas"]),
        "candidatos_extra_osm": len(candidates_extra_osm),
        "checklist_matches": candidates_checklist,
        "extra_osm": candidates_extra_osm,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    all_rows = candidates_checklist + candidates_extra_osm
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["nombre", "sestiere_oficial", "isla", "latitud", "longitud", "osm_ref", "en_checklist_cv", "cv_title"],
            extrasaction="ignore",
        )
        w.writeheader()
        w.writerows(all_rows)

    print(f"Checklist ConoscereVenezia (?p=1906): {len(cv_corti)} marcadores")
    print(f"OSM Corti/Sotoporteghi deduplicados: {len(osm_dedup)}")
    print(f"  -> Coinciden con checklist CV (< 50 m): {len(candidates_checklist)} (con enlace ?p=...: {payload['candidatos_con_link_cv']})")
    print(f"  -> Adicionales en OSM fuera de checklist: {len(candidates_extra_osm)}")
    print("Por sestiere (checklist matches):", dict(Counter(r["sestiere_oficial"] for r in candidates_checklist)))
    print("Muestra checklist (8):", [(r["nombre"], r["sestiere_oficial"], bool(r["fuentes_externas"])) for r in candidates_checklist[:8]])


if __name__ == "__main__":
    main()
