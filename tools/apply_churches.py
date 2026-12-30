#!/usr/bin/env python3
"""
Aplica `C:\\MiaVenice\\tools\\churches_translated_es.json` sobre `public.lugares`
(capa = 'patrimonio') en Supabase.

Por defecto se ejecuta en modo DRY-RUN (sin escribir en Supabase).
Usa `--apply` para ejecutar los UPDATE e INSERT reales.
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
INPUT_JSON_PATH = TOOLS_DIR / "churches_translated_es.json"

SESTIERI_SET = {"Cannaregio", "Castello", "Dorsoduro", "San Marco", "San Polo", "Santa Croce", "Giudecca"}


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
    parser = argparse.ArgumentParser(description="Aplica iglesias traducidas (Grupo A UPDATE, Grupo C INSERT).")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Ejecuta los cambios reales en Supabase (sin este flag solo hace dry-run).",
    )
    args = parser.parse_args()
    dry_run = not args.apply

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    records = json.loads(INPUT_JSON_PATH.read_text(encoding="utf-8"))

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    # Cargar nombres existentes de patrimonio para evitar duplicados al insertar Grupo C
    existing_all = request_json(
        f"{supabase_url}/rest/v1/lugares?capa=eq.patrimonio&select=id,nombre,latitud,longitud&limit=2000",
        headers=headers,
        method="GET",
    )
    existing_names = {str(r.get("nombre") or "").strip().lower() for r in existing_all}

    updates_planned = 0
    inserts_planned = 0
    skipped = 0

    print(f"Modo: {'DRY-RUN (sin escritura)' if dry_run else 'APPLY (escritura real)'}")

    for rec in records:
        grupo = rec.get("grupo")
        if grupo == "A_faltan_datos" and rec.get("supabase_id"):
            sid = rec["supabase_id"]
            curr_list = request_json(
                f"{supabase_url}/rest/v1/lugares?id=eq.{sid}&select=id,nombre,latitud,longitud,isla,notas_historicas",
                headers=headers,
                method="GET",
            )
            if not curr_list:
                skipped += 1
                continue
            curr = curr_list[0]
            patch: dict[str, Any] = {}
            if is_empty(curr.get("notas_historicas")) and rec.get("notas_historicas"):
                patch["notas_historicas"] = rec["notas_historicas"]
            if (curr.get("latitud") is None or curr.get("longitud") is None) and rec.get("lat") is not None and rec.get("lng") is not None:
                patch["latitud"] = rec["lat"]
                patch["longitud"] = rec["lng"]
                patch["geom"] = f"SRID=4326;POINT({rec['lng']} {rec['lat']})"
            if is_empty(curr.get("isla")) and rec.get("island") and rec["island"] not in SESTIERI_SET:
                patch["isla"] = rec["island"]

            if not patch:
                skipped += 1
                continue

            if not dry_run:
                request_json(
                    f"{supabase_url}/rest/v1/lugares?id=eq.{sid}",
                    headers=headers,
                    method="PATCH",
                    body=patch,
                )
            updates_planned += 1
            print(f"  [UPDATE id={sid}] {curr.get('nombre')} -> {sorted(patch.keys())}")

        elif grupo == "C_nueva_candidata":
            lat, lng = rec.get("lat"), rec.get("lng")
            if lat is None or lng is None:
                skipped += 1
                print(f"  [OMITIDA sin coords] {rec.get('nombre')}")
                continue

            nombre = str(rec.get("nombre") or "").strip()
            if nombre.lower() in existing_names:
                skipped += 1
                print(f"  [OMITIDA duplicada] {nombre}")
                continue

            island = str(rec.get("island") or "").strip()
            sestiere = island if island in SESTIERI_SET else island
            isla_val = None if island in SESTIERI_SET else (island or None)

            insert_payload = {
                "capa": "patrimonio",
                "categoria": "Place_of_worship",
                "subtipo": rec.get("subtipo") or "Iglesia",
                "publico": "todos",
                "nombre": nombre,
                "direccion": island or "Venezia",
                "sestiere": sestiere or "Venezia",
                "sestiere_oficial": sestiere or "Venezia",
                "isla": isla_val,
                "latitud": lat,
                "longitud": lng,
                "geom": f"SRID=4326;POINT({lng} {lat})",
                "notas_historicas": rec.get("notas_historicas"),
                "fuente": "churches.csv",
                "verificado": True,
            }

            if not dry_run:
                request_json(
                    f"{supabase_url}/rest/v1/lugares",
                    headers=headers,
                    method="POST",
                    body=insert_payload,
                )
                existing_names.add(nombre.lower())
            inserts_planned += 1
            print(f"  [INSERT] {nombre} ({island}, {lat}, {lng})")
        else:
            skipped += 1

    print("\n=== RESUMEN apply_churches.py ===")
    print(f"  UPDATEs (Grupo A) : {updates_planned}")
    print(f"  INSERTs (Grupo C) : {inserts_planned}")
    print(f"  Omitidas          : {skipped}")


if __name__ == "__main__":
    main()
