#!/usr/bin/env python3
"""
Aplica en `public.lugares` los enlaces de Wikidata/Wikipedia generados en
`patrimonio_wikipedia_dryrun.json`, SIN tocar `enlace_reserva`.

Reglas:
- Filtra únicamente filas con `confianza == "high"` y al menos una URL de
  Wikipedia no nula (`wikipedia_it`, `wikipedia_es` o `wikipedia_en`).
- Por defecto se ejecuta en modo dry-run (solo lectura / simulación).
- Solo escribe en Supabase si se pasa `--apply`.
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

CANDIDATE_JSON_PATHS = [
    TOOLS_DIR / "out" / "patrimonio_wikipedia_dryrun.json",
    TOOLS_DIR / "patrimonio_wikipedia_dryrun.json",
]


def resolve_input_path() -> Path:
    for p in CANDIDATE_JSON_PATHS:
        if p.exists():
            return p
    raise FileNotFoundError(
        "No se encontró patrimonio_wikipedia_dryrun.json en "
        + ", ".join(str(p) for p in CANDIDATE_JSON_PATHS)
    )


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


def patch_row(
    supabase_url: str,
    service_key: str,
    row_id: int,
    payload: dict[str, Any],
) -> None:
    url = f"{supabase_url}/rest/v1/lugares?id=eq.{row_id}"
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method="PATCH")
    ctx = get_ssl_context()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=20):
            return
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=20):
                return
        raise


def build_payload(item: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for col in ("wikidata_qid", "wikipedia_it", "wikipedia_es", "wikipedia_en"):
        val = item.get(col)
        if isinstance(val, str):
            val = val.strip() or None
        if val is not None:
            payload[col] = val
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Aplica wikidata_qid y wikipedia_{it,es,en} en public.lugares (sin tocar enlace_reserva)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Ejecuta los PATCH reales en Supabase. Sin este flag corre en dry-run.",
    )
    args = parser.parse_args()

    input_path = resolve_input_path()
    rows = json.loads(input_path.read_text(encoding="utf-8"))

    eligible: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for item in rows:
        if str(item.get("confianza") or "").strip().lower() != "high":
            continue
        has_wiki = any(
            bool(str(item.get(k) or "").strip())
            for k in ("wikipedia_it", "wikipedia_es", "wikipedia_en")
        )
        if not has_wiki:
            continue
        payload = build_payload(item)
        if payload:
            eligible.append((item, payload))

    counts = {
        "total_borrador": len(rows),
        "elegibles_high_con_wiki": len(eligible),
        "wikidata_qid": sum(1 for _, p in eligible if "wikidata_qid" in p),
        "wikipedia_it": sum(1 for _, p in eligible if "wikipedia_it" in p),
        "wikipedia_es": sum(1 for _, p in eligible if "wikipedia_es" in p),
        "wikipedia_en": sum(1 for _, p in eligible if "wikipedia_en" in p),
    }

    mode_label = "APPLY (ESCRITURA REAL)" if args.apply else "DRY-RUN (SOLO LECTURA)"
    print(f"=== {mode_label} ===")
    print(f"Fuente JSON: {input_path}")
    print(f"Total registros en borrador: {counts['total_borrador']}")
    print(f"Filas elegibles (confianza == 'high' y >=1 Wikipedia): {counts['elegibles_high_con_wiki']}")
    print(
        "Campos a rellenar (sin tocar enlace_reserva): "
        f"wikidata_qid={counts['wikidata_qid']}, "
        f"wikipedia_it={counts['wikipedia_it']}, "
        f"wikipedia_es={counts['wikipedia_es']}, "
        f"wikipedia_en={counts['wikipedia_en']}"
    )

    print("\n=== 3 EJEMPLOS ===")
    for item, payload in eligible[:3]:
        print(
            f"- id={item['id']} | {item['nombre']} | "
            f"payload={json.dumps(payload, ensure_ascii=False)}"
        )

    if not args.apply:
        print("\nModo dry-run activo: no se ha escrito nada en Supabase.")
        return

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    updated = 0
    for item, payload in eligible:
        patch_row(supabase_url, service_key, int(item["id"]), payload)
        updated += 1

    print(f"\nActualización completada en Supabase: {updated} filas actualizadas.")


if __name__ == "__main__":
    main()
