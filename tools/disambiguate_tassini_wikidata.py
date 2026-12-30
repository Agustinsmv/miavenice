#!/usr/bin/env python3
"""
Desambiguación en modo SOLO LECTURA de los 54 casos 'ambiguo', auditoría
de los 35 nuevos 'verificado' y listado de los 3 'no_encontrado' de
`tassini_palacios_geo_candidatos.csv`.

NO modifica BD ni `C:\\MiaVenice\\web\\`.
Genera:
  - C:\\MiaVenice\\Documentos\\tassini_palacios_desambiguacion.md
"""

from __future__ import annotations

import csv
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_rescue as rescue  # noqa: E402

GEO_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_geo_candidatos.csv")
IN_JSON = Path(r"C:\MiaVenice\Documentos\tassini_palacios_trilingue.json")
OUT_MD = Path(r"C:\MiaVenice\Documentos\tassini_palacios_desambiguacion.md")


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def fetch_entities_details(qids: list[str]) -> dict[str, dict[str, Any]]:
    unique_qids = list(dict.fromkeys(q for q in qids if q.startswith("Q")))
    out: dict[str, dict[str, Any]] = {}
    for i in range(0, len(unique_qids), 50):
        chunk = unique_qids[i : i + 50]
        ents = rescue.wb_get_entities(chunk)
        for qid, raw in ents.items():
            claims = raw.get("claims", {})
            p31 = [
                c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                for c in claims.get("P31", [])
                if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)
            ]
            p206 = [
                c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                for c in claims.get("P206", [])
                if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)
            ]
            p6375 = [
                c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("text")
                for c in claims.get("P6375", [])
                if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)
            ]
            p670 = [
                c.get("mainsnak", {}).get("datavalue", {}).get("value")
                for c in claims.get("P670", [])
                if c.get("mainsnak", {}).get("datavalue", {}).get("value")
            ]
            lat, lon = None, None
            p625 = claims.get("P625", [])
            if p625:
                dv = p625[0].get("mainsnak", {}).get("datavalue", {}).get("value", {})
                if isinstance(dv, dict):
                    lat, lon = dv.get("latitude"), dv.get("longitude")
            labels = {
                l: raw.get("labels", {}).get(l, {}).get("value", "")
                for l in ("it", "en", "es")
            }
            descs = {
                l: raw.get("descriptions", {}).get(l, {}).get("value", "")
                for l in ("it", "en", "es")
            }
            out[qid] = {
                "qid": qid,
                "label": labels.get("it") or labels.get("en") or labels.get("es") or qid,
                "desc_it": descs.get("it") or "",
                "desc_en": descs.get("en") or "",
                "p31": set(filter(None, p31)),
                "on_canal_grande": "Q500405" in p206 or "canal grande" in (descs.get("it") + " " + descs.get("en")).lower() or "grand canal" in descs.get("en", "").lower(),
                "addr": " ".join(str(x) for x in (p6375 + p670) if x),
                "lat": lat,
                "lon": lon,
            }
    return out


def parse_candidate_qids(notas: str) -> list[tuple[str, float]]:
    return [
        (qid, float(sc))
        for qid, sc in re.findall(r"(Q\d+)\([^:]*:([0-9.]+)\)", notas or "")
    ]


