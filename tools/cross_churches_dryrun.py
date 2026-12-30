#!/usr/bin/env python3
"""
Cruce en seco (SOLO LECTURA) de C:\\MiaVenice\\tools\\churches.csv contra
`public.lugares` (`capa = 'patrimonio'`) en Supabase.

Ignora Hours of Operation, Service Times y Cost of Admission.
Genera:
  - C:\\MiaVenice\\tools\\churches_to_translate.json
  - C:\\MiaVenice\\tools\\churches_dryrun_resumen.md
"""

from __future__ import annotations

import csv
import difflib
import json
import math
import re
import ssl
import unicodedata
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
CSV_PATH = TOOLS_DIR / "churches.csv"
RESCUE_PREVIEW_PATH = TOOLS_DIR / "patrimonio_rescue_preview.json"
OUT_JSON_PATH = TOOLS_DIR / "churches_to_translate.json"
OUT_MD_PATH = TOOLS_DIR / "churches_dryrun_resumen.md"

SUPABASE_URL = "https://mknzipucvymxccboxabt.supabase.co"
SUPABASE_KEY = "sb_publishable_FVBG3CIDPOXX-uZ8D_mpBQ_NMQD5juW"

MAX_MATCH_METERS = 100.0

CHURCH_PREFIXES = (
    "chiesa di ", "chiesa della ", "chiesa dei ", "chiesa delle ", "chiesa del ", "chiesa ",
    "basilica di ", "basilica della ", "basilica ", "oratorio di ", "oratorio dell'", "oratorio ",
    "cappella di ", "cappella ", "ex chiesa di ", "ex chiesa ", "church of ", "duomo di ",
)
STOP_WORDS = {"di", "del", "della", "dei", "degli", "delle", "da", "de", "la", "il", "lo", "l", "in", "of", "the"}


