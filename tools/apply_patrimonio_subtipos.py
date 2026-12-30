"""Aplica la unificación de `subtipo` para `capa = 'patrimonio'` en `public.lugares`
desde `patrimonio_full_dryrun.json` agrupando por `new_subtipo`.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\patrimonio_full_dryrun.json")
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
    changes = data.get("subtipo_changes", [])

    by_subtipo: dict[str, list[str]] = defaultdict(list)
    for c in changes:
        by_subtipo[c["new_subtipo"]].append(str(c["id"]))

    updated = 0
    for new_sub, ids in by_subtipo.items():
        for i in range(0, len(ids), 150):
            chunk = ids[i : i + 150]
            r = requests.patch(
                f"{url}/rest/v1/lugares",
                params={"id": f"in.({','.join(chunk)})", "capa": "eq.patrimonio"},
                headers={**headers, "Prefer": "return=minimal"},
                json={"subtipo": new_sub},
                timeout=20,
            )
            r.raise_for_status()
            updated += len(chunk)

    vr = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "subtipo", "capa": "eq.patrimonio", "limit": "1000"},
        headers=headers,
        timeout=20,
    )
    vr.raise_for_status()
    rows = vr.json()
    print(f"Actualizados: {updated} | Total patrimonio verificado: {len(rows)}")
    print("Distribucion verificada:", dict(Counter(r.get("subtipo") for r in rows)))


if __name__ == "__main__":
    main()