def score_disambiguation(row: dict[str, str], ent: dict[str, Any], base_score: float) -> tuple[float, list[str]]:
    reasons = []
    bonus = 0.0
    blob = strip_accents(
        f"{ent['label']} {ent['desc_it']} {ent['desc_en']} {ent['addr']}".lower()
    )
    na = (row.get("numero_anagrafico") or "").strip()
    parr = strip_accents((row.get("parroquia_normalizada") or "").lower())
    via = strip_accents((row.get("canal_o_calle_principal") or "").lower())
    ubic = strip_accents((row.get("ubicacion_exacta") or "").lower())

    # 1. Número anagráfico exacto en dirección Wikidata
    if na:
        for n_part in re.split(r"[,;/\s]+", na):
            if len(n_part) >= 2 and re.search(rf"\b{re.escape(n_part)}\b", blob):
                bonus += 0.35
                reasons.append(f"N.A. {n_part} coincide")
                break

    # 2. Canal Grande
    wants_cg = "canal grande" in via or "canal grande" in ubic
    if wants_cg and ent["on_canal_grande"]:
        bonus += 0.15
        reasons.append("Canal Grande")

    # 3. Parroquia o vía en descripción/título
    parr_tokens = [t for t in re.split(r"[\s,.'-]+", parr) if len(t) >= 4 and t not in {"campo", "santa", "santo", "santi", "chiesa"}]
    for tok in parr_tokens:
        if tok in blob:
            bonus += 0.12
            reasons.append(f"parroquia '{tok}'")
            break

    via_tokens = [t for t in re.split(r"[\s,.'-]+", via) if len(t) >= 4 and t not in {"calle", "campo", "fondamenta", "riva", "canal", "grande"}]
    for tok in via_tokens:
        if tok in blob:
            bonus += 0.10
            reasons.append(f"vía '{tok}'")
            break

    # 4. Es edificio/palacio vs calle/persona/otro
    if ent["p31"] & {"Q16560", "Q35112127", "Q3947", "Q41176"}:
        bonus += 0.05
    if any(k in blob for k in ("strada di venezia", "campo di venezia", "ponte di venezia", "famiglia")):
        bonus -= 0.25
        reasons.append("penalizado (no edificio)")

    return round(base_score + bonus, 3), reasons


