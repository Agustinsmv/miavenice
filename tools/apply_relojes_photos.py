"""Aplica las 9 fotos libres de `relojes_photos_dryrun.json` en `public.lugares.fuentes_externas`
(preservando fuentes previas) y verifica el conteo en Supabase.
"""

from __future__ import annotations

import json
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DRY_JSON = Path(r"C:\MiaVenice\Documentos\relojes_photos_dryrun.json")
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
    ids = [str(it["id"]) for it in items]

    r = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "id,fuentes_externas", "id": f"in.({','.join(ids)})"},
        headers=headers,
        timeout=20,
    )
    r.raise_for_status()
    existing_by_id = {row["id"]: row.get("fuentes_externas") for row in r.json()}

    updated = 0
    for it in items:
        rid = it["id"]
        cur = existing_by_id.get(rid)
        cur_list = list(cur) if isinstance(cur, list) else []
        cleaned = [
            f
            for f in cur_list
            if isinstance(f, dict) and f.get("tipo") not in ("wikimedia_commons", "paolo_monti_beic")
        ]
        is_pm = "paolo monti" in it["file_title"].lower()
        cleaned.append(
            {
                "tipo": "paolo_monti_beic" if is_pm else "wikimedia_commons",
                "titulo": it["file_title"],
                "thumb_url": it["thumb_url"],
                "url": it["commons_url"],
                "licencia": it["licencia"],
                "atribucion": "Paolo Monti / BEIC (CC BY-SA 4.0)" if is_pm else it["atribucion"],
            }
        )
        pr = requests.patch(
            f"{url}/rest/v1/lugares",
            params={"id": f"eq.{rid}"},
            headers={**headers, "Prefer": "return=minimal"},
            json={"fuentes_externas": cleaned},
            timeout=20,
        )
        pr.raise_for_status()
        updated += 1

    print(f"Relojes actualizados con foto libre: {updated}")

    for p_url in ("https://www.conoscerevenezia.it/?p=9834", "https://www.conoscerevenezia.it/?p=9837"):
        try:
            resp = requests.get(p_url, headers={"User-Agent": "MiaVeniceBot/1.0"}, timeout=15)
            soup = BeautifulSoup(resp.text, "html.parser")
            print("CV check:", p_url, "->", soup.title.get_text(strip=True) if soup.title else "")
        except Exception as e:
            print("CV check error:", p_url, e)


if __name__ == "__main__":
    main()
