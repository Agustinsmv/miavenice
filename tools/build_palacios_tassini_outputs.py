"""Genera GeoJSON, JSON de no geolocalizados y SQL para public.palacios_tassini."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
CSV_PATH = DOCS_DIR / "tassini_palacios_geo_candidatos.csv"
JSON_PATH = DOCS_DIR / "tassini_palacios_trilingue.json"

OUT_GEOJSON = DOCS_DIR / "tassini_palacios_capa.geojson"
OUT_NO_GEO = DOCS_DIR / "tassini_palacios_no_geolocalizados.json"
OUT_SQL = DOCS_DIR / "create_palacios_tassini.sql"
FUENTES_PATH = DOCS_DIR / "tassini_fuentes_externas.json"


def clean_titulo(raw_h1: str, fallback: str) -> str:
    text = (raw_h1 or fallback or "").strip()
    return re.sub(r"^\d+\.\s*", "", text)


def clean_descripcion(texto_integro: str) -> str:
    if not texto_integro:
        return ""
    lines = texto_integro.splitlines()
    out: list[str] = []
    skipped_header = False
    for line in lines:
        s = line.strip()
        if not skipped_header:
            if s.startswith("# ") or (s.startswith("*Part") and s.endswith("*")) or s == "":
                if s.startswith("*Part") and s.endswith("*"):
                    skipped_header = True
                continue
            skipped_header = True
        out.append(line)
    return "\n".join(out).strip()


def sql_literal(val: str | int | float | None) -> str:
    if val is None or val == "":
        return "NULL"
    if isinstance(val, (int, float)):
        return str(val)
    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


def sql_jsonb_literal(val: list | dict | None) -> str:
    if not val:
        return "NULL"
    raw = json.dumps(val, ensure_ascii=False)
    escaped = raw.replace("'", "''")
    return f"'{escaped}'::jsonb"


def main() -> None:
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.DictReader(f))

    with open(JSON_PATH, "r", encoding="utf-8") as f:
        trilingue = json.load(f)

    fuentes_by_num = {}
    if FUENTES_PATH.exists():
        fuentes_by_num = json.loads(FUENTES_PATH.read_text(encoding="utf-8"))

    by_num = {int(item["numero"]): item for item in trilingue}
    by_slug = {item["slug"]: item for item in trilingue}

    features = []
    no_geolocalizados = []
    insert_statements = []

    for row in csv_rows:
        numero = int(row["numero"])
        slug = row["slug"].strip()
        item = by_num.get(numero) or by_slug.get(slug)
        if not item:
            raise ValueError(f"No se encontró cruce en JSON para #{numero} ({slug})")

        fichas = item.get("fichas", {})
        fallback_title = row.get("titulo_completo_h1") or item.get("titulo_completo_h1") or row.get("nombre_principal", "")

        nombre_es = clean_titulo(fichas.get("es", {}).get("titulo_h1", ""), fallback_title)
        nombre_en = clean_titulo(fichas.get("en", {}).get("titulo_h1", ""), fallback_title)
        nombre_it = clean_titulo(fichas.get("it", {}).get("titulo_h1", ""), fallback_title)

        descripcion_es = clean_descripcion(fichas.get("es", {}).get("texto_integro", ""))
        descripcion_en = clean_descripcion(fichas.get("en", {}).get("texto_integro", ""))
        descripcion_it = clean_descripcion(fichas.get("it", {}).get("texto_integro", ""))

        sestiere = (row.get("sestiere_normalizado") or "").strip()
        parroquia = (row.get("parroquia_normalizada") or "").strip()
        numero_anagrafico = (row.get("numero_anagrafico") or "").strip()
        canal_o_calle = (row.get("canal_o_calle_principal") or "").strip()
        ubicacion_exacta = (row.get("ubicacion_exacta") or "").strip()
        estado_fisico = (row.get("estado_fisico") or "").strip()
        wikidata_qid = (row.get("wikidata_qid") or "").strip()
        fuente_geo = (row.get("fuente_geo") or "").strip()
        estado_revision = (row.get("estado_revision") or "").strip()
        notas = (row.get("notas") or "").strip()

        lat = float(row["lat"]) if (row.get("lat") or "").strip() else None
        lon = float(row["lon"]) if (row.get("lon") or "").strip() else None
        precision_m = int(float(row["precision_m"])) if (row.get("precision_m") or "").strip() else None

        if estado_revision == "verificado":
            if lat is None or lon is None:
                raise ValueError(f"Fila #{numero} está en 'verificado' pero sin coordenadas")
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [lon, lat],
                    },
                    "properties": {
                        "numero": numero,
                        "slug": slug,
                        "nombre_es": nombre_es,
                        "nombre_en": nombre_en,
                        "nombre_it": nombre_it,
                        "descripcion_es": descripcion_es,
                        "descripcion_en": descripcion_en,
                        "descripcion_it": descripcion_it,
                        "sestiere": sestiere,
                        "parroquia": parroquia,
                        "numero_anagrafico": numero_anagrafico,
                        "estado_fisico": estado_fisico,
                        "wikidata_qid": wikidata_qid,
                        "fuente_geo": fuente_geo,
                        "precision_m": precision_m,
                    },
                }
            )
        else:
            no_geolocalizados.append(
                {
                    "numero": numero,
                    "slug": slug,
                    "nombre_es": nombre_es,
                    "nombre_en": nombre_en,
                    "nombre_it": nombre_it,
                    "descripcion_es": descripcion_es,
                    "descripcion_en": descripcion_en,
                    "descripcion_it": descripcion_it,
                    "sestiere": sestiere,
                    "parroquia": parroquia,
                    "numero_anagrafico": numero_anagrafico,
                    "canal_o_calle_principal": canal_o_calle,
                    "ubicacion_exacta": ubicacion_exacta,
                    "estado_fisico": estado_fisico,
                    "estado_revision": estado_revision,
                    "notas": notas,
                }
            )

        ext_entry = fuentes_by_num.get(str(numero), {})
        fuentes_list = ext_entry.get("fuentes") or []
        fuentes_sql = sql_jsonb_literal(fuentes_list if fuentes_list else None)

        cols = (
            "numero, slug, nombre_es, nombre_en, nombre_it, "
            "descripcion_es, descripcion_en, descripcion_it, "
            "sestiere, parroquia, numero_anagrafico, canal_o_calle_principal, ubicacion_exacta, "
            "estado_fisico, wikidata_qid, lat, lon, fuente_geo, precision_m, estado_revision, notas, fuentes_externas"
        )
        vals = ", ".join(
            [
                sql_literal(numero),
                sql_literal(slug),
                sql_literal(nombre_es),
                sql_literal(nombre_en),
                sql_literal(nombre_it),
                sql_literal(descripcion_es),
                sql_literal(descripcion_en),
                sql_literal(descripcion_it),
                sql_literal(sestiere or None),
                sql_literal(parroquia or None),
                sql_literal(numero_anagrafico or None),
                sql_literal(canal_o_calle or None),
                sql_literal(ubicacion_exacta or None),
                sql_literal(estado_fisico or None),
                sql_literal(wikidata_qid or None),
                sql_literal(lat),
                sql_literal(lon),
                sql_literal(fuente_geo or None),
                sql_literal(precision_m),
                sql_literal(estado_revision),
                sql_literal(notas or None),
                fuentes_sql,
            ]
        )
        insert_statements.append(
            f"INSERT INTO public.palacios_tassini ({cols})\nVALUES ({vals})\n"
            f"ON CONFLICT (numero) DO UPDATE SET\n"
            f"  slug = EXCLUDED.slug,\n"
            f"  nombre_es = EXCLUDED.nombre_es,\n"
            f"  nombre_en = EXCLUDED.nombre_en,\n"
            f"  nombre_it = EXCLUDED.nombre_it,\n"
            f"  descripcion_es = EXCLUDED.descripcion_es,\n"
            f"  descripcion_en = EXCLUDED.descripcion_en,\n"
            f"  descripcion_it = EXCLUDED.descripcion_it,\n"
            f"  sestiere = EXCLUDED.sestiere,\n"
            f"  parroquia = EXCLUDED.parroquia,\n"
            f"  numero_anagrafico = EXCLUDED.numero_anagrafico,\n"
            f"  canal_o_calle_principal = EXCLUDED.canal_o_calle_principal,\n"
            f"  ubicacion_exacta = EXCLUDED.ubicacion_exacta,\n"
            f"  estado_fisico = EXCLUDED.estado_fisico,\n"
            f"  wikidata_qid = EXCLUDED.wikidata_qid,\n"
            f"  lat = EXCLUDED.lat,\n"
            f"  lon = EXCLUDED.lon,\n"
            f"  fuente_geo = EXCLUDED.fuente_geo,\n"
            f"  precision_m = EXCLUDED.precision_m,\n"
            f"  estado_revision = EXCLUDED.estado_revision,\n"
            f"  notas = EXCLUDED.notas,\n"
            f"  fuentes_externas = EXCLUDED.fuentes_externas;"
        )

    geojson = {
        "type": "FeatureCollection",
        "name": "tassini_palacios_capa",
        "features": features,
    }
    OUT_GEOJSON.write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_NO_GEO.write_text(json.dumps(no_geolocalizados, ensure_ascii=False, indent=2), encoding="utf-8")

    ddl = """-- ============================================================================
