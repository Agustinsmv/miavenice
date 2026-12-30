"""Fase 2 (dry-run): busca artículos de Wikipedia y Wikidata para las 161 corti."""

from __future__ import annotations

import json
import math
import re
import time
import urllib.request
from pathlib import Path

import requests

CONFIG_JS = Path(r"C:\MiaVenice\web\js\config.js")
OUT_JSON = Path(r"C:\MiaVenice\Documentos\corti_fase2_wikipedia_dryrun.json")

CORTE_TITLE_RE = re.compile(r"^(Corte|Cortesela|Sotoportego|Sottoportico)\b", re.I)


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def load_corti() -> list[dict]:
    txt = CONFIG_JS.read_text(encoding="utf-8")
    url = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt).group(1)
    anon = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt).group(1)
    rows: list[dict] = []
    offset = 0
    while True:
        req = urllib.request.Request(
            f"{url}/rest/v1/lugares?capa=eq.corti&select=id,nombre,sestiere_oficial,latitud,longitud&order=id.asc&limit=1000&offset={offset}",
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
    corti = load_corti()
    headers = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}

    # 1. Probar títulos directos + variantes (Venezia)
    variants: dict[int, list[str]] = {}
    all_titles: list[str] = []
    for c in corti:
        n = c["nombre"].strip()
        v = [n, f"{n} (Venezia)"]
        if " de la " in n:
            v.append(n.replace(" de la ", " della "))
        if " de le " in n:
            v.append(n.replace(" de le ", " delle "))
        if "Sotoportego" in n:
            v.append(n.replace("Sotoportego", "Sottoportico"))
        variants[c["id"]] = list(dict.fromkeys(v))
        all_titles.extend(variants[c["id"]])

    all_titles = list(dict.fromkeys(all_titles))
    wiki_map: dict[str, dict] = {}
    for i in range(0, len(all_titles), 40):
        batch = all_titles[i : i + 40]
        r = requests.get(
            "https://it.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": "|".join(batch),
                "prop": "coordinates|pageprops|langlinks|extracts",
                "exintro": 1,
                "exlimit": 20,
                "explaintext": 1,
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
            t2 = redir_map.get(norm_map.get(orig, orig), norm_map.get(orig, orig))
            if t2 in pages:
                p = pages[t2]
                coords = p.get("coordinates", [])
                ll = {x["lang"]: x["*"] for x in p.get("langlinks", []) if x["lang"] in ("es", "en")}
                wiki_map[orig] = {
                    "title_it": p["title"],
                    "qid": p.get("pageprops", {}).get("wikibase_item"),
                    "lat": coords[0]["lat"] if coords else None,
                    "lon": coords[0]["lon"] if coords else None,
                    "it": f"https://it.wikipedia.org/wiki/{p['title'].replace(' ', '_')}",
                    "es": f"https://es.wikipedia.org/wiki/{ll['es'].replace(' ', '_')}" if "es" in ll else None,
                    "en": f"https://en.wikipedia.org/wiki/{ll['en'].replace(' ', '_')}" if "en" in ll else None,
                    "extract": (p.get("extract") or "")[:200],
                }
        time.sleep(0.15)

    hits = []
    for c in corti:
        for v in variants[c["id"]]:
            if v in wiki_map:
                cand = wiki_map[v]
                if CORTE_TITLE_RE.search(cand["title_it"]):
                    d = (
                        round(dist_m(float(c["latitud"]), float(c["longitud"]), cand["lat"], cand["lon"]), 1)
                        if cand["lat"] is not None
                        else None
                    )
                    if d is None or d < 300:
                        hits.append({"id": c["id"], "nombre": c["nombre"], "dist_m": d, **cand})
                        break

    # 2. También comprobar categorías generales en it.wikipedia.org
    cats = {}
    for cat in ("Categoria:Calli di Venezia", "Categoria:Corti di Venezia", "Categoria:Sottoportici di Venezia"):
        cr = requests.get("https://it.wikipedia.org/w/api.php", params={
            "action": "query", "list": "categorymembers", "cmtitle": cat, "cmlimit": 500, "format": "json"
        }, headers=headers, timeout=15).json()
        cats[cat] = [m["title"] for m in cr.get("query", {}).get("categorymembers", [])]

    OUT_JSON.write_text(json.dumps({"hits": hits, "categories": cats}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Total corti evaluadas: {len(corti)}")
    print(f"Matches directos Wikipedia: {len(hits)}")
    for h in hits:
        print("  HIT:", h["id"], h["nombre"], "->", h["qid"], h["title_it"], f"(dist={h['dist_m']}m)")
    for k, v in cats.items():
        print(f"{k}: {len(v)} artículos -> {v[:10]}")


if __name__ == "__main__":
    main()
