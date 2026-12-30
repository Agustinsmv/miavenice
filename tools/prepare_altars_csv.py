#!/usr/bin/env python3
"""
Sanea `C:\\MiaVenice\\Documentos\\altars.csv` -> `altars_final_supabase.csv`
sin tocar `public.lugares`, `public.canales`, `public.patere` ni `C:\\MiaVenice\\web\\`.
"""

from __future__ import annotations

import csv
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
INPUT_CSV = DOCS_DIR / "altars.csv"
OUT_CSV = DOCS_DIR / "altars_final_supabase.csv"

LAT_MIN, LAT_MAX = 45.15, 45.60
LNG_MIN, LNG_MAX = 12.15, 12.60

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MOJIBAKE_RE = re.compile(r"Ã[\x80-\xbf]|Â[\x80-\xbf]|â€™|â€œ|â€|ï¿½")

USER_AGENT = "MiaVenice-AltarsPrepare/1.0 (https://miavenice.local; contact=admin@miavenice.local)"
VIEWBOX = "12.29,45.46,12.37,45.41"

TEXT_FIELDS = (
    "wiki_friendly_title",
    "sestiere",
    "parish",
    "street",
    "street_address",
    "location_italian",
    "subtype",
    "material",
    "general_subject",
    "specific_subject",
    "description_italian",
    "additional_notes_italian",
    "bibliography_italian",
)

OUT_COLUMNS = [
    "ck_id",
    "PVID",
    "rizzi_code",
    "wiki_friendly_title",
    "lat_num",
    "lng_num",
    "coord_origen",
    "coord_aproximada",
    "coord_nota",
    "sestiere",
    "parish",
    "street",
    "street_address",
    "location_italian",
    "subtype",
    "material",
    "approximate_year",
    "height_cm",
    "width_cm",
    "general_subject",
    "specific_subject",
    "description_italian",
    "additional_notes_italian",
    "bibliography_italian",
    "texto_limpio_ficha",
    "image_url",
    "image_url_segura",
    "image_url_estado",
    "missing_in_1987",
    "missing_in_2000",
    "desaparecida_en_2000",
    "texto_con_incidencias",
    "texto_es",
    "texto_en",
    "traduccion_estado",
    "traduccion_revisada",
]


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def parse_venice_coord(raw: Any, expected_prefix: str) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.startswith("-"):
        return None
    digits_only = re.sub(r"[.,\s+-]", "", s)
    if not digits_only or set(digits_only) == {"0"}:
        return None
    digits = re.sub(r"[.,\s]", "", s)
    if not digits.isdigit():
        return None
    if digits.startswith(expected_prefix) and len(digits) >= 3:
        return round(float(f"{digits[:2]}.{digits[2:]}"), 8)
    if s.count(".") == 1:
        try:
            return round(float(s), 8)
        except ValueError:
            return None
    return None


def clean_text(raw: Any) -> str:
    if raw is None:
        return ""
    s = CONTROL_CHARS_RE.sub("", str(raw).strip())
    if not s:
        return ""
    if MOJIBAKE_RE.search(s):
        try:
            rep = s.encode("latin-1").decode("utf-8")
            if rep.count("\ufffd") <= s.count("\ufffd"):
                s = rep
        except Exception:
            pass
    s = re.sub(r"\b([Nn]{1,2})\ufffd(?=\s|\d|$|[.,;:])", r"\1º", s)
    s = re.sub(r"\b([0-9]+)\ufffd(?=\s|$|[.,;:)])", r"\1º", s)
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r",{2,}", ",", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def nominatim_search(queries: list[str]) -> dict[str, Any] | None:
    for q in queries:
        params = urllib.parse.urlencode(
            {
                "format": "jsonv2",
                "q": q,
                "limit": "3",
                "viewbox": VIEWBOX,
                "bounded": "1",
            }
        )
        url = f"https://nominatim.openstreetmap.org/search?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, context=get_ssl_context(), timeout=20) as resp:
                hits = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as err:
            if "CERTIFICATE_VERIFY_FAILED" in str(err):
                with urllib.request.urlopen(req, context=ssl._create_unverified_context(), timeout=20) as resp:
                    hits = json.loads(resp.read().decode("utf-8"))
            else:
                hits = []
        time.sleep(1.05)
        if isinstance(hits, list) and hits:
            top = hits[0]
            return {
                "query": q,
                "lat": round(float(top["lat"]), 7),
                "lon": round(float(top["lon"]), 7),
                "display_name": top.get("display_name"),
            }
    return None


