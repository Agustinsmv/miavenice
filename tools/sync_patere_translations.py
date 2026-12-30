#!/usr/bin/env python3
"""
Auditoría, reconciliación y sincronización de traducciones de `public.patere`
desde `patere_traducido_lote1.csv` y `patere_traducciones_cache.json`.

No modifica `public.lugares`, `public.canales` ni `C:\\MiaVenice\\web\\`.
No guarda ni imprime claves secretas.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
CSV_PATH = DOCS_DIR / "patere_traducido_lote1.csv"
CACHE_PATH = DOCS_DIR / "patere_traducciones_cache.json"
ENV_PATH = Path(__file__).resolve().parent.parent / "scripts" / ".env"


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def load_supabase_creds() -> tuple[str, str]:
    env: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    url = os.environ.get("SUPABASE_URL") or env.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or env.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        raise RuntimeError("Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en entorno o scripts/.env")
    return url, key


def fetch_patere_state(url: str, key: str) -> list[dict[str, Any]]:
    all_rows: list[dict[str, Any]] = []
    offset = 0
    limit = 1000
    while True:
        req_url = (
            f"{url}/rest/v1/patere"
            f"?select=ck_id,pvid,traduccion_estado,texto_es,texto_en,traduccion_revisada,texto_con_incidencias"
            f"&order=ck_id.asc&limit={limit}&offset={offset}"
        )
        req = urllib.request.Request(
            req_url,
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, context=get_ssl_context(), timeout=20) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
        if not isinstance(batch, list) or not batch:
            break
        all_rows.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
    return all_rows


def patch_row(url: str, key: str, ck_id: str, payload: dict[str, Any]) -> None:
    req_url = f"{url}/rest/v1/patere?ck_id=eq.{urllib.parse.quote(ck_id, safe='')}"
    req = urllib.request.Request(
        req_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
        method="PATCH",
    )
    try:
        with urllib.request.urlopen(req, context=get_ssl_context(), timeout=20):
            return
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {err.code} en ck_id={ck_id}: {body}") from err


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def main() -> None:
    supabase_url, service_key = load_supabase_creds()

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}

    csv_by_ck = {(r.get("ck_id") or "").strip(): r for r in csv_rows}
    csv_estados = Counter((r.get("traduccion_estado") or "null") for r in csv_rows)
    csv_con_es_en = sum(
        1 for r in csv_rows if (r.get("texto_es") or "").strip() and (r.get("texto_en") or "").strip()
    )

    print("=== 1. AUDITORÍA PREVIA ===")
    print(f"CSV patere_traducido_lote1.csv: {len(csv_rows)} filas | con texto_es y texto_en: {csv_con_es_en}")
    print(f"Desglose CSV por traduccion_estado: {dict(csv_estados)}")

    sb_before = fetch_patere_state(supabase_url, service_key)
    sb_before_estados = Counter(r.get("traduccion_estado") or "null" for r in sb_before)
    print(f"Supabase antes ({len(sb_before)} filas): {dict(sb_before_estados)}")

    null_cks = [r["ck_id"] for r in sb_before if not r.get("traduccion_estado")]
    null_csv_states = Counter((csv_by_ck.get(ck, {}).get("traduccion_estado") or "no_en_csv") for ck in null_cks)
    print(f"Las {len(null_cks)} filas con traduccion_estado=NULL en Supabase corresponden en el CSV a: {dict(null_csv_states)}")
    if null_cks:
        print(f"  Muestra ck_id con NULL en Supabase (5): {null_cks[:5]}")

    pending_rows = [r for r in csv_rows if (r.get("traduccion_estado") or "").strip() == "pendiente_revision"]
    for pr in pending_rows:
        print(
            f"Fila pendiente_revision -> ck_id={pr.get('ck_id')} | PVID={pr.get('PVID')} | "
            f"texto_limpio_ficha={pr.get('texto_limpio_ficha')!r} | "
            f"description_italian={pr.get('description_italian')!r} | "
            f"location_italian={pr.get('location_italian')!r}"
        )

    # Reconciliar CSV + caché
    tasks: list[tuple[str, dict[str, Any]]] = []
    for rec in csv_rows:
        ck_id = (rec.get("ck_id") or "").strip()
        if not ck_id:
            continue
        has_inc = (rec.get("texto_con_incidencias") or "").strip().lower() == "true"
        estado_csv = (rec.get("traduccion_estado") or "").strip()

        if has_inc:
            payload = {
                "texto_es": None,
                "texto_en": None,
                "traduccion_estado": "solo_it",
                "traduccion_revisada": False,
            }
        else:
            src = (rec.get("texto_limpio_ficha") or rec.get("description_italian") or "").strip()
            cached = cache.get(ck_id) if isinstance(cache, dict) else None
            es_val = (rec.get("texto_es") or "").strip()
            en_val = (rec.get("texto_en") or "").strip()
            if (
                isinstance(cached, dict)
                and src
                and cached.get("source_hash") == text_hash(src)
                and cached.get("texto_es")
                and cached.get("texto_en")
            ):
                es_val = cached["texto_es"]
                en_val = cached["texto_en"]

            if es_val and en_val:
                estado_final = "limpia"
            elif estado_csv == "pendiente_revision" or not src:
                estado_final = "pendiente_revision"
            else:
                estado_final = "pendiente_revision"

            payload = {
                "texto_es": es_val or None,
                "texto_en": en_val or None,
                "traduccion_estado": estado_final,
                "traduccion_revisada": False,
            }
        tasks.append((ck_id, payload))

    print(f"\n=== 2. SINCRONIZANDO {len(tasks)} FILAS EN SUPABASE ===")
    updated = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(patch_row, supabase_url, service_key, ck, pl) for ck, pl in tasks]
        for fut in as_completed(futs):
            fut.result()
            updated += 1

    sb_after = fetch_patere_state(supabase_url, service_key)
    sb_after_estados = Counter(r.get("traduccion_estado") or "null" for r in sb_after)
    sb_after_es_en = sum(
        1 for r in sb_after if (r.get("texto_es") or "").strip() and (r.get("texto_en") or "").strip()
    )

    print("\n=== 3. VERIFICACIÓN FINAL ===")
    print(f"Filas actualizadas en public.patere: {updated}")
    print(f"Total filas en public.patere:      {len(sb_after)}")
    print(f"Con texto_es y texto_en en Supabase: {sb_after_es_en}")
    print(f"Desglose final por traduccion_estado: {dict(sb_after_estados)}")


if __name__ == "__main__":
    main()