def clean_text(raw: Any) -> str:
    if raw is None:
        return ""
    text = str(raw).replace("\xa0", " ").replace("\u200b", "")
    # Limpiar [[Target|Display]] -> Display y [[Display]] -> Display
    text = re.sub(r"\[\[([^|\]]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return "" if text.lower() in {"unknown", "n/a", "null", "none", "-"} else text


def parse_coord(raw: Any) -> float | None:
    s = clean_text(raw).replace(",", ".")
    if not s:
        return None
    try:
        val = float(s)
    except ValueError:
        return None
    if val == 0.0:
        return None
    return round(val, 6)


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_name(text: str, strip_prefix: bool = False) -> str:
    s = strip_accents(clean_text(text)).lower()
    s = s.replace("’", "'").replace("`", "'")
    s = re.sub(r"\bss\.\s*", "santi ", s)
    s = re.sub(r"\bs\.\s*", "san ", s)
    s = re.sub(r"\bs\s+", "san ", s)
    s = re.sub(r"[^a-z0-9\s']", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if strip_prefix:
        for p in CHURCH_PREFIXES:
            if s.startswith(p):
                s = s[len(p):].strip()
                break
        s = " ".join(tok for tok in s.split() if tok not in STOP_WORDS)
    return s


def name_similarity(a: str, b: str) -> float:
    na, nb = normalize_name(a, False), normalize_name(b, False)
    ca, cb = normalize_name(a, True), normalize_name(b, True)
    if not na or not nb:
        return 0.0
    if na == nb or (ca and cb and ca == cb):
        return 1.0
    r1 = difflib.SequenceMatcher(None, na, nb).ratio()
    r2 = difflib.SequenceMatcher(None, ca, cb).ratio() if ca and cb else 0.0
    bonus = 0.0
    if ca and cb and len(ca) >= 5 and len(cb) >= 5 and (ca in cb or cb in ca):
        bonus = 0.85
    return max(r1, r2, bonus)


def fetch_supabase_patrimonio_all() -> list[dict[str, Any]]:
    cols = "id,nombre,subtipo,categoria,direccion,sestiere_oficial,latitud,longitud,notas_historicas,enlace_reserva"
    url = f"{SUPABASE_URL}/rest/v1/lugares?capa=eq.patrimonio&select={cols}&order=id.asc&limit=2000"
    req = urllib.request.Request(
        url,
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        },
    )
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, context=ctx, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def find_best_supabase_match(
    full_name: str,
    local_name: str,
    lat: float | None,
    lon: float | None,
    sb_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, float, float | None]:
    best_row = None
    best_score = -1.0
    best_dist = None

    names = [n for n in (full_name, local_name) if n]
    for row in sb_rows:
        rname = str(row.get("nombre") or "")
        sim = max((name_similarity(n, rname) for n in names), default=0.0)
        rlat, rlon = row.get("latitud"), row.get("longitud")
        has_both_coords = lat is not None and lon is not None and rlat is not None and rlon is not None

        if has_both_coords:
            dist = haversine_meters(lat, lon, float(rlat), float(rlon))
            if dist <= MAX_MATCH_METERS and sim >= 0.42:
                score = sim + 0.15 * (1.0 - dist / MAX_MATCH_METERS)
            elif sim >= 0.90 and dist <= 250.0:
                score = sim
            else:
                continue
        else:
            dist = None
            if sim < 0.80:
                continue
            score = sim

        if score > best_score:
            best_score = score
            best_row = row
            best_dist = dist

    return best_row, best_score, best_dist


def main() -> None:
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.DictReader(f))

    sb_rows = fetch_supabase_patrimonio_all()
    sb_by_id = {r["id"]: r for r in sb_rows}

    sin_match_24_ids: set[int] = set()
    if RESCUE_PREVIEW_PATH.exists():
        rp = json.loads(RESCUE_PREVIEW_PATH.read_text(encoding="utf-8"))
        sin_match_24_ids = {
            r["id"] for r in rp.get("rescate_sin_match", []) if not r.get("wikidata_id")
        }

    group_a: list[dict[str, Any]] = []
    group_b: list[dict[str, Any]] = []
    group_c: list[dict[str, Any]] = []
    to_translate: list[dict[str, Any]] = []

    no_coords_csv = 0
    new_coords_count = 0
    new_history_count = 0
    matched_briati = False
    matched_sin_match_24: list[dict[str, Any]] = []

    for row in raw_rows:
        full_name = clean_text(row.get("Full Name"))
        local_name = clean_text(row.get("Local Name"))
        island = clean_text(row.get("Island"))
        lat = parse_coord(row.get("lat"))
        lng = parse_coord(row.get("lng"))
        year_founded = clean_text(row.get("Year Founded"))
        current_use = clean_text(row.get("Current Use"))
        denomination = clean_text(row.get("Denomination"))
        history_blurb = clean_text(row.get("History Blurb"))

        if lat is None or lng is None:
            no_coords_csv += 1

        sb_match, score, dist = find_best_supabase_match(full_name, local_name, lat, lng, sb_rows)

        base_record = {
            "full_name": full_name,
            "local_name": local_name,
            "island": island,
            "lat": lat,
            "lng": lng,
            "year_founded": year_founded or None,
            "current_use": current_use or None,
            "denomination": denomination or None,
            "history_blurb": history_blurb or None,
        }

        if sb_match is not None:
            sid = sb_match["id"]
            if sid == 9626:
                matched_briati = True
            if sid in sin_match_24_ids:
                matched_sin_match_24.append({"id": sid, "supabase_nombre": sb_match["nombre"], "csv_full_name": full_name})

            missing_coords = sb_match.get("latitud") is None or sb_match.get("longitud") is None
            has_notes = bool(clean_text(sb_match.get("notas_historicas")))
            aport_coords = bool(missing_coords and lat is not None and lng is not None)
            aport_history = bool((not has_notes) and history_blurb)

            if aport_coords:
                new_coords_count += 1
            if aport_history:
                new_history_count += 1

            enriched_item = {
                **base_record,
                "supabase_id": sid,
                "supabase_nombre": sb_match.get("nombre"),
                "distancia_m": round(dist, 1) if dist is not None else None,
                "aporta_coordenadas": aport_coords,
                "aporta_historia": aport_history,
            }

            if missing_coords or not has_notes:
                enriched_item["grupo"] = "A_faltan_datos"
                group_a.append(enriched_item)
                if history_blurb or aport_coords:
                    to_translate.append(enriched_item)
            else:
                enriched_item["grupo"] = "B_ya_completas"
                group_b.append(enriched_item)
        else:
            if lat is not None and lng is not None:
                new_coords_count += 1
            if history_blurb:
                new_history_count += 1
            new_item = {
                **base_record,
                "grupo": "C_nueva_candidata",
                "supabase_id": None,
                "supabase_nombre": None,
                "distancia_m": None,
                "aporta_coordenadas": bool(lat is not None and lng is not None),
                "aporta_historia": bool(history_blurb),
            }
            group_c.append(new_item)
            to_translate.append(new_item)

    OUT_JSON_PATH.write_text(json.dumps(to_translate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Comprobación textual extra por si Oratorio Briati está en el CSV con otra coordenada
    briati_text_hits = [
        clean_text(r.get("Full Name"))
        for r in raw_rows
        if "briati" in (clean_text(r.get("Full Name")) + " " + clean_text(r.get("Local Name"))).lower()
    ]

    md = [
        "# Cruce en seco: `churches.csv` vs `public.lugares` (`patrimonio`)",
        "",
        f"- **Total filas en `churches.csv`:** {len(raw_rows)}",
        f"- **Filas del CSV sin coordenadas válidas (`0.0` / `Unknown` / vacías):** {no_coords_csv}",
        f"- **Grupo A (existen en Supabase y faltan coords o `notas_historicas`):** {len(group_a)}",
        f"- **Grupo B (existen en Supabase y ya tienen `notas_historicas`):** {len(group_b)}",
        f"- **Grupo C (no existen en Supabase — candidatas a alta nueva):** {len(group_c)}",
        f"- **Exportadas en `churches_to_translate.json`:** {len(to_translate)}",
        f"- **Aportan coordenadas nuevas (Grupo A sin coords + Grupo C con coords):** {new_coords_count}",
        f"- **Aportan historia nueva (Grupo A sin nota + Grupo C con blurb):** {new_history_count}",
        f"- **¿Aparece Oratorio Briati (id 9626)?:** {'SÍ' if (matched_briati or briati_text_hits) else 'NO'}",
        f"- **Coincidencias con las 24 filas SIN MATCH anteriores:** {len(matched_sin_match_24)} -> {matched_sin_match_24}",
        "",
        "## Ejemplos Grupo A (5)",
        "",
        "| ID SB | Nombre Supabase | Full Name CSV | Island | Aporta coords | Aporta historia | Year Founded |",
        "|---:|---|---|---|---|---|---|",
    ]
    for it in group_a[:5]:
        md.append(
            f"| {it['supabase_id']} | {it['supabase_nombre']} | {it['full_name']} | {it['island']} | "
            f"{'Sí' if it['aporta_coordenadas'] else 'No'} | {'Sí' if it['aporta_historia'] else 'No'} | {it['year_founded'] or '—'} |"
        )

    md += [
        "",
        "## Ejemplos Grupo B (5)",
        "",
        "| ID SB | Nombre Supabase | Full Name CSV | Island | Year Founded | Current Use |",
        "|---:|---|---|---|---|---|",
    ]
    for it in group_b[:5]:
        md.append(
            f"| {it['supabase_id']} | {it['supabase_nombre']} | {it['full_name']} | {it['island']} | "
            f"{it['year_founded'] or '—'} | {it['current_use'] or '—'} |"
        )

    md += [
        "",
        "## Ejemplos Grupo C — Candidatas nuevas (5)",
        "",
        "| Full Name CSV | Local Name | Island | Lat | Lng | Year Founded | Current Use |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for it in group_c[:5]:
        md.append(
            f"| {it['full_name']} | {it['local_name']} | {it['island']} | "
            f"{it['lat'] if it['lat'] is not None else '—'} | {it['lng'] if it['lng'] is not None else '—'} | "
            f"{it['year_founded'] or '—'} | {it['current_use'] or '—'} |"
        )

    OUT_MD_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")

    print("=== RESUMEN CRUCE churches.csv ===")
    print(f"  Total filas CSV           : {len(raw_rows)} (sin coords válidas: {no_coords_csv})")
    print(f"  Grupo A (faltan datos)    : {len(group_a)}")
    print(f"  Grupo B (ya completas)    : {len(group_b)}")
    print(f"  Grupo C (altas nuevas)    : {len(group_c)}")
    print(f"  Aportan coords nuevas     : {new_coords_count}")
    print(f"  Aportan historia nueva    : {new_history_count}")
    print(f"  Oratorio Briati (9626)    : {'SÍ' if (matched_briati or briati_text_hits) else 'NO'}")
    print(f"  De las 24 SIN MATCH       : {len(matched_sin_match_24)} -> {matched_sin_match_24}")
    print(f"  JSON para traducir        : {OUT_JSON_PATH} ({len(to_translate)} registros)")
    print(f"  Resumen MD                : {OUT_MD_PATH}")


if __name__ == "__main__":
    main()
