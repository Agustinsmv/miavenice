#!/usr/bin/env python3
"""
Limpia y prepara `C:\\MiaVenice\\Documentos\\patere.csv` sin modificar archivos
de `C:\\MiaVenice\\web\\` ni escribir en Supabase.

Genera:
  - C:\\MiaVenice\\Documentos\\patere_limpio.csv
  - C:\\MiaVenice\\Documentos\\patere_sin_coords.csv
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path
from typing import Any

INPUT_CSV = Path(r"C:\MiaVenice\Documentos\patere.csv")
OUT_CLEAN_CSV = Path(r"C:\MiaVenice\Documentos\patere_limpio.csv")
OUT_NO_COORDS_CSV = Path(r"C:\MiaVenice\Documentos\patere_sin_coords.csv")

LAT_MIN, LAT_MAX = 45.15, 45.60
LNG_MIN, LNG_MAX = 12.15, 12.60

MOJIBAKE_RE = re.compile(r"Ã[\x80-\xbf]|Â[\x80-\xbf]|â€™|â€œ|â€|ï¿½")

CLEAN_COLUMNS = [
    "ck_id",
    "PVID",
    "rizzi_code",
    "wiki_friendly_title",
    "lat_num",
    "lng_num",
    "sestiere",
    "parish",
    "street",
    "street_address",
    "location_italian",
    "subtype",
    "material",
    "approximate_year",
    "diameter_cm",
    "general_subject",
    "specific_subject",
    "description_italian",
    "additional_notes_italian",
    "bibliography_italian",
    "image_url",
    "missing_in_1987",
    "missing_in_2000",
    "desaparecida_en_2000",
]

NO_COORDS_COLUMNS = [
    "ck_id",
    "PVID",
    "rizzi_code",
    "wiki_friendly_title",
    "lat_raw",
    "lng_raw",
    "sestiere",
    "parish",
    "street",
    "street_address",
    "location_italian",
    "missing_in_1987",
    "missing_in_2000",
    "motivo_descarte",
]

TEXT_AUDIT_FIELDS = (
    "wiki_friendly_title",
    "street",
    "location_italian",
    "description_italian",
    "additional_notes_italian",
    "bibliography_italian",
)


def parse_venice_coord(raw: Any, expected_prefix: str) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None

    # Caso directo si es 0 / 0.0
    digits_only = re.sub(r"[.,\s+-]", "", s)
    if not digits_only or set(digits_only) == {"0"}:
        return None

    if s.startswith("-"):
        return None

    digits = re.sub(r"[.,\s]", "", s)
    if not digits.isdigit():
        return None

    if digits.startswith(expected_prefix) and len(digits) >= 3:
        return round(float(f"{digits[:2]}.{digits[2:]}"), 8)

    # Fallback si venía como float estándar con un único punto
    if s.count(".") == 1:
        try:
            return round(float(s), 8)
        except ValueError:
            return None
    return None


def fix_text_encoding(raw: Any) -> str:
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    if MOJIBAKE_RE.search(s):
        try:
            repaired = s.encode("latin-1").decode("utf-8")
            if repaired.count("\ufffd") <= s.count("\ufffd"):
                s = repaired
        except Exception:
            pass
    s = re.sub(r"[ \t]+", " ", s)
    return s


def is_truthy_flag(raw: Any) -> bool:
    val = str(raw or "").strip().lower()
    return val in {"1", "true", "t", "yes", "y", "si", "sì"}


def main() -> None:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)

    clean_rows: list[dict[str, Any]] = []
    no_coords_rows: list[dict[str, Any]] = []

    ck_counter: Counter[str] = Counter()
    pvid_counter: Counter[str] = Counter()
    dubious_encoding_rows = 0
    missing_1987_count = 0
    missing_2000_count = 0
    http_image_count = 0
    https_image_count = 0
    empty_image_count = 0

    for raw in rows:
        ck_id = fix_text_encoding(raw.get("ck_id"))
        pvid = fix_text_encoding(raw.get("PVID"))
        if ck_id:
            ck_counter[ck_id] += 1
        if pvid:
            pvid_counter[pvid] += 1

        lat_num = parse_venice_coord(raw.get("lat"), "45")
        lng_num = parse_venice_coord(raw.get("lng"), "12")

        # Fallback a columnas latitude/longitude si lat/lng vinieran vacíos
        if lat_num is None and raw.get("latitude"):
            lat_num = parse_venice_coord(raw.get("latitude"), "45")
        if lng_num is None and raw.get("longitude"):
            lng_num = parse_venice_coord(raw.get("longitude"), "12")

        coords_ok = (
            lat_num is not None
            and lng_num is not None
            and LAT_MIN <= lat_num <= LAT_MAX
            and LNG_MIN <= lng_num <= LNG_MAX
        )

        # Limpiar textos
        cleaned_fields = {col: fix_text_encoding(raw.get(col)) for col in CLEAN_COLUMNS if col not in {"lat_num", "lng_num", "desaparecida_en_2000"}}

        has_dubious = any(
            "\ufffd" in cleaned_fields.get(f, "") or bool(MOJIBAKE_RE.search(cleaned_fields.get(f, "")))
            for f in TEXT_AUDIT_FIELDS
        )
        if has_dubious:
            dubious_encoding_rows += 1

        miss_1987 = is_truthy_flag(cleaned_fields.get("missing_in_1987"))
        miss_2000 = is_truthy_flag(cleaned_fields.get("missing_in_2000"))
        if miss_1987:
            missing_1987_count += 1
        if miss_2000:
            missing_2000_count += 1

        img_url = cleaned_fields.get("image_url", "")
        if not img_url:
            empty_image_count += 1
        elif img_url.lower().startswith("http://"):
            http_image_count += 1
        elif img_url.lower().startswith("https://"):
            https_image_count += 1

        if coords_ok:
            out_rec = dict(cleaned_fields)
            out_rec["lat_num"] = lat_num
            out_rec["lng_num"] = lng_num
            out_rec["desaparecida_en_2000"] = "true" if miss_2000 else "false"
            clean_rows.append(out_rec)
        else:
            motivo = (
                "coords_cero_o_vacias"
                if (lat_num is None or lng_num is None)
                else f"fuera_bbox({lat_num},{lng_num})"
            )
            no_coords_rows.append(
                {
                    "ck_id": ck_id,
                    "PVID": pvid,
                    "rizzi_code": cleaned_fields.get("rizzi_code", ""),
                    "wiki_friendly_title": cleaned_fields.get("wiki_friendly_title", ""),
                    "lat_raw": str(raw.get("lat") or "").strip(),
                    "lng_raw": str(raw.get("lng") or "").strip(),
                    "sestiere": cleaned_fields.get("sestiere", ""),
                    "parish": cleaned_fields.get("parish", ""),
                    "street": cleaned_fields.get("street", ""),
                    "street_address": cleaned_fields.get("street_address", ""),
                    "location_italian": cleaned_fields.get("location_italian", ""),
                    "missing_in_1987": cleaned_fields.get("missing_in_1987", ""),
                    "missing_in_2000": cleaned_fields.get("missing_in_2000", ""),
                    "motivo_descarte": motivo,
                }
            )

    with OUT_CLEAN_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CLEAN_COLUMNS)
        writer.writeheader()
        writer.writerows(clean_rows)

    with OUT_NO_COORDS_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=NO_COORDS_COLUMNS)
        writer.writeheader()
        writer.writerows(no_coords_rows)

    dup_ck = {k: v for k, v in ck_counter.items() if v > 1}
    dup_pvid = {k: v for k, v in pvid_counter.items() if v > 1}

    print("=== RESUMEN LIMPIEZA PATERE.CSV ===")
    print(f"Total filas leídas:                {len(rows)}")
    print(f"Filas limpias con coords válidas:  {len(clean_rows)} -> {OUT_CLEAN_CSV}")
    print(f"Filas descartadas sin coords:      {len(no_coords_rows)} -> {OUT_NO_COORDS_CSV}")
    print(f"Duplicados ck_id:                  {len(dup_ck)} {list(dup_ck.items())[:5] if dup_ck else ''}")
    print(f"Duplicados PVID:                   {len(dup_pvid)} {list(dup_pvid.items())[:5] if dup_pvid else ''}")
    print(f"Filas con caracteres dudosos/U+FFFD: {dubious_encoding_rows}")
    print(f"Marcadas missing_in_1987:          {missing_1987_count}")
    print(f"Marcadas missing_in_2000:          {missing_2000_count}")
    print(
        f"image_url -> http://: {http_image_count} | https://: {https_image_count} | vacías: {empty_image_count}"
    )


if __name__ == "__main__":
    main()