-- MiaVenice — Tabla aislada public.palacios_tassini (94 palacios de Tassini)
-- Solo lectura pública vía RLS. NO ejecutar hasta revisión.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.palacios_tassini (
  numero integer PRIMARY KEY,
  slug text UNIQUE NOT NULL,
  nombre_es text NOT NULL,
  nombre_en text NOT NULL,
  nombre_it text NOT NULL,
  descripcion_es text NOT NULL,
  descripcion_en text NOT NULL,
  descripcion_it text NOT NULL,
  sestiere text,
  parroquia text,
  numero_anagrafico text,
  canal_o_calle_principal text,
  ubicacion_exacta text,
  estado_fisico text,
  wikidata_qid text,
  lat double precision,
  lon double precision,
  fuente_geo text,
  precision_m integer,
  estado_revision text NOT NULL,
  notas text,
  fuentes_externas jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_palacios_tassini_sestiere ON public.palacios_tassini (sestiere);
CREATE INDEX IF NOT EXISTS idx_palacios_tassini_estado_revision ON public.palacios_tassini (estado_revision);
CREATE INDEX IF NOT EXISTS idx_palacios_tassini_lat_lon ON public.palacios_tassini (lat, lon);

ALTER TABLE public.palacios_tassini ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Lectura pública palacios_tassini" ON public.palacios_tassini;
CREATE POLICY "Lectura pública palacios_tassini"
  ON public.palacios_tassini
  FOR SELECT
  TO anon, authenticated
  USING (true);

GRANT SELECT ON public.palacios_tassini TO anon, authenticated;

"""
    OUT_SQL.write_text(ddl + "\n\n".join(insert_statements) + "\n", encoding="utf-8")

    print(f"GeoJSON features: {len(features)} -> {OUT_GEOJSON}")
    print(f"No geolocalizados: {len(no_geolocalizados)} -> {OUT_NO_GEO}")
    print(f"SQL INSERTs: {len(insert_statements)} -> {OUT_SQL}")
    print("No geolocalizados IDs:", [(x["numero"], x["estado_revision"], x["nombre_it"]) for x in no_geolocalizados])


if __name__ == "__main__":
    main()
