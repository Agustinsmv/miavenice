"""Incorpora registros nuevos deduplicados de Chioggia_REAL_PLATINUM.csv
y Mestre_REAL_PLATINUM.csv en `public.lugares`.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

import requests

ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
CSV_DIR = Path(r"C:\MiaVenice\CSV")
DRY_OUT = Path(r"C:\MiaVenice\Documentos\tierra_firme_insert_dryrun.json")
FILES = ["Chioggia_REAL_PLATINUM.csv", "Mestre_REAL_PLATINUM.csv"]


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def norm(s: str | None) -> str:
    return "".join(c for c in (s or "").lower().strip() if c.isalnum() or c == " ").strip()


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def map_capa_subtipo(cat: str, sub: str) -> tuple[str, str]:
    c = (cat or "").strip()
    s = (sub or "").strip()
    if c == "Gastronomía":
        return "gastronomia", s or "Restaurante"
    if c == "Compras":
        return "comercio_turismo", "Tiendas y compras"
    if c in ("Servicios", "Salud", "Administración"):
        return "comercio_turismo", "Servicios de barrio"
    if c in ("Educación/Cultura", "Ocio/Turismo"):
        return "patrimonio", s or c
    return "comercio_turismo", s or "Servicios de barrio"


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    existing: list[dict] = []
    offset = 0
    while True:
        r = requests.get(
            f"{url}/rest/v1/lugares",
            params={"select": "id,nombre,latitud,longitud", "limit": "1000", "offset": str(offset)},
            headers=headers,
            timeout=25,
        )
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        existing.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000

    ex_geo = [
        (norm(x.get("nombre")), float(x["latitud"]), float(x["longitud"]))
        for x in existing
        if x.get("latitud") is not None and x.get("longitud") is not None
    ]

    to_insert: list[dict] = []
    seen_new: list[tuple[str, float, float]] = []
    dups = skip_trans = 0

    for fn in FILES:
        p = CSV_DIR / fn
        with open(p, encoding="utf-8-sig", errors="replace") as f:
            for row in csv.DictReader(f):
                cat = (row.get("Categoría") or "").strip()
                if cat == "Transporte":
                    skip_trans += 1
                    continue
                nom = (row.get("Nombre") or "").strip()
                ls = (row.get("Latitud") or "").strip()
                los = (row.get("Longitud") or "").strip()
                if not nom or not ls or not los:
                    continue
                lat, lon = float(ls), float(los)
                nn = norm(nom)

                is_dup = False
                for en, elat, elon in ex_geo + seen_new:
                    if abs(lat - elat) > 0.002 or abs(lon - elon) > 0.002:
                        continue
                    if nn and en and (nn == en or nn in en or en in nn) and haversine(lat, lon, elat, elon) < 120:
                        is_dup = True
                        break
                if is_dup:
                    dups += 1
                    continue

                seen_new.append((nn, lat, lon))
                capa, subtipo = map_capa_subtipo(cat, row.get("Subtipo") or "")
                direccion = (row.get("Dirección") or "").strip()
                if direccion == "Dirección no especificada":
                    direccion = ""
                web = (row.get("Enlace_Reserva") or "").strip()
                if not web.startswith(("http://", "https://")):
                    web = ""

                to_insert.append({
                    "capa": capa,
                    "subtipo": subtipo,
                    "nombre": nom,
                    "sestiere_oficial": (row.get("Sestiere_Oficial") or row.get("Isla") or "").strip() or None,
                    "direccion": direccion or None,
                    "latitud": lat,
                    "longitud": lon,
                    "geom": f"SRID=4326;POINT({lon} {lat})",
                    "enlace_reserva": web or None,
                    "fuente": (row.get("Fuente") or "").strip() or f"MiaVenice {fn}",
                })

    DRY_OUT.write_text(json.dumps(to_insert, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saltados Transporte: {skip_trans} | Duplicados: {dups} | Nuevos a insertar: {len(to_insert)}")
    print("Desglose por capa:", Counter(x["capa"] for x in to_insert))
    print("Desglose por sestiere:", Counter(x["sestiere_oficial"] for x in to_insert))

    inserted = 0
    for i in range(0, len(to_insert), 50):
        chunk = to_insert[i : i + 50]
        r = requests.post(
            f"{url}/rest/v1/lugares",
            headers={**headers, "Prefer": "return=minimal"},
            json=chunk,
            timeout=30,
        )
        if not r.ok:
            raise RuntimeError(f"Batch {i} error {r.status_code}: {r.text}")
        inserted += len(chunk)

    print(f"Insertados con exito en Supabase: {inserted}")


if __name__ == "__main__":
    main()