def main() -> None:
    with GEO_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        geo_rows = list(csv.DictReader(fh))
    data_json = json.loads(IN_JSON.read_text(encoding="utf-8"))
    json_by_num = {int(r["numero"]): r for r in data_json}

    ambiguos = [r for r in geo_rows if r["estado_revision"] == "ambiguo"]
    verif_wd = [r for r in geo_rows if r["estado_revision"] == "verificado" and "Wikidata" in (r.get("fuente_geo") or "")]
    no_enc = [r for r in geo_rows if r["estado_revision"] == "no_encontrado"]

    all_qids: list[str] = []
    for r in ambiguos:
        all_qids.extend(q for q, _ in parse_candidate_qids(r.get("notas", "")))
    for r in verif_wd:
        if r.get("wikidata_qid"):
            all_qids.append(r["wikidata_qid"])

    print(f"Consultando wbgetentities para {len(set(all_qids))} QIDs...")
    ent_map = fetch_entities_details(all_qids)

    resolved_sec: list[dict[str, Any]] = []
    still_dubious: list[dict[str, Any]] = []

    for r in ambiguos:
        cands = parse_candidate_qids(r.get("notas", ""))
        scored_cands = []
        for qid, base_sc in cands:
            ent = ent_map.get(qid)
            if not ent:
                continue
            tot, reasons = score_disambiguation(r, ent, base_sc)
            scored_cands.append((tot, ent, reasons))
        scored_cands.sort(key=lambda x: -x[0])

        if scored_cands and scored_cands[0][2] and (len(scored_cands) == 1 or scored_cands[0][0] - scored_cands[1][0] >= 0.08):
            best_sc, best_ent, reasons = scored_cands[0]
            resolved_sec.append(
                {
                    "numero": int(r["numero"]),
                    "titulo": r["titulo_completo_h1"],
                    "qid": best_ent["qid"],
                    "label": best_ent["label"],
                    "lat": best_ent["lat"],
                    "lon": best_ent["lon"],
                    "motivo": ", ".join(reasons),
                }
            )
        else:
            still_dubious.append(
                {
                    "numero": int(r["numero"]),
                    "titulo": r["titulo_completo_h1"],
                    "na": r["numero_anagrafico"] or "—",
                    "parroquia": r["parroquia_normalizada"] or "—",
                    "cands": " | ".join(f"{e['qid']} {e['label']} ({sc})" for sc, e, _ in scored_cands[:3]),
                }
            )

    # Revisar los 35 verificados nuevos: detectar homónimos o revisiones manuales
    name_counts = Counter(r["nombre_principal"] for r in geo_rows)
    verif_review = []
    for r in verif_wd:
        is_hom = name_counts[r["nombre_principal"]] > 1
        ent = ent_map.get(r["wikidata_qid"], {})
        is_high = bool(r.get("numero_anagrafico") or "canal grande" in (r.get("canal_o_calle_principal") or "").lower())
        if is_hom or is_high:
            verif_review.append(
                {
                    "numero": int(r["numero"]),
                    "nombre_principal": r["nombre_principal"],
                    "titulo": r["titulo_completo_h1"],
                    "homonimo": is_hom,
                    "alta_prio": is_high,
                    "qid": r["wikidata_qid"],
                    "wd_label": ent.get("label", ""),
                    "wd_desc": ent.get("desc_it", ""),
                    "lat": r["lat"],
                    "lon": r["lon"],
                }
            )

    lines = [
        "# Auditoría y desambiguación — Palacios de Tassini",
        "",
        f"- **54 ambiguos:** **{len(resolved_sec)} resueltos con seguridad** | **{len(still_dubious)} siguen dudosos**",
        f"- **35 nuevos verificados:** {len(verif_review)} pertenecen a grupos homónimos o de alta prioridad para revisión rápida",
        f"- **3 no_encontrado:** listados al final",
        "",
        f"## 1A. Ambiguos resueltos con seguridad ({len(resolved_sec)})",
        "",
        "| Nº | Título Tassini | QID | Etiqueta Wikidata | Coordenadas | Motivo |",
        "| :---: | :--- | :---: | :--- | :---: | :--- |",
    ]
    for x in resolved_sec:
        lines.append(f"| #{x['numero']:02d} | {x['titulo']} | {x['qid']} | {x['label']} | {x['lat']}, {x['lon']} | {x['motivo']} |")

    lines.extend([
        "",
        f"## 1B. Ambiguos que siguen dudosos ({len(still_dubious)})",
        "",
        "| Nº | Título Tassini | N.A. | Parroquia | Candidatos |",
        "| :---: | :--- | :---: | :--- | :--- |",
    ])
    for x in still_dubious:
        lines.append(f"| #{x['numero']:02d} | {x['titulo']} | {x['na']} | {x['parroquia']} | {x['cands']} |")

    lines.extend([
        "",
        f"## 2. Revisión de los 35 nuevos verificados (homónimos / alta prioridad: {len(verif_review)})",
        "",
        "| Nº | Título Tassini | Homónimo | QID | Etiqueta Wikidata | Descripción IT |",
        "| :---: | :--- | :---: | :---: | :--- | :--- |",
    ])
    for x in verif_review:
        lines.append(f"| #{x['numero']:02d} | {x['titulo']} | {'Sí' if x['homonimo'] else 'No'} | {x['qid']} | {x['wd_label']} | {x['wd_desc']} |")

    lines.extend([
        "",
        f"## 3. Los {len(no_enc)} no_encontrado",
        "",
        "| Nº | `titulo_completo_h1` | `estado_fisico` | `numero_anagrafico` | `canal_o_calle_principal` |",
        "| :---: | :--- | :---: | :---: | :--- |",
    ])
    for r in no_enc:
        lines.append(f"| #{int(r['numero']):02d} | {r['titulo_completo_h1']} | {r['estado_fisico']} | {r['numero_anagrafico'] or '—'} | {r['canal_o_calle_principal'] or '—'} |")

    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("=== RESUMEN DESAMBIGUACIÓN TASSINI ===")
    print(f"54 ambiguos -> resueltos con seguridad: {len(resolved_sec)} | siguen dudosos: {len(still_dubious)}")
    print(f"35 nuevos verificados (homónimos en lista): {sum(1 for x in verif_review if x['homonimo'])}")
    print("\nLos 3 no_encontrado:")
    for r in no_enc:
        print(f"  - #{int(r['numero']):02d} | {r['titulo_completo_h1']} | estado_fisico={r['estado_fisico']} | N.A.={r['numero_anagrafico'] or '—'}")
    print(f"\nInforme completo en: {OUT_MD}")


if __name__ == "__main__":
    main()
