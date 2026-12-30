"""Ejecuta create_palacios_tassini.sql en Supabase y verifica RLS y conteos."""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

import psycopg2

SQL_PATH = Path(r"C:\MiaVenice\Documentos\create_palacios_tassini.sql")
ENV_PATH = Path(r"C:\MiaVenice\scripts\.env")
WEB_CONFIG_PATH = Path(r"C:\MiaVenice\web\js\config.js")


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def load_anon_creds() -> tuple[str, str]:
    txt = WEB_CONFIG_PATH.read_text(encoding="utf-8")
    url_m = re.search(r'SUPABASE_URL\s*=\s*"([^"]+)"', txt)
    key_m = re.search(r'SUPABASE_PUBLISHABLE_KEY\s*=\s*"([^"]+)"', txt)
    if not url_m or not key_m:
        raise RuntimeError("No se encontraron credenciales públicas en web/js/config.js")
    return url_m.group(1), key_m.group(1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Ejecuta el SQL en Supabase")
    args = parser.parse_args()

    sql_text = SQL_PATH.read_text(encoding="utf-8")
    if not args.apply:
        print(f"DRY-RUN: {SQL_PATH} ({len(sql_text):,} chars). Pasa --apply para ejecutar.")
        return

    env = load_env()
    db_url = os.environ.get("DATABASE_URL") or env.get("DATABASE_URL")
    if not db_url:
        raise RuntimeError("Falta DATABASE_URL en entorno o scripts/.env")

    with psycopg2.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_text)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM public.palacios_tassini;")
            total = cur.fetchone()[0]

            cur.execute(
                "SELECT estado_revision, COUNT(*), ARRAY_AGG(numero ORDER BY numero) "
                "FROM public.palacios_tassini GROUP BY estado_revision ORDER BY estado_revision;"
            )
            estados = cur.fetchall()

            cur.execute(
                "SELECT COUNT(*) FROM public.palacios_tassini WHERE fuentes_externas IS NOT NULL;"
            )
            with_fuentes = cur.fetchone()[0]

            cur.execute(
                "SELECT relrowsecurity FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = 'palacios_tassini';"
            )
            rls_enabled = cur.fetchone()[0]

            cur.execute(
                "SELECT 'lugares', COUNT(*) FROM public.lugares "
                "UNION ALL SELECT 'canales', COUNT(*) FROM public.canales "
                "UNION ALL SELECT 'patere', COUNT(*) FROM public.patere "
                "UNION ALL SELECT 'altars', COUNT(*) FROM public.altars;"
            )
            existing_counts = cur.fetchall()

    print(f"palacios_tassini total: {total}")
    for est, cnt, nums in estados:
        sample = nums if cnt <= 5 else f"{cnt} filas"
        print(f"  estado_revision={est}: {cnt} ({sample})")
    print(f"palacios_tassini con fuentes_externas NOT NULL: {with_fuentes}")
    print(f"RLS activo (relrowsecurity): {rls_enabled}")
    print("Tablas existentes intactas:", dict(existing_counts))

    # Verificar lectura/escritura con clave anon vía REST
    supa_url, anon_key = load_anon_creds()
    req_get = urllib.request.Request(
        f"{supa_url}/rest/v1/palacios_tassini?select=numero,nombre_es,estado_revision&limit=2&order=numero.asc",
        headers={"apikey": anon_key, "Authorization": f"Bearer {anon_key}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req_get, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print(f"REST anon SELECT status={resp.status}, sample={[(d['numero'], d['estado_revision']) for d in data]}")

    req_post = urllib.request.Request(
        f"{supa_url}/rest/v1/palacios_tassini",
        data=json.dumps({"numero": 9999, "slug": "test-rls", "nombre_es": "x", "nombre_en": "x", "nombre_it": "x", "descripcion_es": "x", "descripcion_en": "x", "descripcion_it": "x", "estado_revision": "pendiente"}).encode("utf-8"),
        method="POST",
        headers={"apikey": anon_key, "Authorization": f"Bearer {anon_key}", "Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req_post, timeout=15)
        print("ALERTA: anon POST permitido!")
    except urllib.error.HTTPError as e:
        print(f"REST anon POST bloqueado por RLS: HTTP {e.code}")


if __name__ == "__main__":
    main()
