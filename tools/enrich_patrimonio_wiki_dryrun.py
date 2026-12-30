"""Dry-run Fase 2 para `capa = 'patrimonio'`:
Busca artículos de Wikipedia (it/es/en) vía Wikidata geosearch (radio <= 80m) o búsqueda por nombre
para los ~140 lugares de `patrimonio` que aún no tienen Wikipedia.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\patrimonio_wikipedia_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> set[str]:
    stop = {"chiesa", "basilica", "museo", "palazzo", "scuola", "di", "del", "della", "dei", "delle", "san", "santa", "sant", "a", "in", "ex", "venezia"}
    return {t for t in norm(s).split() if len(t) >= 3 and t not in stop}


def main() -> None:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)

    req = urllib.request.Request(
        f"{url}/rest/v1/lugares?capa=eq.patrimonio&wikipedia_it=is.null&wikipedia_es=is.null&wikipedia_en=is.null&select=id,nombre,subtipo,latitud,longitud,wikidata_qid&order=id.asc&limit=1000",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
    )
    rows = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    print(f"Patrimonio sin Wikipedia: {len(rows)}")

    matches = []
    for r in rows:
        la, lo = r.get("latitud"), r.get("longitud")
        if la is None or lo is None:
            continue
        nombre = r.get("nombre") or ""
        ntoks = tokens(nombre)
        if not ntoks:
            continue

        # Geosearch en it.wikipedia.org (80 m)
        resp = requests.get(
            "https://it.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "geosearch",
                "gscoord": f"{la}|{lo}",
                "gsradius": 80,
                "gslimit": 5,
                "format": "json",
            },
            headers=HEADERS,
            timeout=15,
        ).json()
        geo = resp.get("query", {}).get("geosearch", [])
        best = None
        for g in geo:
            gtoks = tokens(g.get("title", ""))
            if ntoks == gtoks or (len(ntoks) >= 2 and ntoks.issubset(gtoks)) or (len(gtoks) >= 2 and gtoks.issubset(ntoks)):
                best = g
                break
        if best:
            matches.append({
                "id": r["id"],
                "nombre": nombre,
                "subtipo": r.get("subtipo"),
                "dist_m": round(best.get("dist", 0), 1),
                "wiki_it_title": best["title"],
                "wikipedia_it": f"https://it.wikipedia.org/wiki/{best['title'].replace(' ', '_')}",
            })

    OUT_JSON.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Matches it.wikipedia (<=80m + tokens): {len(matches)}")
    for m in matches[:15]:
        print(f"  #{m['id']} {m['nombre']} -> {m['wiki_it_title']} ({m['dist_m']}m)")


if __name__ == "__main__":
    main()
