"""Aplica la limpieza de `comercio_turismo` (moviendo 64 parques a `jardines`)
y la normalización estándar de `subtipo` en `alojamiento` desde `comercio_alojamiento_dryrun.json`.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\comercio_alojamiento_dryrun.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    data = json.loads(DRY_JSON.read_text(encoding="utf-8"))

    # 1. Comercio y turismo -> jardines + subtipos limpios
    com_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for c in data.get("comercio_changes", []):
        com_groups[(c["new_capa"], c["new_subtipo"])].append(str(c["id"]))

    com_updated = 0
    for (new_capa, new_sub), ids in com_groups.items():
        for i in range(0, len(ids), 150):
            chunk = ids[i : i + 150]
            r = requests.patch(
                f"{url}/rest/v1/lugares",
                params={"id": f"in.({','.join(chunk)})"},
                headers={**headers, "Prefer": "return=minimal"},
                json={"capa": new_capa, "subtipo": new_sub},
                timeout=25,
            )
            r.raise_for_status()
            com_updated += len(chunk)

    # 2. Alojamiento -> normalización internacional + mantener Camping para Camp/Caravan site
    r_camp = requests.patch(
        f"{url}/rest/v1/lugares",
        params={"capa": "eq.alojamiento", "subtipo": "in.(Camp site,Caravan site)"},
        headers={**headers, "Prefer": "return=minimal"},
        json={"subtipo": "Camping"},
        timeout=20,
    )
    r_camp.raise_for_status()

    # Mapear Shared room a Hostal también
    r_shared = requests.patch(
        f"{url}/rest/v1/lugares",
        params={"capa": "eq.alojamiento", "subtipo": "eq.Shared room"},
        headers={**headers, "Prefer": "return=minimal"},
        json={"subtipo": "Hostal"},
        timeout=20,
    )
    r_shared.raise_for_status()

    aloj_groups: dict[str, list[str]] = defaultdict(list)
    for a in data.get("alojamiento_changes", []):
        aloj_groups[a["new_subtipo"]].append(str(a["id"]))

    aloj_updated = 0
    for new_sub, ids in aloj_groups.items():
        for i in range(0, len(ids), 150):
            chunk = ids[i : i + 150]
            r = requests.patch(
                f"{url}/rest/v1/lugares",
                params={"id": f"in.({','.join(chunk)})", "capa": "eq.alojamiento", "subtipo": "not.in.(Camping,Hostal)"},
                headers={**headers, "Prefer": "return=minimal"},
                json={"subtipo": new_sub},
                timeout=25,
            )
            r.raise_for_status()
            aloj_updated += len(chunk)

    # Verificación rápida
    for capa in ("comercio_turismo", "jardines"):
        vr = requests.get(
            f"{url}/rest/v1/lugares",
            params={"select": "id", "capa": f"eq.{capa}"},
            headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
            timeout=20,
        )
        print(f"{capa}: {vr.headers.get('Content-Range', '')}")
    print(f"Comercio actualizados: {com_updated} | Alojamientos procesados: {aloj_updated}")


if __name__ == "__main__":
    main()
