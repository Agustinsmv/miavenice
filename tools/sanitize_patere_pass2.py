#!/usr/bin/env python3
"""
Segunda pasada de limpieza determinista sobre `patere_saneado.csv` ->
`C:\\MiaVenice\\Documentos\\patere_final_supabase.csv` (sin tocar
`public.lugares`, `public.canales` ni `C:\\MiaVenice\\web\\`).
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path
from typing import Any

INPUT_CSV = Path(r"C:\MiaVenice\Documentos\patere_saneado.csv")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\patere_final_supabase.csv")

TEXT_COLUMNS = (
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


def deterministic_clean(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    # Patrones bibliográficos y de numeración deterministas
    s = re.sub(r"\b([Nn]{1,2})\ufffd(?=\s|\d|$|[.,;:])", r"\1º", s)
    s = re.sub(r"\b([0-9]+)\ufffd(?=\s|$|[.,;:)])", r"\1º", s)
    # Limpieza de espacios dobles y comas huérfanas
    s = re.sub(r"\s+,", ",", s)
    s = re.sub(r",{2,}", ",", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def build_texto_limpio_ficha(rec: dict[str, str]) -> str:
    desc = (rec.get("description_italian") or "").strip()
    loc = (rec.get("location_italian") or "").strip()
    notes = (rec.get("additional_notes_italian") or "").strip()
    base = desc or " · ".join(p for p in (loc, notes) if p)
    if not base:
        return ""
    # Marcador discreto sin inventar letras ni tildes
    clean = base.replace("\ufffd", "…")
    clean = re.sub(r"[ \t]{2,}", " ", clean).strip()
    return clean


def main() -> None:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    out_fields = list(fieldnames)
    if "texto_limpio_ficha" not in out_fields:
        out_fields.append("texto_limpio_ficha")

    before_ufffd = sum(1 for r in rows if r.get("texto_con_incidencias") == "true")
    after_ufffd = 0
    remaining_patterns: Counter[str] = Counter()
    col_ufffd: Counter[str] = Counter()

    ck_set: set[str] = set()
    pvid_set: set[str] = set()
    dup_ck = 0
    dup_pvid = 0

    out_rows: list[dict[str, Any]] = []
    for raw in rows:
        rec = dict(raw)
        ck = (rec.get("ck_id") or "").strip()
        pvid = (rec.get("PVID") or "").strip()
        if ck in ck_set:
            dup_ck += 1
        ck_set.add(ck)
        if pvid in pvid_set:
            dup_pvid += 1
        pvid_set.add(pvid)

        has_ufffd = False
        for col in TEXT_COLUMNS:
            if col not in rec:
                continue
            val = deterministic_clean(rec.get(col) or "")
            rec[col] = val
            if "\ufffd" in val:
                has_ufffd = True
                col_ufffd[col] += 1
                remaining_patterns.update(re.findall(r"\S{0,8}\ufffd\S{0,8}", val))

        if has_ufffd:
            after_ufffd += 1
        rec["texto_con_incidencias"] = "true" if has_ufffd else "false"
        rec["texto_limpio_ficha"] = build_texto_limpio_ficha(rec)
        out_rows.append(rec)

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(out_rows)

    print("=== RESUMEN SEGUNDA PASADA PATERE ===")
    print(f"Total filas en patere_final_supabase.csv: {len(out_rows)} -> {OUT_CSV}")
    print(f"Duplicados ck_id / PVID:                  {dup_ck} / {dup_pvid}")
    print(f"Filas con U+FFFD antes / después:         {before_ufffd} -> {after_ufffd}")
    print(f"Columnas con U+FFFD restante:             {dict(col_ufffd)}")
    print("Top 10 patrones restantes:")
    for pat, cnt in remaining_patterns.most_common(10):
        print(f"  - {pat!r}: {cnt}")


if __name__ == "__main__":
    main()
