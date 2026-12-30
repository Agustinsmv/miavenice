#!/usr/bin/env python3
"""
Auditoría en seco (SOLO LECTURA) de C:\\MiaVenice\\canales.json.
No modifica archivos existentes ni escribe en Supabase.

Genera:
  - C:\\MiaVenice\\tools\\canals_audit_dryrun.json
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

INPUT_PATH = Path(r"C:\MiaVenice\canales.json")
OUT_PATH = Path(__file__).resolve().parent / "canals_audit_dryrun.json"

LAT_MIN, LAT_MAX = 45.2, 45.6
LNG_MIN, LNG_MAX = 12.1, 12.6

MOJIBAKE_RE = re.compile(r"\ufffd|Ã[\x80-\xbf]|Â[\x80-\xbf]|â€™|â€œ|â€|ï¿½")


def parse_content(raw_content: Any) -> tuple[dict[str, Any], str]:
    """Devuelve (content_dict, tipo_origen: 'dict'|'json_str'|'invalid')."""
    if isinstance(raw_content, dict):
        return raw_content, "dict"
    if isinstance(raw_content, str):
        cur: Any = raw_content.strip()
        for _ in range(2):
            if isinstance(cur, str):
                try:
                    cur = json.loads(cur)
                except Exception:
                    return {}, "invalid"
        if isinstance(cur, dict):
            return cur, "json_str"
    return {}, "invalid"


def is_valid_polygon_shape(shape: Any) -> tuple[bool, str | None]:
    if not isinstance(shape, dict):
        return False, None
    stype = shape.get("type")
    coords = shape.get("coordinates")
    if stype in {"Polygon", "MultiPolygon"} and isinstance(coords, list) and len(coords) > 0:
        return True, str(stype)
    return False, str(stype) if stype else None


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


def non_empty_str(val: Any) -> str:
    return str(val).strip() if val is not None else ""


def has_encoding_issues(text: str) -> bool:
    return bool(text and MOJIBAKE_RE.search(text))


def main() -> None:
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_PATH}")

    rows = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    total = len(rows)

    counts = {
        "total_registros": total,
        "content_dict": 0,
        "content_json_str": 0,
        "content_invalid": 0,
        "shape_valido": 0,
        "shape_polygon": 0,
        "shape_multipolygon": 0,
        "shape_null_o_invalido": 0,
        "coords_numericas_y_en_bbox": 0,
        "coords_anomalas_o_null": 0,
        "con_name": 0,
        "con_intro_it": 0,
        "con_intro_en": 0,
        "textos_con_encoding_roto": 0,
        "con_average_depth": 0,
        "con_length": 0,
        "con_area": 0,
    }

    coord_anomalies: list[dict[str, Any]] = []
    named_without_shape: list[dict[str, Any]] = []
    encoding_examples: list[dict[str, Any]] = []
    parsed_examples: list[dict[str, Any]] = []

    for row in rows:
        birth_id = non_empty_str(row.get("birth_id")) or non_empty_str(row.get("ck_id"))
        content, c_kind = parse_content(row.get("content"))
        if c_kind == "dict":
            counts["content_dict"] += 1
        elif c_kind == "json_str":
            counts["content_json_str"] += 1
        else:
            counts["content_invalid"] += 1

        name = non_empty_str(content.get("Name"))
        if name:
            counts["con_name"] += 1

        intro_it = non_empty_str(content.get("Introduzione (Italiano)"))
        intro_en = non_empty_str(content.get("Introduction (English)"))
        if intro_it:
            counts["con_intro_it"] += 1
        if intro_en:
            counts["con_intro_en"] += 1

        if has_encoding_issues(name) or has_encoding_issues(intro_it) or has_encoding_issues(intro_en):
            counts["textos_con_encoding_roto"] += 1
            if len(encoding_examples) < 5:
                encoding_examples.append({"birth_id": birth_id, "Name": name})

        avg_depth = non_empty_str(content.get("Average Depth (m)"))
        length_m = non_empty_str(content.get("Length (m)"))
        area_m2 = non_empty_str(content.get("Area (m^2)"))
        if avg_depth:
            counts["con_average_depth"] += 1
        if length_m:
            counts["con_length"] += 1
        if area_m2:
            counts["con_area"] += 1

        valid_shape, shape_type = is_valid_polygon_shape(row.get("shape"))
        if valid_shape:
            counts["shape_valido"] += 1
            if shape_type == "Polygon":
                counts["shape_polygon"] += 1
            elif shape_type == "MultiPolygon":
                counts["shape_multipolygon"] += 1
        else:
            counts["shape_null_o_invalido"] += 1
            if name:
                named_without_shape.append(
                    {
                        "birth_id": birth_id,
                        "Name": name,
                        "lat": row.get("lat"),
                        "lng": row.get("lng"),
                    }
                )

        lat = to_float(row.get("lat"))
        lng = to_float(row.get("lng"))
        if lat is not None and lng is not None and LAT_MIN <= lat <= LAT_MAX and LNG_MIN <= lng <= LNG_MAX:
            counts["coords_numericas_y_en_bbox"] += 1
        else:
            counts["coords_anomalas_o_null"] += 1
            reason = (
                "null_o_no_numericas"
                if (lat is None or lng is None)
                else ("lng_igual_lat" if abs(lat - lng) < 1e-6 else "fuera_bbox")
            )
            coord_anomalies.append(
                {
                    "birth_id": birth_id,
                    "Name": name or None,
                    "lat": row.get("lat"),
                    "lng": row.get("lng"),
                    "motivo": reason,
                }
            )

        if (
            len(parsed_examples) < 3
            and name
            and valid_shape
            and lat is not None
            and lng is not None
            and LAT_MIN <= lat <= LAT_MAX
            and LNG_MIN <= lng <= LNG_MAX
            and intro_it
            and length_m
            and avg_depth
        ):
            parsed_examples.append(
                {
                    "birth_id": birth_id,
                    "Name": name,
                    "lat": lat,
                    "lng": lng,
                    "Length (m)": length_m,
                    "Average Depth (m)": avg_depth,
                    "Area (m^2)": area_m2 or None,
                    "shape_type": shape_type,
                    "intro_it_160": intro_it[:160],
                }
            )

    summary = {
        "counts": counts,
        "coord_anomalies": coord_anomalies,
        "named_without_shape": named_without_shape,
        "encoding_examples": encoding_examples,
        "examples": parsed_examples,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== TABLA DE CONTEOS (canales.json) ===")
    for k, v in counts.items():
        print(f"  {k}: {v}")

    print(f"\n=== ANOMALIAS DE COORDENADAS ({len(coord_anomalies)}) ===")
    for a in coord_anomalies:
        print(f"  - {a['birth_id']} | Name={a['Name']} | lat={a['lat']} | lng={a['lng']} | motivo={a['motivo']}")

    print(f"\n=== CON NAME PERO SHAPE NULL/INVALIDO ({len(named_without_shape)}) ===")
    for s in named_without_shape:
        print(f"  - {s['birth_id']} | Name={s['Name']} | lat={s['lat']} | lng={s['lng']}")

    print("\n=== 3 EJEMPLOS REALES PARSEADOS ===")
    for ex in parsed_examples:
        print(
            f"- {ex['birth_id']} | {ex['Name']} | ({ex['lat']}, {ex['lng']}) | "
            f"Length={ex['Length (m)']} m | AvgDepth={ex['Average Depth (m)']} m | "
            f"shape={ex['shape_type']} | intro_it={ex['intro_it_160']!r}"
        )

    print(f"\nResumen guardado en: {OUT_PATH}")


if __name__ == "__main__":
    main()
