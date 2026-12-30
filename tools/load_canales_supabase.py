#!/usr/bin/env python3
"""
Genera `C:\\MiaVenice\\tools\\load_canales_supabase.sql` (con DROP VIEW IF EXISTS
y columnas reales `intro_it_raw` / `intro_it_publico`) y permite ejecutar el
UPSERT de los 182 registros vía PostgREST con `--apply`.

Por defecto corre en modo `--dry-run` (SIN escribir en Supabase).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_dryrun as dry  # noqa: E402
import prepare_canales_load as prep  # noqa: E402

DRYRUN_LOAD_PATH = TOOLS_DIR / "canales_load_dryrun.json"
RAW_CANALES_PATH = Path(r"C:\MiaVenice\canales.json")
OUT_SQL_PATH = TOOLS_DIR / "load_canales_supabase.sql"
ENV_PATH = TOOLS_DIR.parent / "scripts" / ".env"

DDL_SQL = """-- ============================================================================
-- MiaVenice — Tabla public.canales, vista public.canales_publicos y UPSERT (182)
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.canales (
  id bigserial PRIMARY KEY,
  ck_id text UNIQUE NOT NULL,
  birth_id text UNIQUE,
  gis_id text,
  nombre text,
  nombre_tiene_ufffd boolean NOT NULL DEFAULT false,
  latitud double precision,
  longitud double precision,
  coords_origen text,
  geom geometry(Point, 4326),
  shape_geom geometry(MultiPolygon, 4326),
  length_m double precision,
  area_m2 double precision,
  average_depth_m double precision,
  target_depth_cm double precision,
  insula_number text,
  ismar_links text,
  intro_it_raw text,
  intro_it_limpio boolean NOT NULL DEFAULT false,
  intro_it_publico text GENERATED ALWAYS AS (CASE WHEN intro_it_limpio THEN intro_it_raw ELSE NULL END) STORED,
  fuente text DEFAULT 'MERGE Canals (Venice Time Machine / WPI, 2013)',
  creado_en timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_canales_geom ON public.canales USING gist (geom);
CREATE INDEX IF NOT EXISTS idx_canales_shape_geom ON public.canales USING gist (shape_geom);

DROP VIEW IF EXISTS public.canales_publicos;

CREATE VIEW public.canales_publicos AS
SELECT
  id,
  ck_id,
  birth_id,
  gis_id,
  nombre,
  latitud,
  longitud,
  coords_origen,
  ST_AsGeoJSON(geom) AS geom_geojson,
  ST_AsGeoJSON(shape_geom) AS shape_geojson,
  length_m,
  area_m2,
  average_depth_m,
  target_depth_cm,
  insula_number,
  ismar_links,
  CASE WHEN intro_it_limpio THEN intro_it_raw ELSE NULL END AS intro_it,
  fuente
FROM public.canales
WHERE geom IS NOT NULL
  AND nombre IS NOT NULL
  AND nombre_tiene_ufffd = false;

GRANT SELECT ON public.canales_publicos TO anon, authenticated;
"""


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def sql_literal(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


def ring_to_wkt(ring: list[list[float]]) -> str:
    return "(" + ", ".join(f"{float(pt[0])} {float(pt[1])}" for pt in ring) + ")"


def polygon_to_wkt(rings: list[list[list[float]]]) -> str:
    return "(" + ", ".join(ring_to_wkt(r) for r in rings) + ")"


def geojson_to_multipolygon_ewkt(geom: dict[str, Any]) -> str:
    stype = geom.get("type")
    coords = geom.get("coordinates") or []
    if stype == "Polygon":
        polys = [polygon_to_wkt(coords)]
    elif stype == "MultiPolygon":
        polys = [polygon_to_wkt(poly) for poly in coords]
    else:
        raise ValueError(f"Tipo GeoJSON no soportado: {stype}")
    return "SRID=4326;MULTIPOLYGON(" + ", ".join(polys) + ")"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Genera load_canales_supabase.sql y opcionalmente aplica el UPSERT (--apply)."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Ejecuta el UPSERT de los 182 registros vía PostgREST en public.canales.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Modo dry-run (por defecto si no se pasa --apply).",
    )
    args = parser.parse_args()

    if not DRYRUN_LOAD_PATH.exists():
        raise FileNotFoundError(f"No se encontró {DRYRUN_LOAD_PATH}")
    if not RAW_CANALES_PATH.exists():
        raise FileNotFoundError(f"No se encontró {RAW_CANALES_PATH}")

    records = json.loads(DRYRUN_LOAD_PATH.read_text(encoding="utf-8"))
    raw_rows = json.loads(RAW_CANALES_PATH.read_text(encoding="utf-8"))

    shapes_by_ck: dict[str, dict[str, Any]] = {}
    for raw in raw_rows:
        geom, _fmt = prep.unwrap_shape(raw.get("shape"))
        if geom is not None and raw.get("ck_id"):
            shapes_by_ck[str(raw["ck_id"])] = geom

    upsert_rows_sql: list[str] = []
    rest_rows: list[dict[str, Any]] = []

    visible_count = 0
    waiting_coords_2fis = 0
    waiting_coords_null = 0
    waiting_name_ufffd = 0
    with_shape_count = 0
    intro_it_clean_count = 0

    for rec in records:
        birth_id = str(rec.get("birth_id") or "")
        ck_id = str(rec.get("ck_id") or "")
        nombre = rec.get("nombre")
        lat = rec.get("latitud")
        lng = rec.get("longitud")

        if birth_id == "2FIS":
            coords_origen = "anomalia_lng_eq_lat"
            lat = None
            lng = None
        elif lat is None or lng is None:
            coords_origen = "null_pendiente"
        else:
            coords_origen = rec.get("coords_origen") or "original"

        has_geom = lat is not None and lng is not None
        geom_sql = f"ST_SetSRID(ST_MakePoint({lng}, {lat}), 4326)" if has_geom else "NULL"
        geom_ewkt = f"SRID=4326;POINT({lng} {lat})" if has_geom else None

        shape_geojson = shapes_by_ck.get(ck_id)
        if shape_geojson is not None:
            with_shape_count += 1
            geojson_str = json.dumps(shape_geojson, ensure_ascii=False, separators=(",", ":"))
            shape_sql = f"ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON({sql_literal(geojson_str)}), 4326))"
            shape_ewkt = geojson_to_multipolygon_ewkt(shape_geojson)
        else:
            shape_sql = "NULL"
            shape_ewkt = None

        nombre_tiene_ufffd = bool(nombre and "\ufffd" in nombre)
        intro_it_raw = rec.get("intro_it")
        intro_it_limpio = bool(intro_it_raw and "\ufffd" not in intro_it_raw)
        intro_it_publico = intro_it_raw if intro_it_limpio else None
        if intro_it_limpio:
            intro_it_clean_count += 1

        ismar_val = rec.get("ismar_links")
        if ismar_val is not None and not isinstance(ismar_val, str):
            ismar_val = json.dumps(ismar_val, ensure_ascii=False)

        is_visible = has_geom and bool(nombre) and (not nombre_tiene_ufffd)
        if is_visible:
            visible_count += 1
        else:
            if birth_id == "2FIS":
                waiting_coords_2fis += 1
            elif not has_geom:
                waiting_coords_null += 1
            if has_geom and nombre_tiene_ufffd:
                waiting_name_ufffd += 1

        rest_rows.append(
            {
                "ck_id": ck_id,
                "birth_id": birth_id,
                "gis_id": rec.get("gis_id"),
                "nombre": nombre,
                "nombre_tiene_ufffd": nombre_tiene_ufffd,
                "latitud": lat,
                "longitud": lng,
                "coords_origen": coords_origen,
                "geom": geom_ewkt,
                "shape_geom": shape_ewkt,
                "length_m": rec.get("length_m"),
                "area_m2": rec.get("area_m2"),
                "average_depth_m": rec.get("average_depth_m"),
                "target_depth_cm": rec.get("target_depth_cm"),
                "insula_number": rec.get("insula_number"),
                "ismar_links": ismar_val,
                "intro_it_raw": intro_it_raw,
                "intro_it_limpio": intro_it_limpio,
                "fuente": "MERGE Canals (Venice Time Machine / WPI, 2013)",
            }
        )

        upsert_rows_sql.append(
            "  ("
            + ", ".join(
                [
                    sql_literal(ck_id),
                    sql_literal(birth_id),
                    sql_literal(rec.get("gis_id")),
                    sql_literal(nombre),
                    sql_literal(nombre_tiene_ufffd),
                    sql_literal(lat),
                    sql_literal(lng),
                    sql_literal(coords_origen),
                    geom_sql,
                    shape_sql,
                    sql_literal(rec.get("length_m")),
                    sql_literal(rec.get("area_m2")),
                    sql_literal(rec.get("average_depth_m")),
                    sql_literal(rec.get("target_depth_cm")),
                    sql_literal(rec.get("insula_number")),
                    sql_literal(ismar_val),
                    sql_literal(intro_it_raw),
                    sql_literal(intro_it_limpio),
                    sql_literal("MERGE Canals (Venice Time Machine / WPI, 2013)"),
                ]
            )
            + ")"
        )

    upsert_sql = (
        "\nINSERT INTO public.canales (\n"
        "  ck_id, birth_id, gis_id, nombre, nombre_tiene_ufffd,\n"
        "  latitud, longitud, coords_origen, geom, shape_geom,\n"
        "  length_m, area_m2, average_depth_m, target_depth_cm,\n"
        "  insula_number, ismar_links, intro_it_raw, intro_it_limpio, fuente\n"
        ") VALUES\n"
        + ",\n".join(upsert_rows_sql)
        + "\nON CONFLICT (ck_id) DO UPDATE SET\n"
        "  birth_id = EXCLUDED.birth_id,\n"
        "  gis_id = EXCLUDED.gis_id,\n"
        "  nombre = EXCLUDED.nombre,\n"
        "  nombre_tiene_ufffd = EXCLUDED.nombre_tiene_ufffd,\n"
        "  latitud = EXCLUDED.latitud,\n"
        "  longitud = EXCLUDED.longitud,\n"
        "  coords_origen = EXCLUDED.coords_origen,\n"
        "  geom = EXCLUDED.geom,\n"
        "  shape_geom = EXCLUDED.shape_geom,\n"
        "  length_m = EXCLUDED.length_m,\n"
        "  area_m2 = EXCLUDED.area_m2,\n"
        "  average_depth_m = EXCLUDED.average_depth_m,\n"
        "  target_depth_cm = EXCLUDED.target_depth_cm,\n"
        "  insula_number = EXCLUDED.insula_number,\n"
        "  ismar_links = EXCLUDED.ismar_links,\n"
        "  intro_it_raw = EXCLUDED.intro_it_raw,\n"
        "  intro_it_limpio = EXCLUDED.intro_it_limpio,\n"
        "  fuente = EXCLUDED.fuente;\n"
    )

    OUT_SQL_PATH.write_text(DDL_SQL + upsert_sql, encoding="utf-8")

    waiting_total = len(records) - visible_count
    print("=== LOAD CANALES SUPABASE ===")
    print(f"SQL actualizado:                 {OUT_SQL_PATH}")
    print(f"Total en borrador:               {len(records)}")
    print(f"Esperados en canales_publicos:   {visible_count}")
    print(f"En espera en public.canales:     {waiting_total}")
    print(f"  - 2FIS (anomalia_lng_eq_lat):  {waiting_coords_2fis}")
    print(f"  - Sin geom (null_pendiente):   {waiting_coords_null}")
    print(f"  - Con geom pero nombre U+FFFD: {waiting_name_ufffd}")
    print(f"Con shape_geom (MultiPolygon):   {with_shape_count}")
    print(f"Con intro_it_limpio = true:      {intro_it_clean_count}")

    if not args.apply:
        print("\nModo dry-run activo: no se ha escrito nada en Supabase.")
        return

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    upserted = 0
    batch_size = 50
    for i in range(0, len(rest_rows), batch_size):
        chunk = rest_rows[i : i + batch_size]
        req = urllib.request.Request(
            f"{supabase_url}/rest/v1/canales?on_conflict=ck_id",
            data=json.dumps(chunk).encode("utf-8"),
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=minimal",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, context=dry.get_ssl_context(), timeout=30):
                upserted += len(chunk)
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Error HTTP {err.code} en lote {i}-{i+len(chunk)}: {body}") from err

    print(f"\nUPSERT completado en Supabase: {upserted} registros procesados.")

    # Verificación en lectura
    all_c = dry.http_get_json(
        f"{supabase_url}/rest/v1/canales?select=ck_id,shape_geom,nombre_tiene_ufffd,birth_id,nombre&limit=1000",
        headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
    )
    pub_c = dry.http_get_json(
        f"{supabase_url}/rest/v1/canales_publicos?select=ck_id,birth_id,nombre,latitud,longitud,coords_origen,length_m,average_depth_m,geom_geojson,shape_geojson&limit=1000",
        headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
    )
    print(f"VERIFICACION -> total_canales={len(all_c)}, visibles_publicos={len(pub_c)}")
    print(f"shape_geom NOT NULL en canales: {sum(1 for r in all_c if r.get('shape_geom'))}")
    ufffd_list = [(r['ck_id'], r['birth_id'], r['nombre']) for r in all_c if r.get('nombre_tiene_ufffd')]
    print(f"nombre_tiene_ufffd=true ({len(ufffd_list)}): {json.dumps(ufffd_list, ensure_ascii=False)}")
    ex_pub = next((r for r in pub_c if r.get('shape_geojson')), pub_c[0] if pub_c else None)
    if ex_pub:
        ex_out = dict(ex_pub)
        if ex_out.get("shape_geojson"):
            ex_out["shape_geojson"] = str(ex_out["shape_geojson"])[:140] + "..."
        print(f"Ejemplo canales_publicos: {json.dumps(ex_out, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
