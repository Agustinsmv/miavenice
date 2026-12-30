#!/usr/bin/env python3
"""
Flujo de traducción por lotes con caché para las 50 filas limpias de
`public.altars` desde `C:\\MiaVenice\\Documentos\\altars_final_supabase.csv`.

No toca `public.lugares`, `public.canales`, `public.patere` ni `C:\\MiaVenice\\web\\`.
No guarda ni imprime claves secretas.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
INPUT_CSV = DOCS_DIR / "altars_final_supabase.csv"
CACHE_JSON = DOCS_DIR / "altars_traducciones_cache.json"
OUT_CSV = DOCS_DIR / "altars_traducido_lote1.csv"
ENV_PATH = Path(__file__).resolve().parent.parent / "scripts" / ".env"

PROTECTED_TERMS = (
    "capitello",
    "capitelli",
    "edicola",
    "edicole",
    "altare",
    "altari",
    "sestiere",
    "sestieri",
    "campo",
    "campi",
    "calle",
    "calli",
)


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


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_cache() -> dict[str, dict[str, Any]]:
    if CACHE_JSON.exists():
        try:
            data = json.loads(CACHE_JSON.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def save_cache(cache: dict[str, dict[str, Any]]) -> None:
    CACHE_JSON.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def protect_terms(text: str) -> tuple[str, list[tuple[str, str]]]:
    replacements: list[tuple[str, str]] = []
    out = text
    for idx, term in enumerate(PROTECTED_TERMS):
        pattern = re.compile(rf"\b({re.escape(term)})\b", re.IGNORECASE)
        if not pattern.search(out):
            continue

        def _sub(m: re.Match[str], t_idx: int = idx) -> str:
            token = f"__MVATERM{t_idx}_{len(replacements)}__"
            replacements.append((token, m.group(0)))
            return token

        out = pattern.sub(_sub, out)
    return out, replacements


def restore_terms(text: str, replacements: list[tuple[str, str]]) -> str:
    out = text
    for token, orig in replacements:
        out = re.sub(re.escape(token), orig, out, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def translate_it_to(text: str, target_lang: str) -> str | None:
    protected, reps = protect_terms(text)
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": "it",
            "tl": target_lang,
            "dt": "t",
            "q": protected,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; MiaVenice-AltarsBatch/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, context=get_ssl_context(), timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        translated = "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
        if not translated.strip():
            return None
        return restore_terms(translated, reps)
    except Exception:
        return None


def patch_altar_row(url: str, key: str, ck_id: str, payload: dict[str, Any]) -> None:
    req_url = f"{url}/rest/v1/altars?ck_id=eq.{urllib.parse.quote(ck_id, safe='')}"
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


def fetch_altars_states(url: str, key: str) -> list[dict[str, Any]]:
    req_url = f"{url}/rest/v1/altars?select=ck_id,traduccion_estado,texto_es,texto_en&limit=1000"
    req = urllib.request.Request(
        req_url,
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
    )
    with urllib.request.urlopen(req, context=get_ssl_context(), timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    cache = load_cache()
    translated_new = 0
    reused_cache = 0
    skipped_incidents = 0
    pending_review = 0

    out_rows: list[dict[str, Any]] = []
    patches: list[tuple[str, dict[str, Any]]] = []

    print(f"1. Traduciendo {len(rows)} filas de {INPUT_CSV}...")
    for raw in rows:
        rec = dict(raw)
        ck_id = (rec.get("ck_id") or "").strip()
        has_inc = (rec.get("texto_con_incidencias") or "").strip().lower() == "true"

        if has_inc:
            skipped_incidents += 1
            rec["texto_es"] = ""
            rec["texto_en"] = ""
            rec["traduccion_estado"] = "solo_it"
            rec["traduccion_revisada"] = "false"
            out_rows.append(rec)
            patches.append(
                (
                    ck_id,
                    {
                        "texto_es": None,
                        "texto_en": None,
                        "traduccion_estado": "solo_it",
                        "traduccion_revisada": False,
                    },
                )
            )
            continue

        src = (rec.get("texto_limpio_ficha") or rec.get("description_italian") or "").strip()
        if not src:
            pending_review += 1
            rec["texto_es"] = ""
            rec["texto_en"] = ""
            rec["traduccion_estado"] = "pendiente_revision"
            rec["traduccion_revisada"] = "false"
            out_rows.append(rec)
            patches.append(
                (
                    ck_id,
                    {
                        "texto_es": None,
                        "texto_en": None,
                        "traduccion_estado": "pendiente_revision",
                        "traduccion_revisada": False,
                    },
                )
            )
            continue

        h = text_hash(src)
        cached = cache.get(ck_id)
        if (
            isinstance(cached, dict)
            and cached.get("source_hash") == h
            and cached.get("texto_es")
            and cached.get("texto_en")
        ):
            texto_es = cached["texto_es"]
            texto_en = cached["texto_en"]
            reused_cache += 1
        else:
            texto_es = translate_it_to(src, "es")
            time.sleep(0.12)
            texto_en = translate_it_to(src, "en")
            time.sleep(0.12)
            if texto_es and texto_en:
                cache[ck_id] = {
                    "source_hash": h,
                    "source_text": src,
                    "texto_es": texto_es,
                    "texto_en": texto_en,
                    "traduccion_estado": "limpia",
                }
                translated_new += 1
                if translated_new % 20 == 0:
                    save_cache(cache)
            else:
                pending_review += 1

        estado = "limpia" if (texto_es and texto_en) else "pendiente_revision"
        rec["texto_es"] = texto_es or ""
        rec["texto_en"] = texto_en or ""
        rec["traduccion_estado"] = estado
        rec["traduccion_revisada"] = "false"
        out_rows.append(rec)
        patches.append(
            (
                ck_id,
                {
                    "texto_es": texto_es,
                    "texto_en": texto_en,
                    "traduccion_estado": estado,
                    "traduccion_revisada": False,
                },
            )
        )

    save_cache(cache)

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    print("2. Actualizando public.altars en Supabase (PATCH por ck_id)...")
    supabase_url, service_key = load_supabase_creds()
    updated = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(patch_altar_row, supabase_url, service_key, ck, pl) for ck, pl in patches]
        for fut in as_completed(futs):
            fut.result()
            updated += 1

    sb_rows = fetch_altars_states(supabase_url, service_key)
    sb_estados = Counter(r.get("traduccion_estado") or "null" for r in sb_rows)

    print("\n=== RESUMEN TRADUCCION ALTARS ===")
    print(f"Total filas CSV:            {len(out_rows)}")
    print(f"Traducidas OK (nuevas):     {translated_new}")
    print(f"Reutilizadas de caché:      {reused_cache}")
    print(f"Omitidas por incidencia:    {skipped_incidents} (traduccion_estado='solo_it')")
    print(f"Pendientes de revisión:     {pending_review}")
    print(f"Filas actualizadas Supabase:{updated}")
    print(f"Verificación public.altars: {dict(sb_estados)}")
    print(f"Caché: {CACHE_JSON}")
    print(f"CSV respaldo: {OUT_CSV}")


if __name__ == "__main__":
    main()
