"""Fase 2 (dry-run): busca wikidata_qid y wikipedia_it/es/en para los 339 puentes."""

from __future__ import annotations

import csv
import json
import math
import re
import time
import unicodedata
import urllib.request
from collections import Counter
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\puentes_fase2_wikipedia_dryrun.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\puentes_fase2_wikipedia_dryrun.csv")

BRIDGE_TITLE_RE = re.compile(r"^(Ponte|Ponti|Ponticello)\b", re.I)


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_puentes() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.puentes&select=id,nombre,sestiere_oficial,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
            headers={"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
            rows.extend(batch)
            if len(batch) < 1000:
                break
            offset += 1000
    return rows


def generate_variants(nombre: str) -> list[str]:
    n = nombre.strip()
    v = [n]
    repls = [
        ("de la ", "della "),
        ("de le ", "delle "),
        ("de l'", "dell'"),
        ("de i ", "dei "),
        ("di S. ", "di San "),
        ("a S. ", "a San "),
        ("Ponte della Costituzione", "Ponte della Costituzione"),
        ("Ponte delle Guglie", "Ponte delle Guglie"),
        ("Ponte degli Scalzi", "Ponte degli Scalzi"),
        ("Ponte dell'Accademia", "Ponte dell'Accademia"),
        ("Ponte di Rialto", "Ponte di Rialto"),
        ("Ponte della Libertà", "Ponte della Libertà"),
    ]
    for a, b in repls:
        if a in n:
            v.append(n.replace(a, b))
    # También probar con "(Venezia)" por si existe desambiguación
    v.append(f"{n} (Venezia)")
    return list(dict.fromkeys(v))


def query_it_wiki_batch(titles: list[str]) -> dict[str, dict]:
    headers = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}
    found: dict[str, dict] = {}
    for i in range(0, len(titles), 40):
        batch = titles[i : i + 40]
        r = requests.get(
            "https://it.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": "|".join(batch),
                "prop": "coordinates|pageprops|langlinks",
                "redirects": 1,
                "lllimit": 500,
                "format": "json",
            },
            headers=headers,
            timeout=20,
        ).json()
        q = r.get("query", {})
        norm_map = {x["from"]: x["to"] for x in q.get("normalized", [])}
        redir_map = {x["from"]: x["to"] for x in q.get("redirects", [])}
        pages = {p["title"]: p for p in q.get("pages", {}).values() if "missing" not in p}
        for orig in batch:
            t1 = norm_map.get(orig, orig)
            t2 = redir_map.get(t1, t1)
            if t2 in pages:
                p = pages[t2]
                coords = p.get("coordinates", [])
                ll = {x["lang"]: x["*"] for x in p.get("langlinks", []) if x["lang"] in ("es", "en")}
                found[orig] = {
                    "title_it": p["title"],
                    "qid": p.get("pageprops", {}).get("wikibase_item"),
                    "lat": coords[0]["lat"] if coords else None,
                    "lon": coords[0]["lon"] if coords else None,
                    "it": f"https://it.wikipedia.org/wiki/{p['title'].replace(' ', '_')}",
                    "es": f"https://es.wikipedia.org/wiki/{ll['es'].replace(' ', '_')}" if "es" in ll else None,
                    "en": f"https://en.wikipedia.org/wiki/{ll['en'].replace(' ', '_')}" if "en" in ll else None,
                }
        time.sleep(0.2)
    return found


def main() -> None:
    puentes = load_puentes()
    all_vars: list[str] = []
    for p in puentes:
        all_vars.extend(generate_variants(p["nombre"]))
    all_vars = list(dict.fromkeys(all_vars))

    wiki_map = query_it_wiki_batch(all_vars)

    results: list[dict] = []
    conf_counts: Counter[str] = Counter()

    for p in puentes:
        lat0, lon0 = float(p["latitud"]), float(p["longitud"])
        matched = None
        for var in generate_variants(p["nombre"]):
            if var in wiki_map:
                cand = wiki_map[var]
                if BRIDGE_TITLE_RE.search(cand["title_it"]):
                    matched = cand
                    break

        if matched:
            d = (
                round(dist_m(lat0, lon0, matched["lat"], matched["lon"]), 1)
                if matched["lat"] is not None
                else None
            )
            conf = "high" if (d is None or d < 350) else "medium"
            conf_counts[conf] += 1
            results.append({
                "id": p["id"],
                "nombre": p["nombre"],
                "sestiere_oficial": p["sestiere_oficial"],
                "latitud": lat0,
                "longitud": lon0,
                "wikidata_qid": matched["qid"],
                "wikipedia_it": matched["it"],
                "wikipedia_es": matched["es"],
                "wikipedia_en": matched["en"],
                "titulo_it": matched["title_it"],
                "dist_m": d,
                "confianza": conf,
            })
        else:
            conf_counts["none"] += 1
            results.append({
                "id": p["id"],
                "nombre": p["nombre"],
                "sestiere_oficial": p["sestiere_oficial"],
                "latitud": lat0,
                "longitud": lon0,
                "wikidata_qid": None,
                "wikipedia_it": None,
                "wikipedia_es": None,
                "wikipedia_en": None,
                "titulo_it": None,
                "dist_m": None,
                "confianza": "none",
            })

    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    fieldnames = [
        "id", "nombre", "sestiere_oficial", "latitud", "longitud",
        "wikidata_qid", "wikipedia_it", "wikipedia_es", "wikipedia_en",
        "titulo_it", "dist_m", "confianza",
    ]
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(results)

    print(f"Total puentes evaluados: {len(results)}")
    print("Por confianza:", dict(conf_counts))
    print("High -> IT:", sum(1 for r in results if r["confianza"] == "high" and r["wikipedia_it"]))
    print("High -> ES:", sum(1 for r in results if r["confianza"] == "high" and r["wikipedia_es"]))
    print("High -> EN:", sum(1 for r in results if r["confianza"] == "high" and r["wikipedia_en"]))
    for s in [r for r in results if r["confianza"] == "high"][:8]:
        print(f"  HIGH #{s['id']} {s['nombre']} -> {s['wikidata_qid']} ({s['titulo_it']}, dist={s['dist_m']}m)")
    for s in [r for r in results if r["confianza"] == "medium"][:5]:
        print(f"  MED  #{s['id']} {s['nombre']} -> {s['wikidata_qid']} ({s['titulo_it']}, dist={s['dist_m']}m)")


if __name__ == "__main__":
    main()