def main() -> None:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    out_rows: list[dict[str, Any]] = []
    origin_counts: Counter[str] = Counter()
    estado_counts: Counter[str] = Counter()
    inc_count = 0
    missing_2000_count = 0
    cs5851_info: dict[str, Any] | None = None

    for raw in rows:
        pvid = clean_text(raw.get("PVID"))
        cleaned = {f: clean_text(raw.get(f)) for f in TEXT_FIELDS}

        lat_num = parse_venice_coord(raw.get("lat") or raw.get("latitude"), "45")
        lng_num = parse_venice_coord(raw.get("lng") or raw.get("longitude"), "12")
        coords_ok = (
            lat_num is not None
            and lng_num is not None
            and LAT_MIN <= lat_num <= LAT_MAX
            and LNG_MIN <= lng_num <= LNG_MAX
        )

        if coords_ok:
            coord_origen = "original"
            coord_aprox = "false"
            coord_nota = ""
        else:
            # Intentar resolver por Nominatim/calle (caso CS5851_347)
            queries = []
            if cleaned.get("sestiere") and cleaned.get("street_address"):
                addr_num = re.sub(r"^[A-Za-z]+", "", cleaned["street_address"])
                if addr_num:
                    queries.append(f"{cleaned['sestiere']} {addr_num}, Venezia")
            if cleaned.get("street") and cleaned.get("sestiere"):
                street_q = cleaned["street"].replace("S. ", "Santa ")
                queries.append(f"{street_q}, {cleaned['sestiere']}, Venezia")

            hit = nominatim_search(queries) if queries else None
            if hit and LAT_MIN <= hit["lat"] <= LAT_MAX and LNG_MIN <= hit["lon"] <= LNG_MAX:
                lat_num = hit["lat"]
                lng_num = hit["lon"]
                coord_origen = "nominatim_calle"
                coord_aprox = "true"
                coord_nota = f"Nominatim ({hit['query']}): {hit['display_name']}"
            else:
                lat_num = ""
                lng_num = ""
                coord_origen = "sin_resolver"
                coord_aprox = "true"
                coord_nota = "Sin coordenadas válidas en origen ni match fiable en Nominatim"

            if pvid == "CS5851_347":
                cs5851_info = {
                    "PVID": pvid,
                    "lat_num": lat_num,
                    "lng_num": lng_num,
                    "coord_origen": coord_origen,
                    "coord_aproximada": coord_aprox,
                    "coord_nota": coord_nota,
                }

        has_ufffd = any("\ufffd" in cleaned.get(f, "") for f in TEXT_FIELDS)
        if has_ufffd:
            inc_count += 1

        desc = cleaned.get("description_italian", "")
        loc = cleaned.get("location_italian", "")
        notes = cleaned.get("additional_notes_italian", "")
        base_ficha = desc or " · ".join(p for p in (loc, notes) if p)
        texto_limpio_ficha = base_ficha.replace("\ufffd", "…").strip() if base_ficha else ""

        miss_2000 = str(raw.get("missing_in_2000") or "").strip().lower() in {"1", "true", "t", "yes"}
        if miss_2000:
            missing_2000_count += 1

        img = clean_text(raw.get("image_url"))
        if not img:
            img_segura = ""
            img_estado = "sin_url"
        elif img.lower().startswith("https://"):
            img_segura = img
            img_estado = "https_ok"
        else:
            img_segura = ""
            img_estado = "http_no_verificada_https"

        trad_estado = "solo_it" if has_ufffd else "pendiente_traduccion"

        origin_counts[coord_origen] += 1
        estado_counts[trad_estado] += 1

        out_rows.append(
            {
                "ck_id": clean_text(raw.get("ck_id")),
                "PVID": pvid,
                "rizzi_code": clean_text(raw.get("rizzi_code")),
                "wiki_friendly_title": cleaned["wiki_friendly_title"],
                "lat_num": lat_num,
                "lng_num": lng_num,
                "coord_origen": coord_origen,
                "coord_aproximada": coord_aprox,
                "coord_nota": coord_nota,
                "sestiere": cleaned["sestiere"],
                "parish": cleaned["parish"],
                "street": cleaned["street"],
                "street_address": cleaned["street_address"],
                "location_italian": loc,
                "subtype": cleaned["subtype"],
                "material": cleaned["material"],
                "approximate_year": clean_text(raw.get("approximate_year")),
                "height_cm": clean_text(raw.get("height_cm")),
                "width_cm": clean_text(raw.get("width_cm")),
                "general_subject": cleaned["general_subject"],
                "specific_subject": cleaned["specific_subject"],
                "description_italian": desc,
                "additional_notes_italian": notes,
                "bibliography_italian": cleaned["bibliography_italian"],
                "texto_limpio_ficha": texto_limpio_ficha,
                "image_url": img,
                "image_url_segura": img_segura,
                "image_url_estado": img_estado,
                "missing_in_1987": clean_text(raw.get("missing_in_1987")),
                "missing_in_2000": clean_text(raw.get("missing_in_2000")),
                "desaparecida_en_2000": "true" if miss_2000 else "false",
                "texto_con_incidencias": "true" if has_ufffd else "false",
                "texto_es": "",
                "texto_en": "",
                "traduccion_estado": trad_estado,
                "traduccion_revisada": "false",
            }
        )

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=OUT_COLUMNS)
        w.writeheader()
        w.writerows(out_rows)

    print("=== RESUMEN SANEADO ALTARS ===")
    print(f"Total filas en altars_final_supabase.csv: {len(out_rows)} -> {OUT_CSV}")
    print(f"Conteo coord_origen:         {dict(origin_counts)}")
    print(f"Conteo texto_con_incidencias: true={inc_count}, false={len(out_rows)-inc_count}")
    print(f"Conteo traduccion_estado:    {dict(estado_counts)}")
    print(f"Marcadas desaparecida_en_2000: {missing_2000_count}")
    print(f"Detalle CS5851_347:          {cs5851_info}")


if __name__ == "__main__":
    main()
