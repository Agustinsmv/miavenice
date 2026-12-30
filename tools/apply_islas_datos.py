"""Incorpora registros nuevos deduplicados de los CSV de islas
(Murano, Burano, Lido, Torcello, Pellestrina) en `public.lugares`.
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
DRY_OUT = Path(r"C:\MiaVenice\Documentos\islas_insert_dryrun.json")

ISLAND_FILES = [
    "Murano_RAW_DATA.csv",
    "Burano_RAW.csv",
    "Lido_RAW.csv",
    "Torcello_RAW.csv",
    "Pellestrina_RAW.csv",
]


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
    sl = s.lower()

    if c == "Artigianato":
        return "comercio_turismo", "Artesanía y cristal"
    if c == "Commercio":
        if any(k in sl for k in ["aliment", "pan", "frutt", "pasticc", "gelat", "supermerc"]):
            return "comercio_turismo", "Alimentación"
        return "comercio_turismo", "Tiendas y compras"
    if c == "Ristorazione":
        return "gastronomia", s or "Restaurante"
    if c == "Ospitalità":
        if "camp" in sl:
            return "alojamiento", "Camping"
        if "b&b" in sl or "bed" in sl or "guest" in sl:
            return "alojamiento", "B&B / Casa de huéspedes"
        if "apart" in sl:
            return "alojamiento", "Apartamento"
        if "hostal" in sl or "hostel" in sl:
            return "alojamiento", "Hostal"
        return "alojamiento", "Hotel"
    if c == "Spiaggia":
        return "jardines", "Playa"
    if c in ("Cultura", "Religione", "Turismo"):
        return "patrimonio", s or c
    if c in ("Sport", "Salute", "Industria"):
        return "comercio_turismo", "Servicios de barrio"
    return "patrimonio", s or "Lugar de interés"


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    # Descargar lugares existentes en islas (Murano, Burano, Torcello, Lido, Pellestrina)
    existing: list[dict] = []
    offset = 0
    while True:
        r = requests.get(
            f"{url}/rest/v1/lugares",
            params={
                "select": "id,nombre,capa,latitud,longitud",
                "limit": "1000",
                "offset": str(offset),
            },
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

    print(f"Total lugares existentes en Supabase: {len(existing)}")

    # Filtrar existentes con coordenadas válidas para acelerar cruce
    ex_geo = [
        (norm(x.get("nombre")), float(x["latitud"]), float(x["longitud"]))
        for x in existing
        if x.get("latitud") is not None and x.get("longitud") is not None
    ]

    to_insert: list[dict] = []
    dups = 0
    skipped_transport = 0
    seen_new: list[tuple[str, float, float]] = []

    for fn in ISLAND_FILES:
        p = CSV_DIR / fn
        with open(p, encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                cat = (row.get("Categoría") or "").strip()
                if cat == "Trasporti":
                    skipped_transport += 1
                    continue
                lat_s = (row.get("Latitud") or "").strip()
                lon_s = (row.get("Longitud") or "").strip()
                nom = (row.get("Nombre") or "").strip()
                if not lat_s or not lon_s or not nom:
                    continue
                lat, lon = float(lat_s), float(lon_s)
                nn = norm(nom)

                is_dup = False
                for en, elat, elon in ex_geo + seen_new:
                    if nn and en and (nn == en or nn in en or en in nn):
                        if haversine(lat, lon, elat, elon) < 120:
                            is_dup = True
                            break
                if is_dup:
                    dups += 1
                    continue

                seen_new.append((nn, lat, lon))
                capa, subtipo = map_capa_subtipo(cat, row.get("Subtipo") or "")
                isla = (row.get("Isla") or row.get("Sestiere") or "").strip()
                direccion = (row.get("Dirección") or "").strip() or None
                horario = (row.get("Horario") or "").strip() or None
                nota = (row.get("Notas_Historicas") or "").strip() or None
                web = (row.get("Enlace_Reserva") or "").strip() or None
                if web and not web.startswith(("http://", "https://")):
                    web = None

                to_insert.append({
                    "capa": capa,
                    "subtipo": subtipo,
                    "nombre": nom,
                    "sestiere_oficial": isla or None,
                    "direccion": direccion,
                    "latitud": lat,
                    "longitud": lon,
                    "geom": f"SRID=4326;POINT({lon} {lat})",
                    "horario": horario,
                    "enlace_reserva": web,
                    "fuente": (row.get("Fuente") or "").strip() or f"MiaVenice {fn}",
                    "notas_historicas": nota,
                })

    DRY_OUT.write_text(json.dumps(to_insert, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saltados Trasporti: {skipped_transport} | Duplicados: {dups} | Nuevos a insertar: {len(to_insert)}")
    print("Desglose por capa:", Counter(x["capa"] for x in to_insert))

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
