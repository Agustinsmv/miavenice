"""Fase 4 (dry-run): cruza los enlaces (?p=...) de ConoscereVenezia (mapa 69)
con los 145 campi de public.lugares para preparar `fuentes_externas`.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
import urllib.request
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\campi_fase4_fuentes_dryrun.json")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_campi() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.campi&select=id,nombre,sestiere_oficial,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
            rows.extend(batch)
            if len(batch) < 1000:
                break
            offset += 1000
    return rows


def main() -> None:
    campi = load_campi()
    cv_markers = requests.get(
        "https://www.conoscerevenezia.it/index.php",
        params={"rest_route": "/wpgmza/v1/markers", "filter": json.dumps({"map_id": 69})},
        headers={"User-Agent": "MiaVeniceResearch/1.0"},
        timeout=25,
    ).json()

    with_link = [m for m in cv_markers if (m.get("link") or "").strip()]
    mv_by_norm = {norm(c["nombre"]): c for c in campi}

    matched: list[dict] = []
    unmatched: list[dict] = []
    seen_ids: set[int] = set()

    for m in with_link:
        la1, lo1 = float(m["lat"]), float(m["lng"])
        t_norm = norm(m["title"])
        cand = mv_by_norm.get(t_norm)
        match_type = "nombre_exacto" if cand else None
        if not cand:
            best_d = 999999.0
            for c in campi:
                d = dist_m(la1, lo1, float(c["latitud"]), float(c["longitud"]))
                if d < 75 and d < best_d:
                    # Evitar falsos empates si ningún token coincide
                    if any(tok in norm(c["nombre"]) for tok in t_norm.split() if len(tok) > 3):
                        best_d = d
                        cand = c
                        match_type = f"cercania_{best_d:.0f}m"
        if cand and cand["id"] not in seen_ids:
            d = round(dist_m(la1, lo1, float(cand["latitud"]), float(cand["longitud"])), 1)
            if d < 150:
                seen_ids.add(cand["id"])
                matched.append({
                    "id": cand["id"],
                    "nombre": cand["nombre"],
                    "sestiere_oficial": cand["sestiere_oficial"],
                    "match_type": match_type,
                    "dist_m": d,
                    "fuentes_externas": [
                        {
                            "tipo": "conoscerevenezia",
                            "idioma": "it",
                            "titulo": m["title"],
                            "url": m["link"].strip(),
                        }
                    ],
                })
                continue
        unmatched.append({"title": m["title"], "url": m["link"].strip()})

    OUT_JSON.write_text(json.dumps(matched, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Marcadores CV con link: {len(with_link)}")
    print(f"Emparejados con nuestros 145 campi: {len(matched)}")
    print(f"No emparejados: {len(unmatched)}")
    for x in matched[:8]:
        print(f"  #{x['id']} {x['nombre']} -> {x['fuentes_externas'][0]['url']} ({x['match_type']}, {x['dist_m']}m)")
    if unmatched:
        print("No emparejados:", unmatched[:10])


if __name__ == "__main__":
    main()
