#!/usr/bin/env python3
"""
Flujo de traducción por lotes con caché para `public.patere` a partir de
`C:\\MiaVenice\\Documentos\\patere_final_supabase.csv`.

- Traduce únicamente las filas con `texto_con_incidencias == "false"` (323 filas)
  a `texto_es` (castellano) y `texto_en` (inglés), respetando términos
  arquitectónicos venecianos y numeración histórica.
- Cachea en `C:\\MiaVenice\\Documentos\\patere_traducciones_cache.json`
  indexada por `ck_id` + hash SHA-256 del texto origen.
- Marca las 170 filas con `texto_con_incidencias == "true"` como `solo_it`.
- Exporta `C:\\MiaVenice\\Documentos\\patere_traducido_lote1.csv`.
- Con `--apply`, actualiza `public.patere` en Supabase vía PATCH por `ck_id`
  (sin tocar `ck_id`, `pvid`, `texto_limpio_ficha`, `description_italian` ni
  `texto_con_incidencias`).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DOCS_DIR = Path(r"C:\MiaVenice\Documentos")
INPUT_CSV = DOCS_DIR / "patere_final_supabase.csv"
CACHE_JSON = DOCS_DIR / "patere_traducciones_cache.json"
OUT_CSV = DOCS_DIR / "patere_traducido_lote1.csv"
ENV_PATH = Path(__file__).resolve().parent.parent / "scripts" / ".env"

PROTECTED_TERMS = (
    "patera",
    "patere",
    "formella",
    "formelle",
    "pentafora",
    "trifora",
    "bifora",
    "monofora",
    "lesena",
    "lesene",
    "sestiere",
    "sestieri",
)


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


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
    """Protege términos arquitectónicos clave para que el traductor no los deforme."""
    replacements: list[tuple[str, str]] = []
    out = text
    for idx, term in enumerate(PROTECTED_TERMS):
        pattern = re.compile(rf"\b({re.escape(term)})\b", re.IGNORECASE)
        matches = list(pattern.finditer(out))
        if not matches:
            continue
        # Conservamos la forma original del primer match o minúscula/capitalización
        def _sub(m: re.Match[str]) -> str:
            token = f"__MVTERM{idx}_{len(replacements)}__"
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
        headers={"User-Agent": "Mozilla/5.0 (compatible; MiaVenice-PatereBatch/1.0)"},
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


def patch_patere_row(
    supabase_url: str,
    service_key: str,
    ck_id: str,
    payload: dict[str, Any],
) -> None:
    url = f"{supabase_url}/rest/v1/patere?ck_id=eq.{urllib.parse.quote(ck_id, safe='')}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Traduce con caché las filas limpias de patere y opcionalmente aplica en Supabase."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actualiza public.patere en Supabase (requiere columnas texto_es/texto_en/traduccion_estado/traduccion_revisada).",
    )
    args = parser.parse_args()

    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"No se encontró {INPUT_CSV}")

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        base_fields = list(reader.fieldnames or [])
        rows = list(reader)

    cache = load_cache()
    out_fields = list(base_fields)
    for col in ("texto_es", "texto_en", "traduccion_estado", "traduccion_revisada"):
        if col not in out_fields:
            out_fields.append(col)

    translated_new = 0
    reused_cache = 0
    skipped_incidents = 0
    pending_review = 0

    out_rows: list[dict[str, Any]] = []
    supabase_updates: list[tuple[str, dict[str, Any]]] = []

    print(f"1. Procesando {len(rows)} filas de {INPUT_CSV}...")
    for idx, raw in enumerate(rows, start=1):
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
            supabase_updates.append(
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

        source_text = (rec.get("texto_limpio_ficha") or rec.get("description_italian") or "").strip()
        if not source_text:
            pending_review += 1
            rec["texto_es"] = ""
            rec["texto_en"] = ""
            rec["traduccion_estado"] = "pendiente_revision"
            rec["traduccion_revisada"] = "false"
            out_rows.append(rec)
            supabase_updates.append(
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

        src_hash = text_hash(source_text)
        cached = cache.get(ck_id)
        if (
            isinstance(cached, dict)
            and cached.get("source_hash") == src_hash
            and cached.get("texto_es")
            and cached.get("texto_en")
        ):
            texto_es = cached["texto_es"]
            texto_en = cached["texto_en"]
            reused_cache += 1
        else:
            texto_es = translate_it_to(source_text, "es")
            time.sleep(0.12)
            texto_en = translate_it_to(source_text, "en")
            time.sleep(0.12)
            if texto_es and texto_en:
                cache[ck_id] = {
                    "source_hash": src_hash,
                    "source_text": source_text,
                    "texto_es": texto_es,
                    "texto_en": texto_en,
                    "traduccion_estado": "limpia",
                }
                translated_new += 1
                if translated_new % 25 == 0:
                    save_cache(cache)
            else:
                pending_review += 1

        estado = "limpia" if (texto_es and texto_en) else "pendiente_revision"
        rec["texto_es"] = texto_es or ""
        rec["texto_en"] = texto_en or ""
        rec["traduccion_estado"] = estado
        rec["traduccion_revisada"] = "false"
        out_rows.append(rec)
        supabase_updates.append(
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

        if idx % 100 == 0 or idx == len(rows):
            print(f"   Procesadas {idx}/{len(rows)}...")

    save_cache(cache)

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(out_rows)

    print("\n=== RESUMEN TRADUCCION PATERE ===")
    print(f"Total filas CSV:            {len(out_rows)}")
    print(f"Traducidas OK (nuevas):     {translated_new}")
    print(f"Reutilizadas de caché:      {reused_cache}")
    print(f"Omitidas por incidencia:    {skipped_incidents} (traduccion_estado='solo_it')")
    print(f"Pendientes de revisión:     {pending_review}")
    print(f"Caché guardada en:          {CACHE_JSON}")
    print(f"CSV respaldo exportado en:  {OUT_CSV}")

    if not args.apply:
        print("\nModo preparación activo (sin --apply): no se escribió en Supabase.")
        return

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    updated = 0
    for ck_id, payload in supabase_updates:
        patch_patere_row(supabase_url, service_key, ck_id, payload)
        updated += 1
    print(f"Actualización completada en Supabase (public.patere): {updated} filas actualizadas.")


if __name__ == "__main__":
    main()
