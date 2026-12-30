"""Aplica la capa `corti` en public.lugares con filtrado 1-a-1 contra el checklist
de conoscerevenezia.it/?p=1906 (mapa 7) usando coordenadas de OpenStreetMap (ODbL).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\corti_fase1_dryrun.json")
OUT_FINAL_JSON = Path(r"C:\MiaVenice\Documentos\corti_final_insert.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")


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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    headers = {"User-Agent": "MiaVeniceResearch/1.0"}
    cv_corti = requests.get(
        "https://www.conoscerevenezia.it/index.php",
        params={"rest_route": "/wpgmza/v1/markers", "filter": json.dumps({"map_id": 7})},
        headers=headers,
        timeout=30,
    ).json()

    dry = json.loads(DRY_JSON.read_text(encoding="utf-8"))
    osm_pool = dry["checklist_matches"] + dry["extra_osm"]

    # Emparejamiento estricto 1-a-1: como máximo 1 elemento OSM por marcador de checklist
    chosen_records: list[dict] = []
    used_osm_refs: set[str] = set()

    for m in cv_corti:
        title_cv = (m.get("title") or "").strip()
        if "elenco delle corti" in title_cv.lower():
            continue
        la1, lo1 = float(m["lat"]), float(m["lng"])
        t_norm = norm(title_cv)
        t_toks = {tok for tok in t_norm.split() if len(tok) > 3 and tok not in ("corte", "sotoportego", "della", "delle", "degli")}

        best = None
        best_score = 999999.0
        for o in osm_pool:
            if o["osm_ref"] in used_osm_refs:
                continue
            d = dist_m(la1, lo1, float(o["latitud"]), float(o["longitud"]))
            if d > 55:
                continue
            o_norm = norm(o["nombre"])
            o_toks = set(o_norm.split())
            name_bonus = 35.0 if len(t_toks & o_toks) >= 1 else 0.0
            corte_bonus = 10.0 if o["nombre"].lower().startswith("corte") else 0.0
            score = d - name_bonus - corte_bonus
            if score < best_score:
                best_score = score
                best = (o, d)

        if not best:
            continue
        o, d = best
        # Evitar colisión < 20 m con otro ya elegido
        if any(dist_m(float(o["latitud"]), float(o["longitud"]), c["latitud"], c["longitud"]) < 20 for c in chosen_records):
            continue

        used_osm_refs.add(o["osm_ref"])
        u = (m.get("link") or "").strip()
        fuentes = None
        if u and "p=5003" not in u and "p=1906" not in u:
            fuentes = [{"tipo": "conoscerevenezia", "idioma": "it", "titulo": title_cv, "url": u}]

        chosen_records.append({
            "capa": "corti",
            "subtipo": "corte",
            "publico": "todos",
            "nombre": o["nombre"],
            "sestiere_oficial": o["sestiere_oficial"],
            "isla": o["isla"],
            "latitud": float(o["latitud"]),
            "longitud": float(o["longitud"]),
            "fuente": "OpenStreetMap (ODbL)",
            "wikidata_qid": o.get("wikidata_qid"),
            "fuentes_externas": fuentes,
        })

    OUT_FINAL_JSON.write_text(json.dumps(chosen_records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Corti 1-a-1 seleccionadas: {len(chosen_records)}")
    print(f"Con enlace ConoscereVenezia: {sum(1 for r in chosen_records if r['fuentes_externas'])}")
    print("Por sestiere_oficial:", dict(Counter(r["sestiere_oficial"] for r in chosen_records)))

    if not args.apply:
        print("DRY-RUN: pasa --apply para insertar en public.lugares.")
        return

    env = load_env()
    supa_url = env["SUPABASE_URL"]
    service_key = env["SUPABASE_SERVICE_ROLE_KEY"]

    # Idempotencia: comprobar si ya existen filas en capa='corti'
    existing = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"{supa_url}/rest/v1/lugares?capa=eq.corti&select=id&limit=5",
        headers={"apikey": service_key, "Authorization": f"Bearer {service_key}", "Accept": "application/json"},
    ), timeout=15).read().decode("utf-8"))
    if existing:
        raise RuntimeError("Ya existen filas con capa='corti' en public.lugares.")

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
            "wikidata_qid": r["wikidata_qid"],
            "fuentes_externas": r["fuentes_externas"],
        }
        for r in chosen_records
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

    req_cnt = urllib.request.Request(
        f"{supa_url}/rest/v1/lugares?capa=eq.corti&select=id&limit=1",
        headers={"apikey": service_key, "Authorization": f"Bearer {service_key}", "Prefer": "count=exact"},
    )
    cr = urllib.request.urlopen(req_cnt, timeout=15).headers.get("Content-Range")
    print(f"Insertados en public.lugares (corti): {inserted} | Verificado: {cr}")


if __name__ == "__main__":
    main()
