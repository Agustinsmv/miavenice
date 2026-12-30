#!/usr/bin/env python3
"""
Aplica en Supabase (`public.lugares`) los 8 aciertos confirmados desde
`C:\\MiaVenice\\tools\\patrimonio_rescue_preview.json`:
  - 4 MEDIA confirmadas: 9462, 9476, 9621, 9626
  - 4 SIN MATCH rescatadas: 9499, 9502, 9503, 9504

Reglas:
- Escribe `notas_historicas` solo si está vacía/NULL en Supabase.
- Escribe/normaliza `enlace_reserva` solo si está vacío/NULL/"No disponible"
  (o normaliza URL existente en mayúsculas).
- Actualiza `latitud`, `longitud` y `geom` en Torcello (9503, 9504) porque las
  coordenadas actuales caían en el agua (~1,38 km al sur), manteniendo Lido (9499, 9502)
  que ya tiene mayor precisión en Lungomare Marconi.
- Deja preparada la geocodificación y enriquecimiento de la fila 9938
  (Fondazione Giorgio Cini -> Q1435690) para aplicarla con `--include-9938`.
"""

from __future__ import annotations

import argparse
import json
import ssl
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
ENV_PATH = ROOT_DIR / "scripts" / ".env"
RESCUE_PREVIEW_PATH = TOOLS_DIR / "patrimonio_rescue_preview.json"

TARGET_IDS = {9462, 9476, 9621, 9626, 9499, 9502, 9503, 9504}

# Coordenadas verificadas de Wikidata para corregir las aproximadas de Torcello
TORCELLO_COORDS: dict[int, tuple[float, float]] = {
    9503: (45.4982, 12.4193),  # Q1149886 Basilica di Santa Maria Assunta
    9504: (45.4985, 12.4187),  # Q17199095 Museo provinciale di Torcello
}

# Datos preparados para la fila 9938 (Fondazione Giorgio Cini - Q1435690)
CINI_9938_PREPARED = {
    "id": 9938,
    "wikidata_id": "Q1435690",
    "latitud": 45.42872,
    "longitud": 12.34297,
    "geom": "SRID=4326;POINT(12.34297 45.42872)",
    "enlace_reserva": "https://www.cini.it",
    "isla": "San Giorgio Maggiore",
}


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def request_json(
    url: str,
    headers: dict[str, str],
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = get_ssl_context()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else None
        raise


def is_empty_or_unavailable(val: Any) -> bool:
    if val is None:
        return True
    s = str(val).strip()
    return not s or s.lower() in {"no disponible", "n/a", "null", "none", "-"}


def normalize_url(raw_url: Any) -> str | None:
    if is_empty_or_unavailable(raw_url):
        return None
    val = str(raw_url).strip()
    if val.startswith(("HTTP://", "HTTPS://")):
        return val.lower()
    if val.upper().startswith("WWW."):
        return f"https://{val.lower()}"
    if val.startswith(("http://", "https://")):
        return val
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Aplica los 8 rescates confirmados de patrimonio en Supabase.")
    parser.add_argument("--dry-run", action="store_true", help="Simula sin escribir en Supabase.")
    parser.add_argument("--include-9938", action="store_true", help="Aplica también la geocodificación preparada de la fila 9938.")
    args = parser.parse_args()

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    rescue_data = json.loads(RESCUE_PREVIEW_PATH.read_text(encoding="utf-8"))
    candidates = [
        item
        for item in (rescue_data.get("media_confirmadas", []) + rescue_data.get("rescate_sin_match", []))
        if item.get("id") in TARGET_IDS
    ]

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    updated = 0
    for item in candidates:
        rid = item["id"]
        select_url = f"{supabase_url}/rest/v1/lugares?id=eq.{rid}&select=id,nombre,latitud,longitud,notas_historicas,enlace_reserva"
        current_list = request_json(select_url, headers=headers, method="GET")
        if not current_list:
            print(f"  [OMITIDA id={rid}] No encontrada en Supabase.")
            continue
        current = current_list[0]

        patch: dict[str, Any] = {}
        prop_notes = str(item.get("notas_historicas_propuestas") or "").strip() or None
        prop_web = normalize_url(item.get("enlace_reserva_propuesta"))

        if is_empty_or_unavailable(current.get("notas_historicas")) and prop_notes:
            patch["notas_historicas"] = prop_notes

        curr_web = current.get("enlace_reserva")
        if is_empty_or_unavailable(curr_web):
            if prop_web:
                patch["enlace_reserva"] = prop_web
        else:
            norm = normalize_url(curr_web)
            if norm and norm != str(curr_web).strip():
                patch["enlace_reserva"] = norm

        if rid in TORCELLO_COORDS:
            new_lat, new_lon = TORCELLO_COORDS[rid]
            patch["latitud"] = new_lat
            patch["longitud"] = new_lon
            patch["geom"] = f"SRID=4326;POINT({new_lon} {new_lat})"

        if not patch:
            print(f"  [SIN CAMBIOS id={rid}] {current.get('nombre')}")
            continue

        if not args.dry_run:
            patch_url = f"{supabase_url}/rest/v1/lugares?id=eq.{rid}"
            request_json(patch_url, headers=headers, method="PATCH", body=patch)

        updated += 1
        print(f"  [ACTUALIZADA id={rid}] {current.get('nombre')} -> campos: {sorted(patch.keys())}")

    if args.include_9938:
        patch_9938 = {
            "latitud": CINI_9938_PREPARED["latitud"],
            "longitud": CINI_9938_PREPARED["longitud"],
            "geom": CINI_9938_PREPARED["geom"],
            "enlace_reserva": CINI_9938_PREPARED["enlace_reserva"],
            "isla": CINI_9938_PREPARED["isla"],
        }
        if not args.dry_run:
            request_json(f"{supabase_url}/rest/v1/lugares?id=eq.9938", headers=headers, method="PATCH", body=patch_9938)
        print(f"  [ACTUALIZADA id=9938] Fondazione Giorgio Cini -> campos: {sorted(patch_9938.keys())}")
    else:
        print(f"\n[PREPARADA id=9938] Fondazione Giorgio Cini (ejecutar con --include-9938 para aplicar): {CINI_9938_PREPARED}")

    print(f"\nTotal filas confirmadas actualizadas: {updated} / {len(candidates)}")


if __name__ == "__main__":
    main()
