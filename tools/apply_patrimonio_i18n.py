#!/usr/bin/env python3
"""
Aplica `C:\\MiaVenice\\tools\\out\\patrimonio_i18n_borrador.json` en `public.lugares`:
  - Actualiza `notas_historicas`, `notas_historicas_it` y `notas_historicas_en`
    exclusivamente para las 204 filas del borrador.
  - Verifica explícitamente que ninguna de las 23 filas con `notas_historicas IS NULL`
    se modifica.

Por defecto se ejecuta en `--dry-run` (usa `--apply` para escritura real).
"""

from __future__ import annotations

import argparse
import json
import ssl
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
ENV_PATH = ROOT_DIR / "scripts" / ".env"
DRAFT_PATH = TOOLS_DIR / "out" / "patrimonio_i18n_borrador.json"


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def request_json(url: str, headers: dict[str, str], method: str = "GET", body: dict[str, Any] | None = None) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Aplica notas multiidioma ES/IT/EN de patrimonio.")
    parser.add_argument("--apply", action="store_true", help="Ejecuta los PATCH reales en Supabase.")
    args = parser.parse_args()
    dry_run = not args.apply

    env = load_env(ENV_PATH)
    sb_url = env["SUPABASE_URL"]
    sb_key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": sb_key,
        "Authorization": f"Bearer {sb_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    draft = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
    draft_ids = {item["id"] for item in draft}

    # Confirmar que las filas NULL en Supabase quedan fuera del lote
    null_rows = request_json(
        f"{sb_url}/rest/v1/lugares?capa=eq.patrimonio&publico=eq.todos&or=(notas_historicas.is.null,notas_historicas.eq.)&select=id&limit=500",
        headers=headers,
        method="GET",
    ) or []
    null_ids = {r["id"] for r in null_rows}
    overlap = draft_ids & null_ids
    if overlap:
        raise RuntimeError(f"Error de seguridad: hay filas NULL en el borrador: {sorted(overlap)}")

    by_lang: Counter[str] = Counter()
    applied = 0

    for item in draft:
        by_lang[item["idioma_origen"]] += 1
        if not dry_run:
            patch = {
                "notas_historicas": item["notas_historicas"],
                "notas_historicas_it": item["notas_historicas_it"],
                "notas_historicas_en": item["notas_historicas_en"],
            }
            request_json(
                f"{sb_url}/rest/v1/lugares?id=eq.{item['id']}",
                headers=headers,
                method="PATCH",
                body=patch,
            )
        applied += 1

    print(f"=== {'DRY-RUN' if dry_run else 'APPLY'} apply_patrimonio_i18n ===")
    print(f"  Total filas en borrador      : {applied}")
    print(f"  Por idioma origen            : {dict(by_lang)}")
    print(f"  Filas NULL actuales intactas : {len(null_ids)} (solapamiento: {len(overlap)})")

    for target_lang in ("es", "it", "en"):
        ex = next((x for x in draft if x["idioma_origen"] == target_lang), None)
        if ex:
            print(f"\nEjemplo origen [{target_lang}] id={ex['id']} ({ex['nombre']}):")
            print(f"  ES: {ex['notas_historicas'][:140]}")
            print(f"  IT: {ex['notas_historicas_it'][:140]}")
            print(f"  EN: {ex['notas_historicas_en'][:140]}")


if __name__ == "__main__":
    main()
