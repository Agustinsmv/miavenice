#!/usr/bin/env python3
"""
Actualiza en Supabase (`public.lugares`) únicamente las filas de `patrimonio`
con `confianza == "alta"` desde `C:\\MiaVenice\\tools\\out\\patrimonio_196_preview.json`.

Reglas de seguridad:
- Solo escribe `notas_historicas` si el campo actual en Supabase está vacío/NULL
  y el preview trae una nota válida.
- Solo escribe `enlace_reserva` si el campo actual está vacío/NULL/"No disponible"
  y el preview trae una web válida (o normaliza a minúsculas/https:// si ya existía
  una URL válida en mayúsculas).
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
PREVIEW_PATH = TOOLS_DIR / "out" / "patrimonio_196_preview.json"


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


def normalize_url(raw_url: Any) -> str | None:
    if raw_url is None:
        return None
    val = str(raw_url).strip()
    if not val or val.lower() in {"no disponible", "n/a", "null", "none", "-"}:
        return None
    if val.startswith(("HTTP://", "HTTPS://")):
        return val.lower()
    if val.upper().startswith("WWW."):
        return f"https://{val.lower()}"
    if val.startswith(("http://", "https://")):
        return val
    if "." in val and " " not in val:
        return f"https://{val.lower()}"
    return None


def is_empty_or_unavailable(val: Any) -> bool:
    if val is None:
        return True
    s = str(val).strip()
    return not s or s.lower() in {"no disponible", "n/a", "null", "none", "-"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Aplica enriquecimiento de confianza ALTA en public.lugares.")
    parser.add_argument("--dry-run", action="store_true", help="Simula los PATCH sin escribir en Supabase.")
    args = parser.parse_args()

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    if not PREVIEW_PATH.exists():
        raise FileNotFoundError(f"No se encontró {PREVIEW_PATH}")

    preview = json.loads(PREVIEW_PATH.read_text(encoding="utf-8"))
    high_items = [p for p in preview if str(p.get("confianza") or "").strip().lower() == "alta"]

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    updated_rows = 0
    updated_notes = 0
    updated_webs = 0
    skipped_unchanged = 0
    errors = 0

    print(f"Filas ALTA en preview: {len(high_items)} (dry_run={args.dry_run})")

    for item in high_items:
        row_id = item["id"]
        prop = item.get("propuesta") or {}
        prop_notes = str(prop.get("notas_historicas") or "").strip() or None
        prop_web = normalize_url(prop.get("enlace_reserva"))

        select_url = f"{supabase_url}/rest/v1/lugares?id=eq.{row_id}&select=id,notas_historicas,enlace_reserva"
        try:
            current_list = request_json(select_url, headers=headers, method="GET")
            if not current_list:
                skipped_unchanged += 1
                continue
            current = current_list[0]
        except Exception as err:
            print(f"  [ERROR GET id={row_id}] {err}")
            errors += 1
            continue

        patch_payload: dict[str, Any] = {}

        if is_empty_or_unavailable(current.get("notas_historicas")) and prop_notes:
            patch_payload["notas_historicas"] = prop_notes

        curr_web_raw = current.get("enlace_reserva")
        if is_empty_or_unavailable(curr_web_raw):
            if prop_web:
                patch_payload["enlace_reserva"] = prop_web
        else:
            curr_web_norm = normalize_url(curr_web_raw)
            if curr_web_norm and curr_web_norm != str(curr_web_raw).strip():
                patch_payload["enlace_reserva"] = curr_web_norm

        if not patch_payload:
            skipped_unchanged += 1
            continue

        if not args.dry_run:
            patch_url = f"{supabase_url}/rest/v1/lugares?id=eq.{row_id}"
            try:
                request_json(patch_url, headers=headers, method="PATCH", body=patch_payload)
            except Exception as err:
                print(f"  [ERROR PATCH id={row_id}] {err}")
                errors += 1
                continue

        updated_rows += 1
        if "notas_historicas" in patch_payload:
            updated_notes += 1
        if "enlace_reserva" in patch_payload:
            updated_webs += 1

    print("\n=== RESUMEN APLICACIÓN PATRIMONIO (ALTA) ===")
    print(f"  Filas ALTA evaluadas      : {len(high_items)}")
    print(f"  Filas actualizadas        : {updated_rows}")
    print(f"  notas_historicas escritas : {updated_notes}")
    print(f"  enlace_reserva escritos   : {updated_webs}")
    print(f"  Sin cambios / omitidas    : {skipped_unchanged}")
    print(f"  Errores                   : {errors}")


if __name__ == "__main__":
    main()
