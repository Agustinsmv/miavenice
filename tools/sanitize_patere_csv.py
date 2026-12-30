#!/usr/bin/env python3
"""
Sanea `C:\\MiaVenice\\Documentos\\patere_listo_supabase.csv` antes de crear
`public.patere` en Supabase (sin tocar `public.lugares`, `public.canales` ni
`C:\\MiaVenice\\web\\`).

Genera:
  - C:\\MiaVenice\\Documentos\\patere_saneado.csv
"""

from __future__ import annotations

import csv
import re
import ssl
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

INPUT_CSV = Path(r"C:\MiaVenice\Documentos\patere_listo_supabase.csv")
OUT_CSV = Path(r"C:\MiaVenice\Documentos\patere_saneado.csv")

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
    "coord_nota",
)

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_text(val: str) -> tuple[str, bool]:
    """Limpia caracteres de control y reemplaza patrones obvios de ordinales con U+FFFD."""
    orig = val or ""
    s = CONTROL_CHARS_RE.sub("", orig)
    # Patrones evidentes: n\ufffd -> nº, 1\ufffd -> 1º, 2\ufffd -> 2º, etc.
    s = re.sub(r"\b([Nn])\ufffd(?=\s|\d|$|[.,;:])", r"\1º", s)
    s = re.sub(r"\b([1-9])\ufffd(?=\s|$|[.,;:])", r"\1º", s)
    s = re.sub(r"[ \t]+", " ", s).strip()
    return s, (s != orig.strip())


def probe_url(url: str, timeout: int = 5) -> tuple[bool, str]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "MiaVenice-PatereCheck/1.0"},
        method="HEAD",
    )
    try:
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
            return (200 <= resp.status < 400), f"HTTP {resp.status}"
    except urllib.error.HTTPError as err:
        return False, f"HTTP {err.code}"
    except Exception as err:
        return False, type(err).__name__ + f": {str(err)[:80]}"


def main() -> None:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    # Muestreo rápido de image_url (http:// vs https://) sobre 6 URLs reales
    sample_http_urls = [
        r["image_url"].strip()
        for r in rows
        if (r.get("image_url") or "").strip().lower().startswith("http://")
    ][:6]

    https_supported_count = 0
    http_alive_count = 0
    sample_results: list[dict[str, str]] = []

    print(f"1. Probando muestra de {len(sample_http_urls)} URLs de image_url (http:// y https://)...")
    for u in sample_http_urls:
        https_u = "https://" + u[len("http://"):]
        ok_https, msg_https = probe_url(https_u, timeout=5)
        ok_http, msg_http = probe_url(u, timeout=5)
        if ok_https:
            https_supported_count += 1
        if ok_http:
            http_alive_count += 1
        sample_results.append(
            {
                "url": u,
                "http": msg_http,
                "https": msg_https,
            }
        )
        print(f"   - {u} | http={msg_http} | https={msg_https}")

    domain_supports_https = len(sample_http_urls) > 0 and https_supported_count == len(sample_http_urls)

    out_fields = fieldnames + ["texto_con_incidencias", "image_url_segura", "image_url_estado"]
    out_rows: list[dict[str, Any]] = []

    ck_set: set[str] = set()
    pvid_set: set[str] = set()
    dup_ck = 0
    dup_pvid = 0

    rows_touched_text = 0
    rows_residual_ufffd = 0
    origin_counts: Counter[str] = Counter()
    img_state_counts: Counter[str] = Counter()

    for raw in rows:
        rec = dict(raw)
        ck = str(rec.get("ck_id") or "").strip()
        pvid = str(rec.get("PVID") or "").strip()
        if ck in ck_set:
            dup_ck += 1
        ck_set.add(ck)
        if pvid in pvid_set:
            dup_pvid += 1
        pvid_set.add(pvid)

        touched = False
        residual = False
        for col in TEXT_COLUMNS:
            if col not in rec:
                continue
            cleaned, changed = sanitize_text(rec.get(col) or "")
            rec[col] = cleaned
            if changed:
                touched = True
            if "\ufffd" in cleaned:
                residual = True

        if touched:
            rows_touched_text += 1
        if residual:
            rows_residual_ufffd += 1

        rec["texto_con_incidencias"] = "true" if residual else "false"

        img = str(rec.get("image_url") or "").strip()
        if not img:
            rec["image_url_segura"] = ""
            rec["image_url_estado"] = "sin_url"
        elif img.lower().startswith("https://"):
            rec["image_url_segura"] = img
            rec["image_url_estado"] = "https_ok"
        elif img.lower().startswith("http://"):
            if domain_supports_https:
                rec["image_url_segura"] = "https://" + img[len("http://"):]
                rec["image_url_estado"] = "https_ok"
            else:
                rec["image_url_segura"] = ""
                rec["image_url_estado"] = "http_no_verificada_https"
        else:
            rec["image_url_segura"] = ""
            rec["image_url_estado"] = "formato_desconocido"

        img_state_counts[rec["image_url_estado"]] += 1
        origin_counts[str(rec.get("coord_origen") or "")] += 1
        out_rows.append(rec)

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(out_rows)

    print("\n=== RESUMEN SANEAMIENTO PATERE ===")
    print(f"Total filas en patere_saneado.csv: {len(out_rows)} -> {OUT_CSV}")
    print(f"Duplicados ck_id / PVID:           {dup_ck} / {dup_pvid}")
    print(f"Filas tocadas por limpieza texto:  {rows_touched_text}")
    print(f"Filas con U+FFFD residual:         {rows_residual_ufffd}")
    print("Estado de image_url:")
    for k, v in img_state_counts.most_common():
        print(f"  - {k}: {v}")
    print("Conteo por coord_origen:")
    for k, v in origin_counts.most_common():
        print(f"  - {k}: {v}")


if __name__ == "__main__":
    main()
