"""Dry-run Fase 1:
1. Audita los subtipos reales de `capa = 'alojamiento'` (8,832 filas) y propone
   normalización estándar internacional (Hotel, Hostal, Apartamento, B&B / Casa de huéspedes).
2. Clasifica los 642 registros de `capa = 'comercio_turismo'` (moviendo 64 parques a `jardines`
   y asignando subtipos claros a los 539 'No disponible').
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\comercio_alojamiento_dryrun.json")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def fetch_capa(url: str, anon: str, capa: str) -> list[dict]:
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.{capa}&select=id,nombre,subtipo&order=id.asc&limit=1000&offset={offset}",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        batch = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8"))
        rows.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000
    return rows


def classify_comercio(nombre: str, subtipo: str | None) -> tuple[str, str]:
    st = (subtipo or "").strip()
    stl = st.lower()
    n = norm(nombre)

    if stl in ("park", "garden", "dog park"):
        return ("jardines", "jardin")
    if stl == "mercado" or "mercato" in n:
        return ("comercio_turismo", "Mercados")
    if stl in ("information", "attraction", "viewpoint") or any(w in n for w in ("biglietteria", "info point", "infopoint", "tourist", "iat ", "venezia unica")):
        return ("comercio_turismo", "Info turística")
    if any(w in n for w in ("glass", "vetro", "vetreria", "murano", "mascher", "macane", "artigian", "merlett", "burano", "fornace", "mosaic", "scultura", "pelletteria", "cuoio", "legatoria")):
        return ("comercio_turismo", "Artesanía y cristal")
    if any(w in n for w in ("supermarket", "despar", "coop", "conad", "pam ", "eurospar", "pasticceria", "panificio", "forno", "bakery", "alimentar", "bio", "tartufo", "wine", "enoteca", "gelat", "cioccolat", "frutta", "macelleria", "pescheria", "salumeria", "gastronomia", "caffe", "caffè", "pizza", "kebab", "bistro", "osteria")):
        return ("comercio_turismo", "Alimentación")
    if any(w in n for w in ("tabacchi", "tabaccheria", "lavanderia", "ferramenta", "farmacia", "poste", "banca", "bancomat", "atm", "cambio", "ottica", "barbiere", "parrucchier", "copisteria", "telefonia", "tim ", "vodafone")):
        return ("comercio_turismo", "Servicios de barrio")
    return ("comercio_turismo", "Tiendas y compras")


def normalize_alojamiento(nombre: str, subtipo: str | None) -> str:
    stl = (subtipo or "").strip().lower()
    n = norm(nombre)
    if "hotel" in stl or "albergo" in stl:
        return "Hotel"
    if "hostel" in stl or "ostello" in stl:
        return "Hostal"
    if "entire home" in stl or "apartment" in stl or "appartament" in stl:
        return "Apartamento"
    if "guest" in stl or "bed" in stl or "b&b" in stl or "private room" in stl or "shared room" in stl or "affittacamere" in stl or "locanda" in stl:
        return "B&B / Casa de huéspedes"
    # Fallback por nombre si subtipo es null / No disponible
    if any(w in n for w in ("hotel", "albergo")):
        return "Hotel"
    if any(w in n for w in ("hostel", "ostello")):
        return "Hostal"
    if any(w in n for w in ("b&b", "bed and breakfast", "locanda", "affittacamere", "guest house", "guesthouse", "residenza")):
        return "B&B / Casa de huéspedes"
    return "Apartamento"


def main() -> None:
    cfg = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', cfg).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', cfg).group(1)

    com_rows = fetch_capa(url, anon, "comercio_turismo")
    aloj_rows = fetch_capa(url, anon, "alojamiento")

    com_changes = []
    com_dist: Counter[str] = Counter()
    for r in com_rows:
        new_capa, new_sub = classify_comercio(r.get("nombre") or "", r.get("subtipo"))
        com_dist[f"{new_capa}:{new_sub}"] += 1
        if new_capa != "comercio_turismo" or new_sub != (r.get("subtipo") or ""):
            com_changes.append({"id": r["id"], "new_capa": new_capa, "new_subtipo": new_sub})

    raw_aloj_sub = Counter((r.get("subtipo") or "null") for r in aloj_rows)
    norm_aloj_dist: Counter[str] = Counter()
    aloj_changes = []
    for r in aloj_rows:
        ns = normalize_alojamiento(r.get("nombre") or "", r.get("subtipo"))
        norm_aloj_dist[ns] += 1
        if ns != (r.get("subtipo") or ""):
            aloj_changes.append({"id": r["id"], "new_subtipo": ns})

    OUT_JSON.write_text(
        json.dumps({"comercio_changes": com_changes, "alojamiento_changes": aloj_changes}, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"=== COMERCIO Y TURISMO ({len(com_rows)}) ===")
    for k, v in com_dist.most_common():
        print(f"  {k}: {v}")
    print(f"\n=== ALOJAMIENTO ({len(aloj_rows)}) ===")
    print("  Subtipos actuales:", dict(raw_aloj_sub.most_common()))
    print("  Propuesta normalizada:", dict(norm_aloj_dist.most_common()))


if __name__ == "__main__":
    main()
