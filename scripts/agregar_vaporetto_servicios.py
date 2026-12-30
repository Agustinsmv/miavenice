#!/usr/bin/env python3
"""
Añade de forma idempotente las paradas de Vaporetto desde C:\\MiaVenice\\vaporeto\\stops.txt
como categoría 'vaporetto' en C:\\MiaVenice\\web\\data\\servicios_venecia.json,
manteniendo intactos los registros existentes.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
STOPS_TXT_PATH = ROOT_DIR / "vaporeto" / "stops.txt"
TARGET_JSON_PATH = ROOT_DIR / "web" / "data" / "servicios_venecia.json"


def detect_vaporetto_zone(stop_name: str, lat: float, lon: float) -> str:
    name_l = stop_name.lower()

    if any(k in name_l for k in ("fusina", "chioggia", "san giuliano", "s.giuliano", "aeroporto", "tessera", "mestre", "marghera")):
        return "tierra_firme"

    if any(
        k in name_l
        for k in (
            "lido",
            "murano",
            "burano",
            "torcello",
            "pellestrina",
            "s.erasmo",
            "sant'erasmo",
            "mazzorbo",
            "certosa",
            "vignole",
            "s.nicol",
            "s. nicolo",
            "san nicol",
            "s.lazzaro",
            "s.servolo",
            "s. servolo",
            "s.clemente",
            "s.maria del mare",
            "alberoni",
            "malamocco",
            "punta sabbioni",
            "treporti",
            "chioggia",
        )
    ):
        return "islas"

    if 45.418 <= lat <= 45.450 and 12.300 <= lon <= 12.365:
        return "centro_historico"

    if lon >= 12.300 and 45.20 <= lat <= 45.51:
        return "islas"

    return "tierra_firme"


def load_vaporetto_stops(stops_path: Path) -> list[dict[str, Any]]:
    if not stops_path.exists():
        raise FileNotFoundError(f"No se encontró stops.txt en: {stops_path}")

    records: list[dict[str, Any]] = []
    with stops_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            stop_id = str(row.get("stop_id") or "").strip()
            stop_name = str(row.get("stop_name") or "").strip()
            if not stop_id or not stop_name:
                continue
            try:
                lat = round(float(str(row.get("stop_lat") or "").strip()), 6)
                lon = round(float(str(row.get("stop_lon") or "").strip()), 6)
            except ValueError:
                continue

            zona = detect_vaporetto_zone(stop_name, lat, lon)
            records.append(
                {
                    "id": f"gtfs-stop-{stop_id}",
                    "nombre": stop_name,
                    "categoria": "vaporetto",
                    "subtipo": "embarcadero",
                    "zona": zona,
                    "lat": lat,
                    "lon": lon,
                    "direccion": None,
                    "horario_nota": None,
                    "fuente": "ACTV / GTFS oficial",
                    "verified": True,
                    "audit_flags": [],
                }
            )
    return records


def main() -> None:
    if not TARGET_JSON_PATH.exists():
        raise FileNotFoundError(f"No se encontró el archivo destino: {TARGET_JSON_PATH}")

    existing: list[dict[str, Any]] = json.loads(TARGET_JSON_PATH.read_text(encoding="utf-8"))
    existing_ids = {str(r.get("id")) for r in existing if r.get("id")}

    vaporetto_stops = load_vaporetto_stops(STOPS_TXT_PATH)
    added: list[dict[str, Any]] = []
    skipped = 0

    for stop in vaporetto_stops:
        if stop["id"] in existing_ids:
            skipped += 1
            continue
        added.append(stop)
        existing_ids.add(stop["id"])

    merged = existing + added
    TARGET_JSON_PATH.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    by_zone = {"centro_historico": 0, "islas": 0, "tierra_firme": 0}
    for s in added:
        z = s.get("zona", "tierra_firme")
        by_zone[z] = by_zone.get(z, 0) + 1

    print(f"=== Ingesta Vaporetto en {TARGET_JSON_PATH.name} ===")
    print(f"  Existentes conservados : {len(existing)}")
    print(f"  Leídas desde stops.txt : {len(vaporetto_stops)}")
    print(f"  Nuevas añadidas        : {len(added)}")
    print(f"  Omitidas por ID        : {skipped}")
    print(
        f"  Por zona (añadidas)    : centro_historico={by_zone['centro_historico']}, "
        f"islas={by_zone['islas']}, tierra_firme={by_zone['tierra_firme']}"
    )
    print(f"  Total final            : {len(merged)}")


if __name__ == "__main__":
    main()
