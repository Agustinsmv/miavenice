"""Mueve scuole, campanili, jardines y squeri desde `capa = 'patrimonio'`
a sus propias capas independientes (`scuole`, `campanili`, `jardines`, `squeri`)
en `public.lugares`, y verifica los conteos en Supabase.
"""

from __future__ import annotations

from pathlib import Path
import requests

ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")

SCUOLE_IDS = [
    9521, 9527, 9528, 9530, 9532, 9539,
    18316, 18317, 18320, 18321, 18322, 18324, 18327, 18328, 18329, 18330, 18331,
]
CAMPANILI_IDS = [17638, 18318, 18319, 18323, 18325, 18326, 18332]
JARDINES_IDS = [
    18138, 18139, 18140, 18141, 18142, 18143, 18144, 18145, 18146,
    18147, 18148, 18149, 18150, 18151, 18152, 18153, 18154,
]
SQUERI_IDS = [18132, 18133, 18134, 18135, 18136, 18137]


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

    for new_capa, ids in (
        ("scuole", SCUOLE_IDS),
        ("campanili", CAMPANILI_IDS),
        ("jardines", JARDINES_IDS),
        ("squeri", SQUERI_IDS),
    ):
        r = requests.patch(
            f"{url}/rest/v1/lugares",
            params={"id": f"in.({','.join(str(i) for i in ids)})"},
            headers={**headers, "Prefer": "return=minimal"},
            json={"capa": new_capa},
            timeout=20,
        )
        r.raise_for_status()

    for capa in ("patrimonio", "scuole", "campanili", "jardines", "squeri", "alojamiento"):
        vr = requests.get(
            f"{url}/rest/v1/lugares",
            params={"select": "id", "capa": f"eq.{capa}"},
            headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
            timeout=20,
        )
        vr.raise_for_status()
        print(f"{capa}: {vr.headers.get('Content-Range', '')}")


if __name__ == "__main__":
    main()
