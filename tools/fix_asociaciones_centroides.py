#!/usr/bin/env python3
"""
Limpia coordenadas falsas en `public.lugares` (`capa = 'asociaciones'`, `publico = 'venecianos'`):
  - Las 8 filas fuera del bbox del Comune di Venezia.
  - Los clusters de centroides falsos (`>= 5` filas en la misma coordenada con
    `>= 4` direcciones distintas), excluyendo edificios compartidos reales
    y sedes cívicas conocidas (`Centro Donna`, `Centro Civico`, `Via Poerio 1`,
    `Via Gazzera Alta 44`, `Via Terraglio 43`).

Guarda respaldo en `C:\\MiaVenice\\tools\\out\\centroides_limpiados_backup.json`.
Por defecto se ejecuta en `--dry-run` (usa `--apply` para escribir en Supabase).
"""

from __future__ import annotations

import argparse
import json
import re
import ssl
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
OUT_DIR = TOOLS_DIR / "out"
ENV_PATH = ROOT_DIR / "scripts" / ".env"
BACKUP_PATH = OUT_DIR / "centroides_limpiados_backup.json"

OUTSIDE_BBOX_IDS = {15218, 15621, 15714, 15716, 15876, 16350, 17438, 17595}

PROTECTED_ADDRESS_PATTERNS = (
    "centro donna",
    "centro civico",
    "via poerio 1",
    "via alessandro poerio 1",
    "via gazzera alta 44",
    "via gazzera alta nr. 44",
    "via terraglio 43",
)

PAGE_SIZE = 1000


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
        with urllib.request.urlopen(req, context=ctx, timeout=25) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=25) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else None
        raise


def fetch_asociaciones_paginated(supabase_url: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    all_rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        url = (
            f"{supabase_url}/rest/v1/lugares"
            f"?capa=eq.asociaciones&publico=eq.venecianos"
            f"&select=id,nombre,direccion,latitud,longitud,geom&order=id.asc&limit={PAGE_SIZE}&offset={offset}"
        )
        batch = request_json(url, headers=headers, method="GET") or []
        all_rows.extend(batch)
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return all_rows


def norm_addr_core(addr: str) -> str:
    s = re.sub(r"\s+", " ", (addr or "").strip().lower())
    s = re.sub(
        r"\s*-\s*(san marco|san polo|mestre|marghera|lido|murano|cipressina|carpenedo|favaro|chirignago|ve)\b.*$",
        "",
        s,
    )
    return s


def is_protected_address(addr: str) -> bool:
    low = re.sub(r"\s+", " ", (addr or "").strip().lower())
    return any(pat in low for pat in PROTECTED_ADDRESS_PATTERNS)


def main() -> None:
    parser = argparse.ArgumentParser(description="Limpia centroides falsos y coords fuera de bbox en asociaciones.")
    parser.add_argument("--apply", action="store_true", help="Ejecuta el PATCH real en Supabase.")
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

    rows = fetch_asociaciones_paginated(supabase_url, headers)

    clusters: dict[tuple[float, float], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r.get("latitud") is not None and r.get("longitud") is not None:
            clusters[(round(float(r["latitud"]), 6), round(float(r["longitud"]), 6))].append(r)

    to_clean: dict[int, dict[str, Any]] = {}
    outside_count = 0
    centroid_count = 0
    protected_excluded = 0
    real_shared_excluded = 0

    # 1. Las 8 filas fuera del bbox
    for r in rows:
        if r["id"] in OUTSIDE_BBOX_IDS and (r.get("latitud") is not None or r.get("longitud") is not None or r.get("geom") is not None):
            to_clean[r["id"]] = {
                "id": r["id"],
                "nombre": r.get("nombre"),
                "direccion": r.get("direccion"),
                "latitud": r.get("latitud"),
                "longitud": r.get("longitud"),
                "motivo": "fuera_bbox_comune",
            }
            outside_count += 1

    # 2. Clusters >= 5
    for coord, members in clusters.items():
        if len(members) < 5:
            continue
        distinct_cores = {norm_addr_core(str(m.get("direccion") or "")) for m in members}
        if len(distinct_cores) < 4:
            real_shared_excluded += len(members)
            continue

        for m in members:
            if m["id"] in to_clean:
                continue
            if is_protected_address(str(m.get("direccion") or "")):
                protected_excluded += 1
                continue
            to_clean[m["id"]] = {
                "id": m["id"],
                "nombre": m.get("nombre"),
                "direccion": m.get("direccion"),
                "latitud": m.get("latitud"),
                "longitud": m.get("longitud"),
                "motivo": f"centroide_falso_{coord[0]}_{coord[1]}",
            }
            centroid_count += 1

    backup_list = sorted(to_clean.values(), key=lambda x: x["id"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_PATH.write_text(json.dumps(backup_list, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not dry_run and backup_list:
        ids = [item["id"] for item in backup_list]
        batch_size = 100
        for i in range(0, len(ids), batch_size):
            chunk = ",".join(str(x) for x in ids[i : i + batch_size])
            patch_url = f"{supabase_url}/rest/v1/lugares?id=in.({chunk})"
            request_json(
                patch_url,
                headers=headers,
                method="PATCH",
                body={"latitud": None, "longitud": None, "geom": None},
            )

    print(f"=== {'DRY-RUN' if dry_run else 'APPLY'} fix_asociaciones_centroides ===")
    print(f"  Total asociaciones leídas        : {len(rows)}")
    print(f"  Fuera de bbox (-> NULL)          : {outside_count}")
    print(f"  Centroides falsos (-> NULL)      : {centroid_count}")
    print(f"  Total a limpiar (lat/lon/geom)   : {len(backup_list)}")
    print(f"  Excluidas (edificios reales <4)  : {real_shared_excluded}")
    print(f"  Excluidas (Centro Donna/Civico..): {protected_excluded}")
    print(f"  Respaldo guardado en             : {BACKUP_PATH}")


if __name__ == "__main__":
    main()
