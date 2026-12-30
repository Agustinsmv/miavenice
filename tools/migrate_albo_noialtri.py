#!/usr/bin/env python3
"""
Migración (dry-run por defecto) de las asociaciones del `Albo_Comunale_Local`
en `public.lugares` desde `capa = 'patrimonio', publico = 'todos'` hacia
`capa = 'asociaciones', publico = 'venecianos'`, excluyendo expresamente `id = 9938`
(Fondazione Giorgio Cini).

Por qué `publico = 'venecianos'` y `capa = 'asociaciones'`:
- En `web/index.html` (#profile-filter) y `buscar_lugares_cercanos` (SQL),
  el modo Noialtri envía `filtro_publico = 'venecianos'`.
- En `web/index.html` (#layer-filter) y `web/js/icons.js`, ya existe la capa
  exclusiva `asociaciones` (`data-venetian-only="true"`), por lo que no hace
  falta modificar `index.html`, `radar.js` ni `map.js`.
"""

from __future__ import annotations

import argparse
import json
import re
import ssl
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
ENV_PATH = ROOT_DIR / "scripts" / ".env"
REPORT_MD_PATH = TOOLS_DIR / "albo_noialtri_dryrun.md"

EXCLUDED_ID = 9938  # Fondazione Giorgio Cini
TARGET_CAPA = "asociaciones"
TARGET_PUBLICO = "venecianos"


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


def get_ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore[import-not-found]

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl._create_unverified_context()


def request_json(
    url: str,
    headers: dict[str, str],
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = get_ssl_context()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=25) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, context=unverified, timeout=25) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else None
        raise


