#!/usr/bin/env python3
"""
Extracción trilingüe en modo SOLO LECTURA de los 94 palacios de Tassini en
`C:\\MiaVenice\\libros\\` (castellano/palacios, ingles/palaces, italiano/palazzi)
y cruce previo (solo lectura) contra `public.lugares`.

NO modifica bases de datos ni archivos de `C:\\MiaVenice\\web\\`.
Genera:
  - C:\\MiaVenice\\Documentos\\tassini_palacios_trilingue.json
  - C:\\MiaVenice\\Documentos\\tassini_palacios_cobertura.csv
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import enrich_patrimonio_dryrun as dry  # noqa: E402

LIBROS_DIR = Path(r"C:\MiaVenice\libros")
DIR_ES = LIBROS_DIR / "castellano" / "palacios"
DIR_EN = LIBROS_DIR / "ingles" / "palaces"
DIR_IT = LIBROS_DIR / "italiano" / "palazzi"

OUT_JSON = Path(r"C:\MiaVenice\Documentos\tassini_palacios_trilingue.json")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\tassini_palacios_cobertura.csv")

CHRONICLERS = (
    "Stefano Magno",
    "Marin Sanuto",
    "Marino Sanuto",
    "Girolamo Priuli",
    "Flaminio Corner",
    "Tommaso Temanza",
    "Emmanuele Cicogna",
    "Francesco Sansovino",
    "Giambattista Gallicciolli",
    "Marco Boschini",
    "Antonio Maria Zanetti",
    "Carlo Ridolfi",
    "Giorgio Vasari",
    "Pompeo Molmenti",
    "Giannantonio Moschini",
    "Pietro Selvatico",
    "Andrea Dandolo",
    "Sabellico",
    "Coronelli",
    "Mutinelli",
    "Sagredo",
)

SESTIERI = ("San Marco", "Castello", "Cannaregio", "Dorsoduro", "San Polo", "Santa Croce", "Giudecca", "Murano", "Burano", "Lido")


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def parse_md_file(path: Path) -> dict[str, Any]:
    raw_bytes = path.read_bytes()
    has_encoding_issue = False
    try:
        text = raw_bytes.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        has_encoding_issue = True

    if "\ufffd" in text or re.search(r"Ã[\x80-\xbf]|Â[\x80-\xbf]", text):
        has_encoding_issue = True

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    h1 = ""
    parte = ""
    bullets: list[dict[str, str]] = []
    for ln in lines:
        if ln.startswith("# ") and not h1:
            h1 = ln[2:].strip()
        elif ln.startswith("*") and not ln.startswith("* ") and not parte:
            parte = ln.strip("* ").strip()
        elif ln.startswith("* "):
            m = re.match(r"^\*\s+\*\*([^*]+?):?\*\*:?\s*(.+)$", ln)
            if m:
                bullets.append({"label": m.group(1).strip().rstrip(":"), "text": m.group(2).strip()})
            else:
                bullets.append({"label": "", "text": ln[2:].strip()})

    return {
        "archivo": path.name,
        "titulo_h1": h1,
        "parte": parte,
        "bullets": bullets,
        "texto_integro": text,
        "incidencia_encoding": has_encoding_issue,
    }


def extract_metadata_from_it(h1: str, bullets: list[dict[str, str]], full_text: str) -> dict[str, Any]:
    title_no_num = re.sub(r"^\d+\.\s*", "", h1).strip()

    # Parroquia / zona entre paréntesis o tras "a S.", "ai", "sul", "in Campo"
    loc_match = re.search(r"\(([^)]+)\)\s*$", title_no_num)
    zona_titulo = loc_match.group(1).strip() if loc_match else ""
    base_name = re.sub(r"\s*\([^)]*\)\s*$", "", title_no_num).strip()

    if not zona_titulo:
        m_prep = re.search(r"\b(?:a|ai|all'|alle|allo|sul|sulla|in|nel|nella|campo)\s+([A-Z][^,.;]+)$", base_name)
        if m_prep:
            zona_titulo = m_prep.group(0).strip()

    # Denominaciones históricas (split por poi, quindi, ora, detto, o, ,)
    denoms = [
        d.strip()
        for d in re.split(r"\b(?:poi|quindi|ora|detto|detta|già)\b|,", base_name, flags=re.IGNORECASE)
        if d.strip()
    ]
    nombre_principal = denoms[0] if denoms else base_name

    # Sestieri mencionados
    sest_hits = [s for s in SESTIERI if re.search(rf"\b{re.escape(s)}\b", full_text, re.IGNORECASE)]
    sestiere_normalizado = ", ".join(dict.fromkeys(sest_hits)) if sest_hits else None

    # Parroquia normalizada desde el título
    parr_raw = re.sub(r"^(?:a|ai|all'|alle|allo|in|presso|vicino a)\s+", "", zona_titulo, flags=re.IGNORECASE).strip()
    parroquia_normalizada = parr_raw or None
    sestiere_o_parroquia = ", ".join(filter(None, [zona_titulo, ", ".join(sest_hits) if sest_hits else ""]))

    # Número anagráfico (N. A. / civico)
    na_matches = re.findall(r"\bN\.\s*A\.\s*(\d+(?:\s*[-–/]\s*\d+)?[A-Za-z]?)\b", full_text)
    if not na_matches:
        na_matches = re.findall(r"\b(?:anagrafico|civico)\s+(?:n\.?\s*)?(\d+[A-Za-z]?)\b", full_text, re.IGNORECASE)
    numero_anagrafico = ", ".join(dict.fromkeys(m.strip() for m in na_matches)) or None

    # Ubicación exacta (Canal Grande, Calle, Campo, Riva, Rio, N. A.), respetando abreviaturas S. / SS.
    via_body = r"(?:(?:SS?|S\.M)\.|[^,.;()])+"
    loc_phrases = re.findall(
        rf"\b(?:Canal Grande|Gran Canal|Calle {via_body}|Campo {via_body}|Campiello {via_body}|Riva {via_body}|Fondamenta {via_body}|Rio {via_body}|Corte {via_body}|Salizzada {via_body}|Piscina {via_body}|Ruga {via_body}|N\.\s*A\.\s*\d+[A-Za-z]?)\b",
        full_text,
    )
    ubicacion_exacta = list(dict.fromkeys(re.sub(r"\s+", " ", p).strip() for p in loc_phrases))[:8]

    # Canal o calle principal (priorizando título y luego primer hito vial/fluvial distinto de N. A.)
    via_titulo = re.findall(
        rf"\b(?:Canal Grande|Gran Canal|Riva {via_body}|Rio {via_body}|Campo {via_body}|Campiello {via_body}|Calle {via_body}|Fondamenta {via_body}|Salizzada {via_body})\b",
        title_no_num,
    )
    via_cands = [v.strip() for v in via_titulo] + [u for u in ubicacion_exacta if not u.upper().startswith("N.")]
    canal_o_calle_principal = via_cands[0] if via_cands else None

    # Estado físico inferido del texto
    low = full_text.lower()
    if re.search(r"\b(?:demolit[oa]|atterrat[oa]|distrutt[oa]|non esiste pi[uù]|scompars[oa]|demolido|derribado)\b", low):
        estado_fisico = "demolido"
    elif re.search(r"\b(?:rifatt[oa]|rimodernat[oa]|ricostruit[oa]|trasformat[oa]|restaurat[oa]|ridotto a|reformado|reconstruido)\b", low):
        estado_fisico = "reformado"
    elif re.search(r"\b(?:esiste tuttora|si conserva|conserva|residenza del|sede del|museo|si vede tuttora|appartiene oggi)\b", low):
        estado_fisico = "existente"
    else:
        estado_fisico = "sin_confirmar"

    # Cronología (años 1000-1999 y siglos)
    years = sorted(set(re.findall(r"\b1[0-9]{3}\b", full_text)))

    # Propietarios y familias (del nombre + frases con famiglie/famiglia/proprietà/vendette)
    fam_tokens = []
    for d in denoms:
        cleaned = re.sub(r"^(?:Palazzi|Palazzo|Casa|Case|Ca'|Antichi edifici)\s+", "", d, flags=re.IGNORECASE).strip()
        if cleaned:
            fam_tokens.append(cleaned)
    propietarios = list(dict.fromkeys(fam_tokens))

    # Notas arquitectónicas y obras
    notas_arq = [
        b["text"]
        for b in bullets
        if any(k in b["label"].lower() for k in ("archit", "origini", "struttura", "facciata", "opere", "arte", "uso"))
    ]
    if not notas_arq:
        notas_arq = [b["text"] for b in bullets[:2]]

    # Citas / fuentes de Tassini
    citas = [c for c in CHRONICLERS if re.search(rf"\b{re.escape(c)}\b", full_text, re.IGNORECASE)]

    return {
        "titulo_completo_h1": title_no_num,
        "nombre_principal": nombre_principal,
        "denominaciones_historicas": denoms,
        "sestiere_normalizado": sestiere_normalizado,
        "parroquia_normalizada": parroquia_normalizada,
        "sestiere_o_parroquia": sestiere_o_parroquia or None,
        "numero_anagrafico": numero_anagrafico,
        "canal_o_calle_principal": canal_o_calle_principal,
        "ubicacion_exacta": ubicacion_exacta,
        "estado_fisico": estado_fisico,
        "wikidata_qid": "",
        "cronologia_mencionada": years,
        "propietarios_y_familias": propietarios,
        "notas_arquitectonicas_y_obras": notas_arq,
        "citas_o_fuentes_tassini": citas,
    }


def normalize_palace_name(name: str) -> str:
    s = strip_accents(name).lower().strip()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\b(?:palazzo|palazzi|palacio|ca'|ca|casa|case|museo|fondazione|scuola)\b", " ", s)
    s = re.sub(r"\b(?:poi|quindi|ora|detto|detta|già|a|ai|al|alla|del|della|dei|di|da|in|sul|sulla)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_lugares_all() -> list[dict[str, Any]]:
    cols = "id,nombre,capa,publico,sestiere_oficial,latitud,longitud,notas_historicas"
    out: list[dict[str, Any]] = []
    offset = 0
    limit = 1000
    while True:
        url = (
            f"{dry.SUPABASE_URL}/rest/v1/lugares"
            f"?capa=neq.alojamiento&select={cols}&order=id.asc&limit={limit}&offset={offset}"
        )
        batch = dry.http_get_json(
            url,
            headers={"apikey": dry.SUPABASE_KEY, "Authorization": f"Bearer {dry.SUPABASE_KEY}"},
        )
        if not isinstance(batch, list) or not batch:
            break
        out.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
    return out


def match_in_lugares(meta: dict[str, Any], lugares: list[dict[str, Any]]) -> dict[str, Any]:
    candidates_names = [meta["nombre_principal"]] + meta["denominaciones_historicas"]
    norm_cands = [normalize_palace_name(c) for c in candidates_names if normalize_palace_name(c)]

    best_row = None
    best_score = 0.0

    for row in lugares:
        if row.get("capa") not in {"patrimonio", "asociaciones", "comercio_turismo", "ocio_local"}:
            continue
        rname = str(row.get("nombre") or "")
        rn = normalize_palace_name(rname)
        if not rn:
            continue

        for cn in norm_cands:
            if not cn:
                continue
            if cn == rn:
                score = 1.0
            elif len(cn) >= 5 and len(rn) >= 5 and (cn in rn or rn in cn):
                score = 0.86
            else:
                score = difflib.SequenceMatcher(None, cn, rn).ratio()
            # Bonus si es capa patrimonio
            if row.get("capa") == "patrimonio":
                score += 0.04
            if score > best_score:
                best_score = score
                best_row = row

    if best_row and best_score >= 0.82:
        estado = "match_fuerte"
    elif best_row and best_score >= 0.68:
        estado = "match_parcial_revisar"
    else:
        return {
            "estado": "no_encontrado",
            "score": round(best_score, 3),
            "lugares_id": None,
            "lugares_nombre": None,
            "lugares_capa": None,
            "lugares_publico": None,
            "tiene_coords": False,
            "tiene_notas": False,
        }

    return {
        "estado": estado,
        "score": round(min(best_score, 1.0), 3),
        "lugares_id": best_row["id"],
        "lugares_nombre": best_row["nombre"],
        "lugares_capa": best_row["capa"],
        "lugares_publico": best_row["publico"],
        "tiene_coords": best_row.get("latitud") is not None and best_row.get("longitud") is not None,
        "tiene_notas": bool(str(best_row.get("notas_historicas") or "").strip()),
    }


def main() -> None:
    def map_by_num(folder: Path) -> dict[int, Path]:
        res: dict[int, Path] = {}
        for p in sorted(folder.glob("*.md")):
            m = re.match(r"^(\d+)-", p.name)
            if m:
                res[int(m.group(1))] = p
        return res

    es_map = map_by_num(DIR_ES)
    en_map = map_by_num(DIR_EN)
    it_map = map_by_num(DIR_IT)

    all_nums = sorted(set(es_map) | set(en_map) | set(it_map))
    print(f"1. Archivos detectados -> ES: {len(es_map)}, EN: {len(en_map)}, IT: {len(it_map)} (números únicos: {len(all_nums)})")

    print("2. Leyendo public.lugares (solo lectura, sin alojamiento) para cruce...")
    lugares = fetch_lugares_all()
    print(f"   -> {len(lugares)} filas leídas de public.lugares.")

    records: list[dict[str, Any]] = []
    cov_rows: list[dict[str, Any]] = []

    slug_mismatches = []
    encoding_issues = []
    cruce_counts = {"match_fuerte": 0, "match_parcial_revisar": 0, "no_encontrado": 0}

    for num in all_nums:
        p_es = es_map.get(num)
        p_en = en_map.get(num)
        p_it = it_map.get(num)

        slug_es = re.sub(r"^\d+-|\.md$", "", p_es.name) if p_es else ""
        slug_en = re.sub(r"^\d+-|\.md$", "", p_en.name) if p_en else ""
        slug_it = re.sub(r"^\d+-|\.md$", "", p_it.name) if p_it else ""
        slug = slug_it or slug_es or slug_en

        desajuste_slug = len({s for s in (slug_es, slug_en, slug_it) if s}) > 1
        if desajuste_slug:
            slug_mismatches.append((num, slug_es, slug_en, slug_it))

        d_es = parse_md_file(p_es) if p_es else None
        d_en = parse_md_file(p_en) if p_en else None
        d_it = parse_md_file(p_it) if p_it else None

        inc_enc = any(x and x["incidencia_encoding"] for x in (d_es, d_en, d_it))
        if inc_enc:
            encoding_issues.append(num)

        ref_it = d_it or d_es or d_en
        meta = extract_metadata_from_it(
            ref_it["titulo_h1"] if ref_it else "",
            ref_it["bullets"] if ref_it else [],
            ref_it["texto_integro"] if ref_it else "",
        )

        cruce = match_in_lugares(meta, lugares)
        cruce_counts[cruce["estado"]] += 1

        records.append(
            {
                "numero": num,
                "slug": slug,
                "emparejamiento": {
                    "existe_es": p_es is not None,
                    "existe_en": p_en is not None,
                    "existe_it": p_it is not None,
                    "desajuste_slug": desajuste_slug,
                    "incidencia_encoding": inc_enc,
                },
                **meta,
                "fichas": {
                    "es": d_es,
                    "en": d_en,
                    "it": d_it,
                },
                "cruce_lugares": cruce,
            }
        )

        cov_rows.append(
            {
                "numero": num,
                "slug": slug,
                "nombre_principal": meta["nombre_principal"],
                "existe_es": p_es is not None,
                "existe_en": p_en is not None,
                "existe_it": p_it is not None,
                "desajuste_slug": desajuste_slug,
                "incidencia_encoding": inc_enc,
                "sestiere_o_parroquia": meta["sestiere_o_parroquia"] or "",
                "cronologia_mencionada": ", ".join(meta["cronologia_mencionada"]),
                "citas_o_fuentes_tassini": ", ".join(meta["citas_o_fuentes_tassini"]),
                "estado_cruce_lugares": cruce["estado"],
                "cruce_score": cruce["score"],
                "lugares_match_id": cruce["lugares_id"] or "",
                "lugares_match_nombre": cruce["lugares_nombre"] or "",
                "lugares_match_capa": cruce["lugares_capa"] or "",
                "lugares_tiene_coords": cruce["tiene_coords"],
            }
        )

    OUT_JSON.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cov_rows[0].keys()))
        w.writeheader()
        w.writerows(cov_rows)

    print("\n=== RESUMEN EXTRACCION TASSINI PALACIOS (01-94) ===")
    print(f"Emparejados completos (ES+EN+IT): {sum(1 for r in records if all([r['emparejamiento']['existe_es'], r['emparejamiento']['existe_en'], r['emparejamiento']['existe_it']]))}/94")
    print(f"Desajustes de slug:               {len(slug_mismatches)}")
    print(f"Incidencias de encoding:          {len(encoding_issues)}")
    print(f"Cruce con public.lugares:         {cruce_counts}")
    print(f"JSON guardado en:                 {OUT_JSON}")
    print(f"CSV cobertura guardado en:        {OUT_CSV}")

    print("\nEjemplos match_fuerte (5):")
    for r in [x for x in records if x["cruce_lugares"]["estado"] == "match_fuerte"][:5]:
        c = r["cruce_lugares"]
        print(f"  - #{r['numero']:02d} {r['nombre_principal']} -> id={c['lugares_id']} ({c['lugares_nombre']} | capa={c['lugares_capa']}, coords={c['tiene_coords']})")

    print("\nEjemplos no_encontrado (5):")
    for r in [x for x in records if x["cruce_lugares"]["estado"] == "no_encontrado"][:5]:
        print(f"  - #{r['numero']:02d} {r['nombre_principal']} ({r['sestiere_o_parroquia']})")


if __name__ == "__main__":
    main()
