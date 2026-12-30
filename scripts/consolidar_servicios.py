"""
Consolida y depura los servicios públicos y locales de Venecia desde los CSV locales
hacia `C:\\MiaVenice\\web\\data\\servicios_venecia.json` (sin modificar los CSV originales).
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT_DIR = Path(r"C:\MiaVenice")
SRC_PLATINUM = ROOT_DIR / "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv"
SRC_PUBLICOS = ROOT_DIR / "Venecia_Servicios_Publicos.csv"
SRC_NOIALTRI = ROOT_DIR / "CSV" / "Noialtri_GLOBAL_DATABASE_2026.csv"
OUT_JSON = ROOT_DIR / "web" / "data" / "servicios_venecia.json"

ALL_CATEGORIES = (
    "farmacias",
    "fuentes",
    "banos",
    "reciclaje",
    "correos",
    "cajeros",
    "lavanderias",
    "consignas",
    "tabaccherie",
    "ambulatorios",
    "info_turistica",
    "buzones",
    "dae",
    "wifi",
)

TIME_RANGE_RE = re.compile(r"\((\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2})\)")


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def parse_coord(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip().replace(",", ".")
    if not text or text.upper() in {"N/A", "NONE", "NULL", "NO DISPONIBLE"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def in_comune_bounds(lat: float, lon: float) -> bool:
    return 45.15 <= lat <= 45.60 and 12.15 <= lon <= 12.60


def detect_zone(isla: str, sestiere: str, lat: float, lon: float) -> str:
    loc_text = f"{isla} {sestiere}".lower()
    if any(k in loc_text for k in ("mestre", "marghera", "chioggia", "favaro", "zelarino", "chirignago")):
        return "tierra_firme"
    if any(k in loc_text for k in ("san marco", "san polo", "santa croce", "dorsoduro", "cannaregio", "castello", "giudecca")):
        return "centro_historico"
    if 45.418 <= lat <= 45.450 and 12.300 <= lon <= 12.370:
        return "centro_historico"
    if "venezia-murano-burano" not in loc_text and any(
        k in loc_text for k in ("murano", "burano", "torcello", "lido", "pellestrina", "sant'erasmo", "mazzorbo")
    ):
        return "islas"
    if lon >= 12.300 and 45.20 <= lat <= 45.51:
        return "islas"
    return "tierra_firme"


def classify_service(cat: str, sub: str, nom: str) -> str | None:
    cat_l = cat.lower()
    sub_l = sub.lower()
    nom_l = nom.lower()
    if "alojamiento" in cat_l:
        return None
    if "foot locker" in nom_l:
        return None
    if "stabilimento balneare" in nom_l:
        return None

    blob = f"{cat_l} | {sub_l} | {nom_l}"
    if "farmac" in blob or "pharmacy" in sub_l:
        return "farmacias"
    if "agua potable" in sub_l or "fontanella" in nom_l or "drinking_water" in sub_l:
        return "fuentes"
    if cat_l == "toilets" or sub_l == "toilets" or "servizi igienici" in blob:
        return "banos"
    if "recogida" in sub_l or "veritas" in nom_l and "residuo" in sub_l:
        return "reciclaje"
    if "post office" in sub_l or "poste italiane" in nom_l or "ufficio postale" in nom_l:
        return "correos"
    if sub_l in {"bank", "atm"} or "cassa di risparmio" in nom_l or "unicredit" in nom_l:
        return "cajeros"
    if "laundry" in sub_l or "lavanderia" in nom_l:
        return "lavanderias"
    if "left luggage" in sub_l or "parcel locker" in sub_l or "luggage locker" in nom_l or "kipoint" in nom_l:
        return "consignas"
    if "tabacc" in nom_l:
        return "tabaccherie"
    if sub_l == "doctors" or "ambulatori" in nom_l or "centro medico" in nom_l or "ospedale" in nom_l:
        return "ambulatorios"
    if "informaci" in blob and "tur" in blob or "infopoint" in blob:
        return "info_turistica"
    if "post_box" in sub_l or "buca delle lettere" in nom_l:
        return "buzones"
    if "defibrill" in blob or re.search(r"\bdae\b", blob):
        return "dae"
    if "wi-fi" in blob or "wifi" in blob:
        return "wifi"
    return None


def clean_text(raw: Any) -> str:
    val = str(raw or "").strip()
    if val.upper() in {"N/A", "NO DISPONIBLE", "NONE", "NULL"}:
        return ""
    return val


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def build_record(
    *,
    nombre: str,
    categoria: str,
    subtipo: str,
    zona: str,
    lat: float,
    lon: float,
    direccion: str,
    fuente: str,
) -> dict[str, Any]:
    flags: list[str] = []
    if not nombre or "sin nombre" in nombre.lower():
        flags.append("generic_name")
    if not direccion or direccion.lower() in {"venecia", "venezia"}:
        flags.append("missing_address")
    elif direccion.isdigit():
        flags.append("numeric_only_address")
    if not fuente:
        flags.append("missing_source")

    match_time = TIME_RANGE_RE.search(subtipo)
    horario_nota = match_time.group(1).replace(" ", "") if match_time else None

    return {
        "nombre": nombre or f"{categoria} (sin nombre)",
        "categoria": categoria,
        "subtipo": subtipo or None,
        "zona": zona,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "direccion": direccion or None,
        "horario_nota": horario_nota,
        "fuente": fuente or None,
        "verified": len(flags) == 0,
        "audit_flags": flags,
    }


def iter_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    raw_candidates: list[dict[str, Any]] = []

    for row in iter_csv_rows(SRC_PLATINUM):
        lat = parse_coord(row.get("Latitud"))
        lon = parse_coord(row.get("Longitud"))
        if lat is None or lon is None or not in_comune_bounds(lat, lon):
            continue
        cat_raw = clean_text(row.get("Categoría"))
        sub_raw = clean_text(row.get("Subtipo"))
        nom_raw = clean_text(row.get("Nombre"))
        service_cat = classify_service(cat_raw, sub_raw, nom_raw)
        if not service_cat:
            continue
        zona = detect_zone(clean_text(row.get("Isla")), clean_text(row.get("Sestiere")), lat, lon)
        raw_candidates.append(
            build_record(
                nombre=nom_raw,
                categoria=service_cat,
                subtipo=sub_raw,
                zona=zona,
                lat=lat,
                lon=lon,
                direccion=clean_text(row.get("Dirección")),
                fuente=clean_text(row.get("Fuente")) or "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv",
            )
        )

    for row in iter_csv_rows(SRC_PUBLICOS):
        lat = parse_coord(row.get("Latitud"))
        lon = parse_coord(row.get("Longitud"))
        if lat is None or lon is None or not in_comune_bounds(lat, lon):
            continue
        cat_raw = clean_text(row.get("Categoría"))
        sub_raw = clean_text(row.get("Tipo_Específico"))
        nom_raw = clean_text(row.get("Nombre"))
        service_cat = classify_service(cat_raw, sub_raw, nom_raw)
        if not service_cat:
            continue
        zona = detect_zone("", clean_text(row.get("Dirección")), lat, lon)
        operador = clean_text(row.get("Operador"))
        raw_candidates.append(
            build_record(
                nombre=nom_raw,
                categoria=service_cat,
                subtipo=sub_raw or cat_raw,
                zona=zona,
                lat=lat,
                lon=lon,
                direccion=clean_text(row.get("Dirección")),
                fuente=operador or "Venecia_Servicios_Publicos.csv",
            )
        )

    for row in iter_csv_rows(SRC_NOIALTRI):
        lat = parse_coord(row.get("Latitud"))
        lon = parse_coord(row.get("Longitud"))
        if lat is None or lon is None or not in_comune_bounds(lat, lon):
            continue
        cat_raw = clean_text(row.get("Categoría"))
        sub_raw = clean_text(row.get("Subtipo"))
        nom_raw = clean_text(row.get("Nombre"))
        service_cat = classify_service(cat_raw, sub_raw, nom_raw)
        if not service_cat:
            continue
        zona = detect_zone(clean_text(row.get("Isla")), clean_text(row.get("Sestiere")), lat, lon)
        raw_candidates.append(
            build_record(
                nombre=nom_raw,
                categoria=service_cat,
                subtipo=sub_raw,
                zona=zona,
                lat=lat,
                lon=lon,
                direccion=clean_text(row.get("Dirección")),
                fuente=clean_text(row.get("Fuente")) or "Noialtri_GLOBAL_DATABASE_2026.csv",
            )
        )

    # Deduplicación espacial por categoría (<= 35 m y nombre similar o genérico)
    deduped: list[dict[str, Any]] = []
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for rec in raw_candidates:
        cat = rec["categoria"]
        norm = normalize_name(rec["nombre"])
        is_dup = False
        for existing in by_cat[cat]:
            dist = haversine_meters(rec["lat"], rec["lon"], existing["lat"], existing["lon"])
            if dist <= 35.0:
                ex_norm = normalize_name(existing["nombre"])
                if norm == ex_norm or "sinnombre" in norm or "sinnombre" in ex_norm or dist <= 15.0:
                    is_dup = True
                    break
        if not is_dup:
            by_cat[cat].append(rec)
            deduped.append(rec)

    for idx, rec in enumerate(deduped, start=1):
        rec["id"] = f"srv-{idx:04d}"

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(deduped, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Total candidatos: {len(raw_candidates)} -> Consolidados: {len(deduped)}")
    print(f"Archivo escrito: {OUT_JSON}\n")

    by_cat_zone: dict[str, Counter[str]] = defaultdict(Counter)
    unverified_by_cat: Counter[str] = Counter()
    for rec in deduped:
        by_cat_zone[rec["categoria"]][rec["zona"]] += 1
        if not rec["verified"]:
            unverified_by_cat[rec["categoria"]] += 1

    print("=== RESUMEN POR CATEGORIA Y ZONA ===")
    gaps: list[str] = []
    for cat in ALL_CATEGORIES:
        zc = by_cat_zone[cat]
        total = sum(zc.values())
        if total == 0:
            gaps.append(cat)
        print(
            f"  {cat:16s}: total={total:3d} | centro={zc['centro_historico']:3d}, "
            f"islas={zc['islas']:3d}, tierra_firme={zc['tierra_firme']:3d}, "
            f"unverified={unverified_by_cat[cat]:3d}"
        )

    print(f"\nHuecos reales (0 registros en local): {gaps}")


if __name__ == "__main__":
    main()