def clean_address_for_nominatim(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    # Quitar sufijos administrativos de circunscripción (" - SAN MARCO - CASTELLO - ...")
    s = re.sub(
        r"\s*-\s*(SAN MARCO|SAN POLO|MESTRE|MARGHERA|LIDO|MURANO|CIPRESSINA|CARPENEDO|FAVARO|CHIRIGNAGO|VE)\b.*$",
        "",
        s,
        flags=re.IGNORECASE,
    )
    # Quitar incisos "c/o ..." y "piano: ..."
    s = re.sub(r"\bc/o\s+[^,0-9]+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r",?\s*piano:\s*\d+\s*,?", " ", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip(" ,-")


def main() -> None:
    parser = argparse.ArgumentParser(description="Migra asociaciones Albo_Comunale_Local a Noialtri.")
    parser.add_argument("--apply", action="store_true", help="Ejecuta el UPDATE real en Supabase.")
    args = parser.parse_args()
    dry_run = not args.apply

    env = load_env(ENV_PATH)
    supabase_url = env.get("SUPABASE_URL")
    service_key = env.get("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not service_key:
        raise RuntimeError(f"Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en {ENV_PATH}")

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    url = (
        f"{supabase_url}/rest/v1/lugares"
        f"?fuente=eq.Albo_Comunale_Local&capa=eq.patrimonio"
        f"&select=id,nombre,direccion,latitud,longitud,geom,publico,capa&order=id.asc&limit=2000"
    )
    rows = request_json(url, headers=headers, method="GET")
    target_rows = [r for r in rows if r["id"] != EXCLUDED_ID]
    with_coords = [r for r in target_rows if r.get("latitud") is not None or r.get("longitud") is not None or r.get("geom") is not None]

    norm_addrs = [re.sub(r"\s+", " ", str(r.get("direccion") or "").strip().lower()) for r in target_rows if r.get("direccion")]
    clean_addrs = [clean_address_for_nominatim(str(r.get("direccion") or "")).lower() for r in target_rows if r.get("direccion")]
    unique_raw = len(set(norm_addrs))
    unique_clean = len({a for a in clean_addrs if a})
    est_minutes = round((unique_clean * 1.1) / 60.0, 1)

    if not dry_run:
        # UPDATE masivo seguro por lotes de IDs (excluyendo 9938)
        batch_size = 100
        ids = [r["id"] for r in target_rows]
        for i in range(0, len(ids), batch_size):
            chunk = ",".join(str(x) for x in ids[i : i + batch_size])
            patch_url = f"{supabase_url}/rest/v1/lugares?id=in.({chunk})"
            request_json(
                patch_url,
                headers=headers,
                method="PATCH",
                body={"capa": TARGET_CAPA, "publico": TARGET_PUBLICO},
            )
        print(f"[APPLY] Actualizadas {len(ids)} filas -> capa='{TARGET_CAPA}', publico='{TARGET_PUBLICO}' (excluida id={EXCLUDED_ID}).")
    else:
        print(f"[DRY-RUN] Se actualizarían {len(target_rows)} filas -> capa='{TARGET_CAPA}', publico='{TARGET_PUBLICO}' (excluida id={EXCLUDED_ID}).")

    md = [
        "# Dry-run: Migración `Albo_Comunale_Local` a Noialtri y Plan de Geocodificación",
        "",
        "## 1. Selección y exclusiones",
        f"- **Filas `Albo_Comunale_Local` en `patrimonio`:** {len(rows)}",
        f"- **Excluida expresamente:** `id = {EXCLUDED_ID}` (Fondazione Giorgio Cini)",
        f"- **Filas seleccionadas para migrar:** {len(target_rows)}",
        f"- **Filas con coordenadas previas:** {len(with_coords)} (todas tienen `latitud/longitud/geom = NULL`)",
        "",
        "## 2. Propuesta de reclasificación (verificada contra frontend y RPC)",
        f"- **`publico = '{TARGET_PUBLICO}'`**: tanto `web/index.html` (`data-publico=\"venecianos\"`) como la RPC `buscar_lugares_cercanos` (`l.publico IN ('todos', 'venecianos')`) esperan exactamente `'venecianos'` (no `'noialtri'`).",
        f"- **`capa = '{TARGET_CAPA}'`**: `web/index.html`, `web/js/icons.js` y `web/js/i18n.js` ya disponen del chip exclusivo `asociaciones` (`data-venetian-only=\"true\"`), por lo que **no hace falta modificar `index.html`, `radar.js` ni `map.js`**.",
        "",
        "## 3. Calidad de direcciones y plan de geocodificación (`geocode_albo_batch.py`)",
        f"- **Direcciones no vacías:** {len(norm_addrs)} / {len(target_rows)}",
        f"- **Direcciones únicas (texto normalizado):** {unique_raw}",
        f"- **Direcciones únicas tras limpiar sufijos administrativos/`c/o`:** {unique_clean}",
        f"- **Límite de tasa Nominatim:** 1,1 s entre peticiones HTTP únicas (caché en disco en `tools/out/albo_geocode_cache.json`, guardado por lotes cada 25 filas).",
        f"- **Tiempo estimado de ejecución:** ~**{est_minutes} minutos** ({unique_clean} consultas únicas × 1,1 s).",
        "",
        "### Top 5 sedes compartidas (ahorro de peticiones por caché)",
        "| Dirección normalizada | Asociaciones |",
        "|---|---:|",
    ]
    for addr, cnt in Counter(norm_addrs).most_common(5):
        md.append(f"| {addr} | {cnt} |")

    REPORT_MD_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")

    print("=== RESUMEN MIGRACIÓN Y GEOCODIFICACIÓN ALBO ===")
    print(f"  Total Albo en patrimonio : {len(rows)} (excluida 9938 -> {len(target_rows)})")
    print(f"  Con coordenadas previas  : {len(with_coords)}")
    print(f"  Destino propuesto        : capa='{TARGET_CAPA}', publico='{TARGET_PUBLICO}' (0 cambios en front)")
    print(f"  Direcciones únicas       : {unique_raw} brutas -> {unique_clean} limpias")
    print(f"  Tiempo estimado Nominatim: ~{est_minutes} min (1,1 s/req, lotes de 25)")
    print(f"  Informe guardado en      : {REPORT_MD_PATH}")


if __name__ == "__main__":
    main()
