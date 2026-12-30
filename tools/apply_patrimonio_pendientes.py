#!/usr/bin/env python3
"""
Cierre de pendientes de `public.lugares` (`capa = 'patrimonio'`, `publico = 'todos'`):
1. Aplica `notas_historicas` verificadas desde `tools/out/patrimonio_62_notas.json`
   (solo donde el campo actual esté vacío/NULL y el JSON traiga nota no nula).
2. Inserta las iglesias verificadas de `tools/out/churches_burano_mazzorbo_plan.json`
   que tengan coordenadas válidas dentro de Burano/Mazzorbo (`verificado_en_osm == True`).

Por defecto se ejecuta en `--dry-run` (usa `--apply` para escribir en Supabase).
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
NOTAS_62_PATH = TOOLS_DIR / "out" / "patrimonio_62_notas.json"
CHURCHES_PLAN_PATH = TOOLS_DIR / "out" / "churches_burano_mazzorbo_plan.json"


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


def is_empty(val: Any) -> bool:
    if val is None:
        return True
    s = str(val).strip()
    return not s or s.lower() in {"no disponible", "n/a", "null", "none", "-"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Aplica notas históricas verificadas y altas de Burano/Mazzorbo.")
    parser.add_argument("--apply", action="store_true", help="Ejecuta los cambios reales en Supabase.")
    parser.add_argument(
        "--extra-notes",
        type=Path,
        default=None,
        help="Ruta opcional a un segundo JSON de notas (ej. tools/out/patrimonio_56_fuentes_locales.json).",
    )
    args = parser.parse_args()
    dry_run = not args.apply

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    notas_list = json.loads(NOTAS_62_PATH.read_text(encoding="utf-8"))
    if args.extra_notes:
        extra_list = json.loads(args.extra_notes.read_text(encoding="utf-8"))
        by_id_notes = {item["id"]: item for item in notas_list}
        for ex in extra_list:
            if ex.get("notas_historicas"):
                by_id_notes[ex["id"]] = ex
        notas_list = list(by_id_notes.values())
    churches_plan = json.loads(CHURCHES_PLAN_PATH.read_text(encoding="utf-8"))

    updates = 0
    skipped_null_source = 0
    skipped_already_filled = 0

    print(f"Modo: {'DRY-RUN (sin escritura)' if dry_run else 'APPLY (escritura real)'}")

    for item in notas_list:
        note = str(item.get("notas_historicas") or "").strip()
        if not note:
            skipped_null_source += 1
            continue
        rid = item["id"]
        curr = request_json(
            f"{supabase_url}/rest/v1/lugares?id=eq.{rid}&select=id,nombre,notas_historicas",
            headers=headers,
            method="GET",
        )
        if not curr or not is_empty(curr[0].get("notas_historicas")):
            skipped_already_filled += 1
            continue

        if not dry_run:
            request_json(
                f"{supabase_url}/rest/v1/lugares?id=eq.{rid}",
                headers=headers,
                method="PATCH",
                body={"notas_historicas": note},
            )
        updates += 1
        src_label = item.get("fuente") or item.get("fuente_url_o_catalogo")
        print(f"  [UPDATE id={rid}] {item['nombre']} ({src_label})")

    inserts = 0
    omitted_churches = 0
    existing_pat = request_json(
        f"{supabase_url}/rest/v1/lugares?capa=eq.patrimonio&select=nombre&limit=1000",
        headers=headers,
        method="GET",
    )
    existing_names = {str(r.get("nombre") or "").strip().lower() for r in existing_pat}

    for ch in churches_plan:
        if not ch.get("verificado_en_osm") or ch.get("lat") is None or ch.get("lng") is None:
            omitted_churches += 1
            print(f"  [OMITIDA sin verificación/coords] {ch['nombre']}")
            continue
        if ch["nombre"].strip().lower() in existing_names:
            omitted_churches += 1
            continue
        payload = {
            "capa": "patrimonio",
            "categoria": "Place_of_worship",
            "subtipo": ch["subtipo"],
            "publico": "todos",
            "nombre": ch["nombre"],
            "direccion": ch["island"],
            "sestiere": ch["island"],
            "sestiere_oficial": ch["island"],
            "isla": ch["island"],
            "latitud": ch["lat"],
            "longitud": ch["lng"],
            "geom": f"SRID=4326;POINT({ch['lng']} {ch['lat']})",
            "notas_historicas": ch["notas_historicas"],
            "fuente": "churches.csv / Nominatim",
            "verificado": True,
        }
        if not dry_run:
            request_json(
                f"{supabase_url}/rest/v1/lugares",
                headers=headers,
                method="POST",
                body=payload,
            )
        inserts += 1
        print(f"  [INSERT] {ch['nombre']} ({ch['lat']}, {ch['lng']})")

    print("\n=== RESUMEN apply_patrimonio_pendientes.py ===")
    print(f"  UPDATEs notas verificadas : {updates}")
    print(f"  Omitidas (sin fuente/null): {skipped_null_source}")
    print(f"  Omitidas (ya rellenas)    : {skipped_already_filled}")
    print(f"  INSERTs Burano/Mazzorbo   : {inserts} (omitidas sin verificar: {omitted_churches})")


if __name__ == "__main__":
    main()
