#!/usr/bin/env python3
"""
Importación por lotes (UPSERT por `ck_id`) de `altars_final_supabase.csv`
hacia `public.altars` en Supabase.

Por defecto corre en `--dry-run` (solo calcula lotes y valida).
Usa `--apply` para escribir en Supabase usando SUPABASE_URL y
SUPABASE_SERVICE_ROLE_KEY desde entorno o `scripts/.env`.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CSV_PATH = Path(r"C:\MiaVenice\Documentos\altars_final_supabase.csv")
ENV_PATH = Path(__file__).resolve().parent.parent / "scripts" / ".env"
BATCH_SIZE = 50


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def load_supabase_creds() -> tuple[str, str]:
    env: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    url = os.environ.get("SUPABASE_URL") or env.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or env.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        raise RuntimeError("Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en entorno o scripts/.env")
    return url, key


def to_bool(val: Any) -> bool:
    return str(val or "").strip().lower() in {"1", "true", "t", "yes"}


def to_float_or_none(val: Any) -> float | None:
    s = str(val or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def map_row(raw: dict[str, str]) -> dict[str, Any]:
    return {
        "ck_id": raw["ck_id"],
        "pvid": raw["PVID"],
        "rizzi_code": raw.get("rizzi_code") or None,
        "wiki_friendly_title": raw.get("wiki_friendly_title") or None,
        "lat_num": to_float_or_none(raw.get("lat_num")),
        "lng_num": to_float_or_none(raw.get("lng_num")),
        "coord_origen": raw.get("coord_origen") or None,
        "coord_aproximada": to_bool(raw.get("coord_aproximada")),
        "coord_nota": raw.get("coord_nota") or None,
        "sestiere": raw.get("sestiere") or None,
        "parish": raw.get("parish") or None,
        "street": raw.get("street") or None,
        "street_address": raw.get("street_address") or None,
        "location_italian": raw.get("location_italian") or None,
        "subtype": raw.get("subtype") or None,
        "material": raw.get("material") or None,
        "approximate_year": raw.get("approximate_year") or None,
        "height_cm": raw.get("height_cm") or None,
        "width_cm": raw.get("width_cm") or None,
        "general_subject": raw.get("general_subject") or None,
        "specific_subject": raw.get("specific_subject") or None,
        "description_italian": raw.get("description_italian") or None,
        "additional_notes_italian": raw.get("additional_notes_italian") or None,
        "bibliography_italian": raw.get("bibliography_italian") or None,
        "texto_limpio_ficha": raw.get("texto_limpio_ficha") or None,
        "image_url": raw.get("image_url") or None,
        "image_url_segura": raw.get("image_url_segura") or None,
        "image_url_estado": raw.get("image_url_estado") or None,
        "missing_in_1987": raw.get("missing_in_1987") or None,
        "missing_in_2000": raw.get("missing_in_2000") or None,
        "desaparecida_en_2000": to_bool(raw.get("desaparecida_en_2000")),
        "texto_con_incidencias": to_bool(raw.get("texto_con_incidencias")),
        "texto_es": raw.get("texto_es") or None,
        "texto_en": raw.get("texto_en") or None,
        "traduccion_estado": raw.get("traduccion_estado") or None,
        "traduccion_revisada": to_bool(raw.get("traduccion_revisada")),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa altars_final_supabase.csv a public.altars.")
    parser.add_argument("--apply", action="store_true", help="Ejecuta el upsert real en Supabase.")
    args = parser.parse_args()

    if not CSV_PATH.exists():
        raise FileNotFoundError(f"No se encontró {CSV_PATH}")

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        payload_rows = [map_row(r) for r in csv.DictReader(fh)]

    batches = [payload_rows[i : i + BATCH_SIZE] for i in range(0, len(payload_rows), BATCH_SIZE)]
    print(f"=== IMPORT ALTARS SUPABASE ({'APPLY' if args.apply else 'DRY-RUN'}) ===")
    print(f"Total registros: {len(payload_rows)} | Lotes de {BATCH_SIZE}: {len(batches)}")

    if not args.apply:
        print("Modo dry-run: ejecuta create_altars_table.sql en Supabase y luego usa --apply.")
        return

    url, key = load_supabase_creds()
    upserted = 0
    for idx, chunk in enumerate(batches, start=1):
        req = urllib.request.Request(
            f"{url}/rest/v1/altars?on_conflict=ck_id",
            data=json.dumps(chunk).encode("utf-8"),
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=minimal",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, context=get_ssl_context(), timeout=25):
                upserted += len(chunk)
                print(f"  Lote {idx}/{len(batches)} OK ({len(chunk)} filas)")
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Error HTTP {err.code} en lote {idx}: {body}") from err

    print(f"Upsert completado en public.altars: {upserted} filas.")


if __name__ == "__main__":
    main()
