#!/usr/bin/env python3
"""
Geocodificación en lote en modo SOLO LECTURA en BD y web/ para los 92 palacios
pendientes de Tassini, cruzando contra Wikidata (SPARQL wikibase:box en Venecia).

Actualiza:
  - C:\\MiaVenice\\Documentos\\tassini_palacios_geo_candidatos.csv
  - C:\\MiaVenice\\Documentos\\tassini_palacios_trilingue.json (wikidata_qid)
  - C:\\MiaVenice\\Documentos\\tassini_palacios_prioridad_geo.md (informe por prioridad)
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_dryrun as dry  # noqa: E402

IN_JSON = Path(r"C:\MiaVenice\Documentos\tassini_palacios_trilingue.json")
GEO_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")
REPORT_MD = Path(r"C:\MiaVenice\Documentos\tassini_palacios_prioridad_geo.md")

PALACE_P31_QIDS = {
    "Q16560",    # palace
    "Q35112127", # historic building
    "Q41176",    # building
    "Q3947",     # house
    "Q570116",   # tourist attraction
    "Q33506",    # museum
    "Q207694",   # art museum
    "Q4989906",  # monument
}


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def norm_palace(text: str) -> str:
    s = strip_accents(text).lower().strip()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\b(?:palazzo|palazzi|casa|case|ca'|ca|fondaco|scuola|villa)\b", " ", s)
    s = re.sub(r"\b(?:poi|quindi|ora|detto|detta|già|a|ai|al|alla|del|della|dei|di|da|in|sul|sulla|e)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_wikidata_venice_palaces() -> list[dict[str, Any]]:
    sparql = """
