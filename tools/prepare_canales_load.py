#!/usr/bin/env python3
"""
Preparación en seco (SOLO LECTURA, sin escribir en Supabase ni tocar web/) de
C:\\MiaVenice\\canales.json.

Genera:
  - C:\\MiaVenice\\tools\\canales_load_dryrun.json
  - C:\\MiaVenice\\tools\\canales_issues_dryrun.json
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

INPUT_PATH = Path(r"C:\MiaVenice\canales.json")
TOOLS_DIR = Path(__file__).resolve().parent
OUT_LOAD_PATH = TOOLS_DIR / "canales_load_dryrun.json"
OUT_ISSUES_PATH = TOOLS_DIR / "canales_issues_dryrun.json"

LAT_MIN, LAT_MAX = 45.2, 45.6
LNG_MIN, LNG_MAX = 12.1, 12.6


def parse_content(raw_content: Any) -> dict[str, Any]:
    if isinstance(raw_content, dict):
        return raw_content
    if isinstance(raw_content, str):
        cur: Any = raw_content.strip()
        for _ in range(2):
            if isinstance(cur, str):
                try:
                    cur = json.loads(cur)
                except Exception:
                    return {}
        if isinstance(cur, dict):
            return cur
    return {}


def unwrap_shape(raw_shape: Any) -> tuple[dict[str, Any] | None, str]:
    """
    Inspecciona shape incluyendo anidado shape['shape'] o string JSON.
    Devuelve (geojson_geom_o_None, formato_encontrado).
    """
    cur = raw_shape
    depth = 0
    while cur is not None and depth < 4:
        depth += 1
        if isinstance(cur, str):
            try:
                cur = json.loads(cur)
                continue
            except Exception:
                return None, "invalid_str"
        if isinstance(cur, dict):
            if "type" in cur and "coordinates" in cur:
                stype = cur.get("type")
                coords = cur.get("coordinates")
                if stype in {"Polygon", "MultiPolygon"} and isinstance(coords, list) and coords:
                    return cur, f"geojson_{stype.lower()}"
                return None, f"unsupported_{stype}"
            if "shape" in cur:
                cur = cur.get("shape")
                continue
            if "geometry" in cur:
                cur = cur.get("geometry")
                continue
            return None, "dict_sin_geom"
        return None, "otro"
    return None, "null"


def compute_centroid_from_geojson(geom: dict[str, Any]) -> tuple[float, float] | None:
    """Calcula centroide simple (bbox center del primer anillo exterior) de Polygon/MultiPolygon."""
    stype = geom.get("type")
    coords = geom.get("coordinates")
    if not coords:
        return None
    ring = None
    if stype == "Polygon" and isinstance(coords[0], list):
        ring = coords[0]
    elif stype == "MultiPolygon" and isinstance(coords[0], list) and coords[0]:
        ring = coords[0][0]
    if not ring:
        return None

    pts = [p for p in ring if isinstance(p, list) and len(p) >= 2]
    if not pts:
        return None
    lons = [float(p[0]) for p in pts]
    lats = [float(p[1]) for p in pts]
    return round((min(lats) + max(lats)) / 2.0, 8), round((min(lons) + max(lons)) / 2.0, 8)


def to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        s = val.strip().replace(",", ".")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def clean_text(raw: Any) -> str:
    if raw is None:
        return ""
    s = html.unescape(str(raw))
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def main() -> None:
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_PATH}")

    rows = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    records_clean: list[dict[str, Any]] = []
    in_bbox_ids: list[str] = []
    named_no_coords: list[dict[str, Any]] = []
    case_2fis: dict[str, Any] | None = None
    empty_records: list[str] = []

    shape_stats: dict[str, int] = {}
    centroid_rescued = 0
    ufffd_name_count = 0
    ufffd_intro_it_count = 0
    ufffd_intro_en_count = 0
    ismar_count = 0

    for row in rows:
        birth_id = clean_text(row.get("birth_id")) or clean_text(row.get("ck_id"))
        content = parse_content(row.get("content"))

        name = clean_text(content.get("Name"))
        intro_it = clean_text(content.get("Introduzione (Italiano)"))
        intro_en = clean_text(content.get("Introduction (English)"))

        if "\ufffd" in name:
            ufffd_name_count += 1
        if "\ufffd" in intro_it:
            ufffd_intro_it_count += 1
        if "\ufffd" in intro_en:
            ufffd_intro_en_count += 1

        geom, shape_fmt = unwrap_shape(row.get("shape"))
        shape_stats[shape_fmt] = shape_stats.get(shape_fmt, 0) + 1

        raw_lat = to_float(row.get("lat"))
        raw_lng = to_float(row.get("lng"))
        coords_valid_orig = (
            raw_lat is not None
            and raw_lng is not None
            and LAT_MIN <= raw_lat <= LAT_MAX
            and LNG_MIN <= raw_lng <= LNG_MAX
        )

        lat_final = raw_lat if coords_valid_orig else None
        lng_final = raw_lng if coords_valid_orig else None
        coords_origen = "original" if coords_valid_orig else None

        if not coords_valid_orig and geom is not None:
            cent = compute_centroid_from_geojson(geom)
            if cent and LAT_MIN <= cent[0] <= LAT_MAX and LNG_MIN <= cent[1] <= LNG_MAX:
                lat_final, lng_final = cent
                coords_origen = "shape_centroid"
                centroid_rescued += 1

        if coords_valid_orig:
            in_bbox_ids.append(birth_id)
        elif raw_lat is not None and raw_lng is not None and abs(raw_lat - raw_lng) < 1e-6:
            case_2fis = {
                "birth_id": birth_id,
                "Name": name,
                "raw_lat": raw_lat,
                "raw_lng": raw_lng,
                "rescued_lat": lat_final,
                "rescued_lng": lng_final,
                "coords_origen": coords_origen,
            }
        elif name:
            named_no_coords.append(
                {
                    "birth_id": birth_id,
                    "Name": name,
                    "rescued_lat": lat_final,
                    "rescued_lng": lng_final,
                    "coords_origen": coords_origen,
                }
            )
        else:
            empty_records.append(birth_id)

        ismar_links = content.get("ISMAR Links") or content.get("ismar_links") or None
        if ismar_links:
            ismar_count += 1

        # Solo incluimos en el borrador cargable los registros con nombre o coordenadas válidas
        if name or (lat_final is not None and lng_final is not None):
            records_clean.append(
                {
                    "ck_id": row.get("ck_id"),
                    "birth_id": birth_id,
                    "gis_id": clean_text(content.get("GIS Id")) or None,
                    "nombre": name or None,
                    "latitud": lat_final,
                    "longitud": lng_final,
                    "coords_origen": coords_origen,
                    "has_shape": geom is not None,
                    "shape_type": geom.get("type") if geom else None,
                    "length_m": to_float(content.get("Length (m)")),
                    "area_m2": to_float(content.get("Area (m^2)")),
                    "average_depth_m": to_float(content.get("Average Depth (m)")),
                    "target_depth_cm": to_float(content.get("Target Depth (cm)")),
                    "insula_number": clean_text(content.get("Insula Number")) or None,
                    "ismar_links": ismar_links,
                    "intro_it": intro_it or None,
                    "has_ufffd_name": "\ufffd" in name,
                    "has_ufffd_intro_it": "\ufffd" in intro_it,
                    "intro_en_raw": intro_en or None,
                    "has_ufffd_intro_en": "\ufffd" in intro_en,
                }
            )

    issues_report = {
        "total_json": len(rows),
        "records_in_load_draft": len(records_clean),
        "shape_stats": shape_stats,
        "centroid_rescued_from_shape": centroid_rescued,
        "in_bbox_count": len(in_bbox_ids),
        "named_without_orig_coords_count": len(named_no_coords),
        "named_without_orig_coords": named_no_coords,
        "case_2fis": case_2fis,
        "empty_records_count": len(empty_records),
        "empty_records_ids": empty_records,
        "encoding_ufffd_after_clean": {
            "name": ufffd_name_count,
            "intro_it": ufffd_intro_it_count,
            "intro_en": ufffd_intro_en_count,
        },
        "with_ismar_links": ismar_count,
        "proposed_schema": {
            "table_or_extension": "public.canales (tabla dedicada) o extension de public.lugares + geometrias",
            "recommended_columns": [
                "ck_id text PRIMARY KEY",
                "birth_id text UNIQUE",
                "gis_id text",
                "nombre text",
                "latitud double precision",
                "longitud double precision",
                "geom geometry(Point, 4326)",
                "shape_geom geometry(MultiPolygon, 4326) (si existe shape)",
                "length_m double precision",
                "area_m2 double precision",
                "average_depth_m double precision",
                "target_depth_cm double precision",
                "insula_number text",
                "ismar_links jsonb/text",
                "intro_it text",
            ],
        },
    }

    OUT_LOAD_PATH.write_text(
        json.dumps(records_clean, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    OUT_ISSUES_PATH.write_text(
        json.dumps(issues_report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("=== RESUMEN DRY-RUN CANALES ===")
    print(f"Total registros JSON:           {len(rows)}")
    print(f"En borrador cargable:           {len(records_clean)}")
    print(f"Shape stats (incl. anidado):    {shape_stats}")
    print(f"Rescatados por centroide shape: {centroid_rescued}")
    print(f"En bbox original:               {len(in_bbox_ids)}")
    print(f"Con Name sin coords originales: {len(named_no_coords)} -> {[x['birth_id'] for x in named_no_coords]}")
    print(f"Caso 2FIS (lng == lat):         {case_2fis}")
    print(f"Registros vacíos (sin Name/co): {len(empty_records)}")
    print(
        "Conservan U+FFFD tras limpieza: "
        f"name={ufffd_name_count}, intro_it={ufffd_intro_it_count}, intro_en={ufffd_intro_en_count}"
    )
    print(f"Con ISMAR Links:                {ismar_count}")
    print(f"Borrador guardado en: {OUT_LOAD_PATH}")
    print(f"Incidencias en:       {OUT_ISSUES_PATH}")


if __name__ == "__main__":
    main()
