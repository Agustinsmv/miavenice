"""Volcado de las 403 fotos libres de Wikimedia Commons (CC BY / CC BY-SA / CC0 / PD)
en `public.lugares.fuentes_externas` (jsonb) para lugares sin Wikipedia ni Paolo Monti.
"""

from __future__ import annotations

import json
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\commons_missing_dryrun.json")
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

    items = json.loads(DRY_JSON.read_text(encoding="utf-8"))
    existing_by_id: dict[int, object] = {}

    for i in range(0, len(items), 150):
        chunk_ids = [str(it["id"]) for it in items[i : i + 150]]
        r = requests.get(
            f"{url}/rest/v1/lugares",
            params={"select": "id,fuentes_externas", "id": f"in.({','.join(chunk_ids)})"},
            headers=headers,
            timeout=30,
        )
        r.raise_for_status()
        for row in r.json():
            existing_by_id[row["id"]] = row.get("fuentes_externas")

    updated = 0
    preserved_existing = 0
    for it in items:
        row_id = it["id"]
        cur = existing_by_id.get(row_id)
        cur_list = list(cur) if isinstance(cur, list) else []
        cleaned = [f for f in cur_list if isinstance(f, dict) and f.get("tipo") != "wikimedia_commons"]
        if cleaned:
            preserved_existing += 1
        cleaned.append(
            {
                "tipo": "wikimedia_commons",
                "titulo": it["file_title"],
                "thumb_url": it["thumb_url"],
                "url": it["commons_url"],
                "licencia": it["licencia"],
                "atribucion": it["atribucion"],
            }
        )
        pr = requests.patch(
            f"{url}/rest/v1/lugares",
            params={"id": f"eq.{row_id}"},
            headers={**headers, "Prefer": "return=minimal"},
            json={"fuentes_externas": cleaned},
            timeout=20,
        )
        pr.raise_for_status()
        updated += 1

    vr = requests.get(
        f"{url}/rest/v1/lugares",
        params={
            "select": "id",
            "fuentes_externas": 'cs.[{"tipo":"wikimedia_commons"}]',
        },
        headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
        timeout=20,
    )
    vr.raise_for_status()
    content_range = vr.headers.get("Content-Range", "")
    print(f"Actualizadas: {updated} filas (con fuentes previas preservadas: {preserved_existing})")
    print(f"Verificacion Supabase Content-Range: {content_range}")


if __name__ == "__main__":
    main()