SELECT ?item ?itemLabel ?labelIt ?labelEs ?labelEn ?coord ?p31 ?descIt ?descEn
WHERE {
  SERVICE wikibase:box {
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(12.28 45.41)"^^geo:wktLiteral .
    bd:serviceParam wikibase:cornerNorthEast "Point(12.39 45.46)"^^geo:wktLiteral .
  }
  OPTIONAL { ?item wdt:P31 ?p31 . }
  OPTIONAL { ?item rdfs:label ?labelIt FILTER(LANG(?labelIt) = "it") }
  OPTIONAL { ?item rdfs:label ?labelEs FILTER(LANG(?labelEs) = "es") }
  OPTIONAL { ?item rdfs:label ?labelEn FILTER(LANG(?labelEn) = "en") }
  OPTIONAL { ?item schema:description ?descIt FILTER(LANG(?descIt) = "it") }
  OPTIONAL { ?item schema:description ?descEn FILTER(LANG(?descEn) = "en") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "it,es,en". }
}
""".strip()

    url = f"{dry.SPARQL_ENDPOINT}?{urllib.parse.urlencode({'query': sparql, 'format': 'json'})}"
    data = dry.http_get_json(url, headers={"Accept": "application/sparql-results+json"}, timeout=60)
    bindings = data.get("results", {}).get("bindings", [])

    by_qid: dict[str, dict[str, Any]] = {}
    for b in bindings:
        qid = b.get("item", {}).get("value", "").rsplit("/", 1)[-1]
        if not qid.startswith("Q"):
            continue
        coords = dry.parse_wkt_point(b.get("coord", {}).get("value", ""))
        if not coords:
            continue
        lat, lon = coords
        p31 = b.get("p31", {}).get("value", "").rsplit("/", 1)[-1]
        ent = by_qid.get(qid)
        if ent is None:
            labels = []
            for lk in ("labelIt", "labelEs", "labelEn", "itemLabel"):
                lv = b.get(lk, {}).get("value", "").strip()
                if lv and lv not in labels and not (lv.startswith("Q") and lv[1:].isdigit()):
                    labels.append(lv)
            descs = " ".join(
                b.get(dk, {}).get("value", "").strip()
                for dk in ("descIt", "descEn")
                if b.get(dk, {}).get("value")
            )
            by_qid[qid] = {
                "qid": qid,
                "labels": labels,
                "descs": descs.lower(),
                "lat": round(lat, 7),
                "lon": round(lon, 7),
                "p31": {p31} if p31.startswith("Q") else set(),
            }
        else:
            if p31.startswith("Q"):
                ent["p31"].add(p31)
    return list(by_qid.values())


def score_wikidata_match(rec: dict[str, Any], ent: dict[str, Any]) -> float:
    names = [rec.get("nombre_principal") or ""] + (rec.get("denominaciones_historicas") or [])
    norm_names = [norm_palace(n) for n in names if norm_palace(n)]
    if not norm_names:
        return 0.0

    best = 0.0
    for lbl in ent["labels"]:
        ln = norm_palace(lbl)
        if not ln:
            continue
        for cn in norm_names:
            if cn == ln:
                s = 1.0
            elif len(cn) >= 5 and len(ln) >= 5 and (cn in ln or ln in cn):
                s = 0.84
            else:
                s = difflib.SequenceMatcher(None, cn, ln).ratio()
            if s > best:
                best = s

    if best < 0.65:
        return 0.0

    # Bonus si es edificio/palacio o si la descripción menciona su parroquia/sestiere/canal
    if ent["p31"] & PALACE_P31_QIDS:
        best += 0.05
    else:
        # Penalizar si parece iglesia, puente o campo (no palacio)
        if any(k in ent["descs"] for k in ("chiesa", "church", "ponte", "bridge", "campo di venezia", "parrocchia")):
            best -= 0.25

    parr = strip_accents(str(rec.get("parroquia_normalizada") or "")).lower()
    via = strip_accents(str(rec.get("canal_o_calle_principal") or "")).lower()
    desc_n = strip_accents(ent["descs"])
    lbl_all = strip_accents(" ".join(ent["labels"])).lower()
    if parr and len(parr) >= 4 and (parr in desc_n or parr in lbl_all):
        best += 0.07
    if via and len(via) >= 5 and (via in desc_n or via in lbl_all):
        best += 0.05

    return round(min(best, 1.1), 3)


def main() -> None:
    data = json.loads(IN_JSON.read_text(encoding="utf-8"))
    with GEO_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        geo_rows = list(csv.DictReader(fh))
    geo_by_num = {int(r["numero"]): r for r in geo_rows}

    print("1. Descargando entidades Wikidata en Venecia centro (SPARQL)...")
    wd_ents = fetch_wikidata_venice_palaces()
    print(f"   -> {len(wd_ents)} entidades Wikidata en el área.")

    counts = {"verificado": 0, "ambiguo": 0, "no_encontrado": 0}
    high_prio = []
    low_prio = []

    for rec in data:
        num = int(rec["numero"])
        grow = geo_by_num[num]
        is_high_prio = bool(
            rec.get("numero_anagrafico")
            or "canal grande" in str(rec.get("canal_o_calle_principal") or "").lower()
            or "canal grande" in " ".join(rec.get("ubicacion_exacta") or []).lower()
        )
        prio_entry = {
            "numero": num,
            "titulo": rec.get("titulo_completo_h1"),
            "N.A.": rec.get("numero_anagrafico") or "—",
            "via": rec.get("canal_o_calle_principal") or "—",
            "parroquia": rec.get("parroquia_normalizada") or "—",
        }

        if grow.get("estado_revision") == "verificado" and grow.get("lat") and grow.get("lon"):
            counts["verificado"] += 1
            if is_high_prio:
                high_prio.append({**prio_entry, "estado": "verificado (previo)"})
            else:
                low_prio.append({**prio_entry, "estado": "verificado (previo)"})
            continue

        scored = []
        for ent in wd_ents:
            sc = score_wikidata_match(rec, ent)
            if sc >= 0.72:
                scored.append((sc, ent))
        scored.sort(key=lambda x: -x[0])

        if not scored:
            grow["estado_revision"] = "no_encontrado"
            counts["no_encontrado"] += 1
        elif len(scored) == 1 and scored[0][0] >= 0.85:
            top_sc, top_ent = scored[0]
            grow["lat"] = top_ent["lat"]
            grow["lon"] = top_ent["lon"]
            grow["wikidata_qid"] = top_ent["qid"]
            grow["fuente_geo"] = "Wikidata SPARQL"
            grow["precision_m"] = "25"
            grow["estado_revision"] = "verificado"
            grow["notas"] = f"Wikidata {top_ent['qid']} ({top_ent['labels'][0] if top_ent['labels'] else ''}, score={top_sc})"
            rec["wikidata_qid"] = top_ent["qid"]
            counts["verificado"] += 1
        elif scored[0][0] >= 0.90 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.08):
            top_sc, top_ent = scored[0]
            grow["lat"] = top_ent["lat"]
            grow["lon"] = top_ent["lon"]
            grow["wikidata_qid"] = top_ent["qid"]
            grow["fuente_geo"] = "Wikidata SPARQL"
            grow["precision_m"] = "25"
            grow["estado_revision"] = "verificado"
            grow["notas"] = f"Wikidata {top_ent['qid']} ({top_ent['labels'][0] if top_ent['labels'] else ''}, score={top_sc})"
            rec["wikidata_qid"] = top_ent["qid"]
            counts["verificado"] += 1
        else:
            top_cands = ", ".join(
                f"{e['qid']}({e['labels'][0] if e['labels'] else ''}:{s})"
                for s, e in scored[:3]
            )
            grow["wikidata_qid"] = scored[0][1]["qid"]
            grow["estado_revision"] = "ambiguo"
            grow["notas"] = f"Candidatos Wikidata: {top_cands}"
            counts["ambiguo"] += 1

        if is_high_prio:
            high_prio.append({**prio_entry, "estado": grow["estado_revision"]})
        else:
            low_prio.append({**prio_entry, "estado": grow["estado_revision"]})

    IN_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    with GEO_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(geo_rows[0].keys()))
        w.writeheader()
        w.writerows(geo_rows)

    md_lines = [
        "# Prioridad de geolocalización — Palacios de Tassini (94)",
        "",
        f"- **Verificados:** {counts['verificado']}",
        f"- **Ambiguos:** {counts['ambiguo']}",
        f"- **No encontrados en Wikidata:** {counts['no_encontrado']}",
        "",
        f"## 1. Alta probabilidad (`numero_anagrafico` o `Canal Grande`): {len(high_prio)}",
        "",
        "| Nº | Título | N. A. | Vía principal | Parroquia | Estado |",
        "| :---: | :--- | :---: | :--- | :--- | :--- |",
    ]
    for h in high_prio:
        md_lines.append(f"| #{h['numero']:02d} | {h['titulo']} | {h['N.A.']} | {h['via']} | {h['parroquia']} | {h['estado']} |")

    md_lines.extend([
        "",
        f"## 2. Solo parroquia o calle corta (sin N. A. ni Canal Grande): {len(low_prio)}",
        "",
        "| Nº | Título | Vía principal | Parroquia | Estado |",
        "| :---: | :--- | :--- | :--- | :--- |",
    ])
    for l in low_prio:
        md_lines.append(f"| #{l['numero']:02d} | {l['titulo']} | {l['via']} | {l['parroquia']} | {l['estado']} |")

    REPORT_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("\n=== RESUMEN GEOCODIFICACION EN LOTE (94 PALACIOS) ===")
    print(f"Conteo final: {counts}")
    print(f"Alta prioridad (N.A. o Canal Grande): {len(high_prio)}")
    print(f"Solo parroquia / calle corta:         {len(low_prio)}")
    print(f"Actualizado CSV:     {GEO_CSV}")
    print(f"Actualizado JSON:    {IN_JSON}")
    print(f"Informe prioridad:   {REPORT_MD}")


if __name__ == "__main__":
    main()
