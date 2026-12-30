#!/usr/bin/env python3
"""
Auditoría en modo SOLO LECTURA del cruce de `tassini_palacios_trilingue.json`
y generación de plantilla `tassini_palacios_geo_candidatos.csv`.

NO modifica bases de datos ni `C:\\MiaVenice\\web\\`.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_dryrun as dry  # noqa: E402

IN_JSON = Path(r"C:\MiaVenice\Documentos\tassini_palacios_trilingue.json")
OUT_GEO_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")

# Solo los matches verificados como el mismo edificio histórico en public.lugares
VERIFIED_MATCH_NUMS = {25, 88}  # #25 Fondaco dei Tedeschi (12526), #88 Ca' Collalto (12033)


def fetch_lugares_coords(ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    ids_str = ",".join(str(i) for i in ids)
    url = (
        f"{dry.SUPABASE_URL}/rest/v1/lugares"
        f"?id=in.({ids_str})&select=id,nombre,capa,latitud,longitud"
    )
    rows = dry.http_get_json(
        url,
        headers={"apikey": dry.SUPABASE_KEY, "Authorization": f"Bearer {dry.SUPABASE_KEY}"},
    )
    return {int(r["id"]): r for r in rows} if isinstance(rows, list) else {}


def main() -> None:
    data = json.loads(IN_JSON.read_text(encoding="utf-8"))
    verified_ids = [
        r["cruce_lugares"]["lugares_id"]
        for r in data
        if r["numero"] in VERIFIED_MATCH_NUMS and r["cruce_lugares"].get("lugares_id")
    ]
    coords_map = fetch_lugares_coords(verified_ids)

    csv_rows: list[dict[str, Any]] = []
    discarded_fuerte = 0
    discarded_parcial = 0
    verified_count = 0
    pending_count = 0

    name_counter = Counter(r["nombre_principal"] for r in data)
    homonyms = {k: v for k, v in name_counter.items() if v > 1}

    for r in data:
        num = r["numero"]
        c = r["cruce_lugares"]
        est_prev = c["estado"]
        ubic = " | ".join(r.get("ubicacion_exacta") or [])

        if num in VERIFIED_MATCH_NUMS and c.get("lugares_id") in coords_map:
            sb = coords_map[int(c["lugares_id"])]
            lat = sb.get("latitud") or ""
            lon = sb.get("longitud") or ""
            fuente_geo = f"public.lugares (id={sb['id']})"
            precision_m = "20"
            estado_rev = "verificado"
            notas = f"Coincide con '{sb['nombre']}' (capa={sb['capa']})"
            verified_count += 1
        else:
            lat = ""
            lon = ""
            fuente_geo = ""
            precision_m = ""
            estado_rev = "pendiente"
            pending_count += 1
            if est_prev == "match_fuerte":
                discarded_fuerte += 1
                notas = f"Falso match descartado: id={c['lugares_id']} '{c['lugares_nombre']}' (capa={c['lugares_capa']})"
            elif est_prev == "match_parcial_revisar":
                discarded_parcial += 1
                notas = f"Falso match parcial descartado: id={c['lugares_id']} '{c['lugares_nombre']}' (capa={c['lugares_capa']})"
            else:
                notas = ""

        csv_rows.append(
            {
                "numero": num,
                "slug": r["slug"],
                "titulo_completo_h1": r.get("titulo_completo_h1") or "",
                "nombre_principal": r["nombre_principal"],
                "sestiere_normalizado": r.get("sestiere_normalizado") or "",
                "parroquia_normalizada": r.get("parroquia_normalizada") or "",
                "sestiere_o_parroquia": r.get("sestiere_o_parroquia") or "",
                "numero_anagrafico": r.get("numero_anagrafico") or "",
                "canal_o_calle_principal": r.get("canal_o_calle_principal") or "",
                "ubicacion_exacta": ubic,
                "estado_fisico": r.get("estado_fisico") or "",
                "wikidata_qid": r.get("wikidata_qid") or "",
                "lat": lat,
                "lon": lon,
                "fuente_geo": fuente_geo,
                "precision_m": precision_m,
                "estado_revision": estado_rev,
                "notas": notas,
            }
        )

    fields = [
        "numero",
        "slug",
        "titulo_completo_h1",
        "nombre_principal",
        "sestiere_normalizado",
        "parroquia_normalizada",
        "sestiere_o_parroquia",
        "numero_anagrafico",
        "canal_o_calle_principal",
        "ubicacion_exacta",
        "estado_fisico",
        "wikidata_qid",
        "lat",
        "lon",
        "fuente_geo",
        "precision_m",
        "estado_revision",
        "notas",
    ]
    with OUT_GEO_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(csv_rows)

    print("=== AUDITORÍA DE CRUCE Y PLANTILLA GEO TASSINI ===")
    print(f"Total palacios:                 {len(data)}")
    print(f"Verificados reales en lugares:  {verified_count} (#25 Fondaco dei Tedeschi, #88 Ca' Collalto)")
    print(f"Falsos match_fuerte descartados:{discarded_fuerte} (de 25)")
    print(f"Falsos parciales descartados:   {discarded_parcial} (de 14)")
    pendientes = [c for c in csv_rows if c["estado_revision"] == "pendiente"]
    pend_na = sum(1 for c in pendientes if c["numero_anagrafico"])
    pend_via = sum(1 for c in pendientes if c["canal_o_calle_principal"])
    pend_na_or_via = sum(1 for c in pendientes if c["numero_anagrafico"] or c["canal_o_calle_principal"])

    print(f"Pendientes reales de geoloc.:   {pending_count} (55 no_encontrado + {discarded_fuerte + discarded_parcial} descartados)")
    print(f"  - Con numero_anagrafico:      {pend_na}")
    print(f"  - Con canal_o_calle_principal:{pend_via}")
    print(f"  - Con al menos uno de ambos:  {pend_na_or_via}")
    print(f"Plantilla guardada en:          {OUT_GEO_CSV}")

    for target in ("Palazzo Donà", "Palazzo Contarini"):
        print(f"\nDesambiguación {target}:")
        for r in [x for x in data if x["nombre_principal"] == target]:
            print(
                f"  - #{r['numero']:02d} | h1='{r['titulo_completo_h1']}' | "
                f"parroquia='{r['parroquia_normalizada']}' | sestiere='{r['sestiere_normalizado']}' | "
                f"N.A.='{r['numero_anagrafico']}' | via='{r['canal_o_calle_principal']}' | estado='{r['estado_fisico']}'"
            )


if __name__ == "__main__":
    main()
