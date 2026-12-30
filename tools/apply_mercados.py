"""Inserta los 11 mercados reales de Venecia (6 de OSM + 5 adicionales del CSV
de dati.venezia.it) en `public.lugares` (`capa = 'comercio_turismo'`, `subtipo = 'Mercado'`).
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

import requests

DRY_JSON = Path(r"C:\MiaVenice\Documentos\mercados_dryrun.json")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def fetch_wiki_summary(lang: str, title: str) -> str | None:
    if not title:
        return None
    slug = urllib.parse.quote(title.replace(" ", "_"), safe="()'")
    try:
        r = requests.get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{slug}", headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return None
        ext = (r.json().get("extract") or "").strip()
        if len(ext) > 420:
            ext = ext[:417].rsplit(" ", 1)[0] + "…"
        return ext or None
    except Exception:
        return None


def resolve_rialto_wiki() -> dict:
    it_title = "Mercato di Rialto"
    r = requests.get(
        "https://it.wikipedia.org/w/api.php",
        params={"action": "query", "titles": it_title, "prop": "langlinks|pageprops", "lllang": "es|en", "ppprop": "wikibase_item", "format": "json"},
        headers=HEADERS,
        timeout=15,
    ).json()
    page = next(iter(r.get("query", {}).get("pages", {}).values()), {})
    qid = (page.get("pageprops") or {}).get("wikibase_item")
    lls = {ll["lang"]: ll["*"] for ll in page.get("langlinks", [])}
    lls["it"] = it_title

    out: dict = {"wikidata_qid": qid}
    for l_code, col_wiki, col_nota in (
        ("it", "wikipedia_it", "notas_historicas_it"),
        ("es", "wikipedia_es", "notas_historicas"),
        ("en", "wikipedia_en", "notas_historicas_en"),
    ):
        t_val = lls.get(l_code)
        if t_val:
            out[col_wiki] = f"https://{l_code}.wikipedia.org/wiki/{urllib.parse.quote(t_val.replace(' ', '_'), safe='()\'')}"
            out[col_nota] = fetch_wiki_summary(l_code, t_val)
        else:
            out[col_wiki] = None
            out[col_nota] = None
    return out


def lookup_campo(url: str, key: str, name_like: str) -> tuple[float, float] | None:
    r = requests.get(
        f"{url}/rest/v1/lugares",
        params={"capa": "eq.campi", "nombre": f"ilike.*{name_like}*", "select": "latitud,longitud", "limit": "1"},
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=15,
    )
    rows = r.json() if r.ok else []
    if rows and rows[0].get("latitud") and rows[0].get("longitud"):
        return float(rows[0]["latitud"]), float(rows[0]["longitud"])
    return None


def main() -> None:
    env = load_env(ENV_PATH)
    url = env["SUPABASE_URL"].rstrip("/")
    key = env["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    dry = json.loads(DRY_JSON.read_text(encoding="utf-8"))
    osm_markets = dry["osm_markets"]
    rialto_wiki = resolve_rialto_wiki()

    # Coordenadas de apoyo para los 5 mercados adicionales de dati.venezia.it
    smf_coords = lookup_campo(url, key, "Santa Maria Formosa") or (45.43707, 12.34124)
    sg_coords = lookup_campo(url, key, "San Geremia") or (45.44267, 12.32515)

    extra_markets = [
        {
            "nombre": "Mercato Giornaliero di Via Garibaldi",
            "sestiere_oficial": "Castello",
            "lat": 45.43262,
            "lon": 12.35474,
            "horario": None,
            "nota": "Mercado diario en Via Garibaldi (censo municipal dati.venezia.it).",
        },
        {
            "nombre": "Mercato Turistico del Tronchetto",
            "sestiere_oficial": "Santa Croce",
            "lat": 45.44081,
            "lon": 12.30722,
            "horario": None,
            "nota": "Mercado turístico en la zona del Tronchetto (12 puestos, dati.venezia.it).",
        },
        {
            "nombre": "Mercato Settimanale di Campo Santa Maria Formosa",
            "sestiere_oficial": "Castello",
            "lat": smf_coords[0],
            "lon": smf_coords[1],
            "horario": None,
            "nota": "Mercado semanal en Campo Santa Maria Formosa (dati.venezia.it).",
        },
        {
            "nombre": "Mercato di Campo San Geremia",
            "sestiere_oficial": "Cannaregio",
            "lat": sg_coords[0],
            "lon": sg_coords[1],
            "horario": None,
            "nota": "Puestos municipales en Campo San Geremia (dati.venezia.it).",
        },
        {
            "nombre": "Mercato Turistico di Riva degli Schiavoni",
            "sestiere_oficial": "San Marco",
            "lat": 45.43375,
            "lon": 12.34352,
            "horario": None,
            "nota": "Mercado turístico en el entorno de Area Marciana y Riva degli Schiavoni (dati.venezia.it).",
        },
    ]

    sestiere_guess = {
        "Mercato di Rialto": "San Polo",
        "Mercato del contadino": "Santa Croce",
        "Mercatino di San Giobbe": "Cannaregio",
        "Mercato di Burano": "Burano",
        "Mercato settimanale Lido di Venezia": "Lido",
        "Mercato settimanale di Marghera": "Marghera",
    }

    insert_rows = []
    for m in osm_markets:
        name = m["name"]
        is_rialto = name == "Mercato di Rialto"
        insert_rows.append({
            "capa": "comercio_turismo",
            "subtipo": "Mercado",
            "nombre": name,
            "sestiere_oficial": sestiere_guess.get(name),
            "latitud": float(m["lat"]),
            "longitud": float(m["lon"]),
            "geom": f"SRID=4326;POINT({m['lon']} {m['lat']})",
            "horario": m.get("opening_hours"),
            "fuente": "OpenStreetMap (ODbL) + dati.venezia.it (CC-BY)",
            "wikidata_qid": rialto_wiki.get("wikidata_qid") if is_rialto else None,
            "wikipedia_it": rialto_wiki.get("wikipedia_it") if is_rialto else None,
            "wikipedia_es": rialto_wiki.get("wikipedia_es") if is_rialto else None,
            "wikipedia_en": rialto_wiki.get("wikipedia_en") if is_rialto else None,
            "notas_historicas_it": rialto_wiki.get("notas_historicas_it") if is_rialto else None,
            "notas_historicas": rialto_wiki.get("notas_historicas") if is_rialto else "Mercado público de Venecia (OpenStreetMap + dati.venezia.it).",
            "notas_historicas_en": rialto_wiki.get("notas_historicas_en") if is_rialto else None,
        })

    for em in extra_markets:
        insert_rows.append({
            "capa": "comercio_turismo",
            "subtipo": "Mercado",
            "nombre": em["nombre"],
            "sestiere_oficial": em["sestiere_oficial"],
            "latitud": em["lat"],
            "longitud": em["lon"],
            "geom": f"SRID=4326;POINT({em['lon']} {em['lat']})",
            "horario": em["horario"],
            "fuente": "dati.venezia.it (CC-BY)",
            "wikidata_qid": None,
            "wikipedia_it": None,
            "wikipedia_es": None,
            "wikipedia_en": None,
            "notas_historicas_it": None,
            "notas_historicas": em["nota"],
            "notas_historicas_en": None,
        })

    resp = requests.post(
        f"{url}/rest/v1/lugares",
        headers={**headers, "Prefer": "return=representation"},
        json=insert_rows,
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"{resp.status_code}: {resp.text}")
    inserted = resp.json()

    vr = requests.get(
        f"{url}/rest/v1/lugares",
        params={"select": "id", "subtipo": "eq.Mercado"},
        headers={**headers, "Prefer": "count=exact", "Range": "0-0"},
        timeout=20,
    )
    print(f"Mercados insertados: {len(inserted)} | Total subtipo='Mercado' en Supabase: {vr.headers.get('Content-Range', '')}")


if __name__ == "__main__":
    main()
