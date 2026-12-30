"""Enriquece alojamientos de los 6 sestieri históricos de Venecia en `public.lugares`
con clasificación oficial, estrellas/leoni, n.º de habitaciones y capacidad
procedentes de `TK_2216171_ELENCO_GRUPPO_D_01012021.csv` (solo matches unívocos).
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import requests

ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
CSV_PATH = Path(r"C:\MiaVenice\dati\TK_2216171_ELENCO_GRUPPO_D_01012021.csv")
DRY_OUT = Path(r"C:\MiaVenice\Documentos\gruppo_d_alojamiento_dryrun.json")

HISTORIC_SESTIERI = {
    "san marco",
    "castello",
    "cannaregio",
    "dorsoduro",
    "san polo",
    "santa croce",
}


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def norm_txt(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def format_official_note(g: dict) -> str:
    tipo = (g.get("des_tipo") or "").strip().title()
    stelle = (g.get("num_stelle") or "").strip()
    cam = (g.get("num_camere_tot") or "").strip()
    cap = (g.get("capacita_ricett") or "").strip()
    parts = [p for p in [tipo, stelle if stelle else "", f"{cam} hab." if cam else "", f"{cap} plazas" if cap else ""] if p]
    return "Censo oficial Comune di Venezia: " + " · ".join(parts)


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    aloj: list[dict] = []
    offset = 0
    while True:
        r = requests.get(
            f"{url}/rest/v1/lugares",
            params={
                "select": "id,nombre,subtipo,sestiere_oficial,direccion,notas_historicas",
                "capa": "eq.alojamiento",
                "limit": "1000",
                "offset": str(offset),
            },
            headers=headers,
            timeout=25,
        )
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        aloj.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000

    aloj_by_sest_num: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for a in aloj:
        sest_raw = norm_txt(a.get("sestiere_oficial"))
        # Solo los 6 sestieri históricos donde el n.º cívico es único por sestiere
        matched_sest = next((s for s in HISTORIC_SESTIERI if s in sest_raw), None)
        if not matched_sest:
            continue
        dir_txt = (a.get("direccion") or "").lower()
        m = re.search(r"\b(\d{1,5}[a-z]?)\b", dir_txt)
        if m:
            aloj_by_sest_num[(matched_sest, m.group(1))].append(a)

    gd_rows = list(csv.DictReader(open(CSV_PATH, encoding="latin1", errors="replace"), delimiter=";"))
    gd_by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in gd_rows:
        via = norm_txt(row.get("descrvia"))
        civ = norm_txt(row.get("numciv")) + norm_txt(row.get("barrato"))
        if not via or not civ:
            continue
        matched_sest = next((s for s in HISTORIC_SESTIERI if s in via), None)
        if matched_sest:
            gd_by_key[(matched_sest, civ)].append(row)

    updates: list[dict] = []
    for key_sn, g_list in gd_by_key.items():
        a_list = aloj_by_sest_num.get(key_sn, [])
        if not a_list:
            continue

        chosen_pair = None
        if len(g_list) == 1 and len(a_list) == 1:
            chosen_pair = (a_list[0], g_list[0])
        else:
            albergos = [g for g in g_list if "ALBERGO" in (g.get("des_tipo") or "").upper()]
            hotels = [a for a in a_list if (a.get("subtipo") or "") == "Hotel"]
            if len(albergos) == 1 and len(hotels) == 1:
                chosen_pair = (hotels[0], albergos[0])

        if not chosen_pair:
            continue

        a_row, g_row = chosen_pair
        g_tipo = (g_row.get("des_tipo") or "").upper()
        # Coherencia de tipo: si es ALBERGO no mezclarlo con un Apartamento puro
        if "ALBERGO" in g_tipo and a_row.get("subtipo") == "Apartamento":
            continue

        badge_line = format_official_note(g_row)
        prev_nota = (a_row.get("notas_historicas") or "").strip()
        if "Censo oficial Comune di Venezia:" in prev_nota:
            continue
        new_nota = f"{prev_nota}\n{badge_line}".strip() if prev_nota else badge_line

        updates.append({
            "id": a_row["id"],
            "nombre": a_row["nombre"],
            "direccion": a_row["direccion"],
            "notas_historicas": new_nota,
        })

    DRY_OUT.write_text(json.dumps(updates, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Matches unívocos seguros a actualizar: {len(updates)}")

    updated = 0
    for u in updates:
        r = requests.patch(
            f"{url}/rest/v1/lugares",
            params={"id": f"eq.{u['id']}"},
            headers={**headers, "Prefer": "return=minimal"},
            json={"notas_historicas": u["notas_historicas"]},
            timeout=15,
        )
        r.raise_for_status()
        updated += 1

    print(f"Actualizados en Supabase: {updated}")


if __name__ == "__main__":
    main()
