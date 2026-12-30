"""
Inyector en vivo para MiaVenice:
- Actualiza `public.mareas_tiempo_real` desde el JSON oficial del CPSM (dati.venezia.it)
- Actualiza `public.alertas_sciopero` desde los avisos oficiales de ACTV / AVM

Uso:
    python scripts/inyector_supabase.py --dry-run
    python scripts/inyector_supabase.py
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import os
from pathlib import Path
import re
import sys
from typing import Any

import requests

# ---------------------------------------------------------------------------
# Fuentes oficiales en vivo (modificar aquí si cambia algún endpoint)
# ---------------------------------------------------------------------------
TIDE_SOURCE_URL = (
    "https://dati.venezia.it/sites/default/files/dataset/opendata/livello.json"
)
ALERTS_SOURCE_URL = "https://actv.avmspa.it/it"
ALERTS_BASE_URL = "https://actv.avmspa.it"

REQUEST_TIMEOUT = 15
USER_AGENT = "MiaVenice-ETL/1.0 (+https://github.com/miavenice)"


def load_env_file(env_path: Path) -> None:
    """Carga variables KEY=VALUE desde scripts/.env sin sobreescribir el entorno."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def parse_tide_value_cm(raw_value: Any) -> float | None:
    """Convierte valores como '0.49 m' o '49 cm' a centímetros (float)."""
    if raw_value is None:
        return None
    text = str(raw_value).strip().lower().replace(",", ".")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    num = float(match.group(0))
    if "cm" in text:
        return round(num, 2)
    # El feed oficial livello.json expresa el nivel en metros (ej. '0.49 m')
    return round(num * 100.0, 2)


def fetch_tides(session: requests.Session) -> list[dict[str, Any]]:
    """Descarga y normaliza las lecturas de marea en tiempo real del CPSM."""
    resp = session.get(TIDE_SOURCE_URL, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, list):
        raise ValueError("El JSON de mareas no devolvió una lista.")

    now_utc = datetime.now(timezone.utc).isoformat()
    rows: list[dict[str, Any]] = []

    for item in payload:
        if not isinstance(item, dict):
            continue
        id_estacion = str(item.get("ID_stazione") or "").strip()
        estacion = str(item.get("stazione") or "").strip()
        fecha_lectura = str(item.get("data") or "").strip()
        nivel_cm = parse_tide_value_cm(item.get("valore"))

        if not id_estacion or not estacion or nivel_cm is None:
            continue

        try:
            lat = float(str(item.get("latDDN", "")).replace(",", "."))
            lon = float(str(item.get("lonDDE", "")).replace(",", "."))
        except ValueError:
            continue

        rows.append(
            {
                "id_estacion": id_estacion,
                "estacion": estacion,
                "fecha_lectura": fecha_lectura,
                "nivel_cm": nivel_cm,
                "latitud": lat,
                "longitud": lon,
                "geom": f"SRID=4326;POINT({lon} {lat})",
                "sincronizado_utc": now_utc,
            }
        )

    return rows


def fetch_alerts(session: requests.Session) -> list[dict[str, Any]]:
    """Extrae los avisos y alertas de servicio / sciopero desde actv.avmspa.it."""
    resp = session.get(ALERTS_SOURCE_URL, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    page_html = resp.text

    # Acotamos al bloque de News/Avvisi si está presente para evitar enlaces de menú
    news_match = re.search(
        r'class="[^"]*view-id-news[^"]*".*?(?=<section|<footer|</main|$)',
        page_html,
        re.S | re.I,
    )
    target_html = news_match.group(0) if news_match else page_html

    pattern = re.compile(
        r'<a[^>]+href="(/it/content/[^"]+)"[^>]*>(.*?)</a>',
        re.S | re.I,
    )

    now_utc = datetime.now(timezone.utc).isoformat()
    seen_urls: set[str] = set()
    rows: list[dict[str, Any]] = []

    excluded_slugs = (
        "home-actv",
        "trasparenza-actv",
        "lavora-con-noi",
        "portale-fornitori",
        "privacy-actv",
        "home-validatrice",
    )

    for href, inner in pattern.findall(target_html):
        if any(slug in href for slug in excluded_slugs):
            continue

        title_clean = re.sub(r"<[^>]+>", "", inner)
        title_clean = html.unescape(re.sub(r"\s+", " ", title_clean)).strip()
        if len(title_clean) < 12:
            continue

        full_url = f"{ALERTS_BASE_URL}{href}"
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        lower_text = f"{title_clean} {href}".lower()
        tipo = "SCIOPERO" if "sciopero" in lower_text else "AVVISO_SERVIZIO"

        rows.append(
            {
                "tipo_alerta": tipo,
                "titulo": title_clean,
                "url": full_url,
                "detectado_utc": now_utc,
            }
        )

    return rows


def build_supabase_headers(service_key: str, *, upsert: bool = False) -> dict[str, str]:
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    if upsert:
        headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
    else:
        headers["Prefer"] = "return=minimal"
    return headers


def upsert_tides(
    session: requests.Session,
    supabase_url: str,
    service_key: str,
    rows: list[dict[str, Any]],
) -> None:
    if not rows:
        return
    endpoint = f"{supabase_url.rstrip('/')}/rest/v1/mareas_tiempo_real?on_conflict=id_estacion"
    resp = session.post(
        endpoint,
        headers=build_supabase_headers(service_key, upsert=True),
        json=rows,
        timeout=REQUEST_TIMEOUT,
    )
    if not resp.ok:
        raise RuntimeError(f"HTTP {resp.status_code} en mareas_tiempo_real: {resp.text[:300]}")


def upsert_alerts(
    session: requests.Session,
    supabase_url: str,
    service_key: str,
    rows: list[dict[str, Any]],
) -> int:
    if not rows:
        return 0
    base = f"{supabase_url.rstrip('/')}/rest/v1/alertas_sciopero"
    upsert_url = f"{base}?on_conflict=url"
    resp = session.post(
        upsert_url,
        headers=build_supabase_headers(service_key, upsert=True),
        json=rows,
        timeout=REQUEST_TIMEOUT,
    )
    if resp.ok:
        return len(rows)

    # Si `url` no tiene restricción UNIQUE (42P10), evitamos duplicados consultando los existentes
    if resp.status_code == 400 and "42P10" in resp.text:
        existing_resp = session.get(
            f"{base}?select=url",
            headers=build_supabase_headers(service_key, upsert=False),
            timeout=REQUEST_TIMEOUT,
        )
        existing_resp.raise_for_status()
        existing_urls = {r.get("url") for r in existing_resp.json() if r.get("url")}
        new_rows = [r for r in rows if r["url"] not in existing_urls]
        if not new_rows:
            return 0
        insert_resp = session.post(
            base,
            headers=build_supabase_headers(service_key, upsert=False),
            json=new_rows,
            timeout=REQUEST_TIMEOUT,
        )
        if not insert_resp.ok:
            raise RuntimeError(
                f"HTTP {insert_resp.status_code} al insertar alertas: {insert_resp.text[:300]}"
            )
        return len(new_rows)

    raise RuntimeError(f"HTTP {resp.status_code} en alertas_sciopero: {resp.text[:300]}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Actualiza mareas_tiempo_real y alertas_sciopero en Supabase."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Descarga y muestra las filas detectadas sin escribir en Supabase.",
    )
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    load_env_file(script_dir / ".env")

    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not args.dry_run and (
        not supabase_url
        or not service_key
        or service_key.startswith(("REEMPLAZAR_", "PEGA_AQUI_"))
    ):
        print(
            "[ERROR] Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en scripts/.env o en el entorno.",
            file=sys.stderr,
        )
        return 1

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    tides: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    errors = 0

    try:
        tides = fetch_tides(session)
        print(f"[mareas] Estaciones detectadas: {len(tides)}")
    except Exception as exc:
        errors += 1
        print(f"[mareas] ERROR al obtener datos de CPSM: {exc}", file=sys.stderr)

    try:
        alerts = fetch_alerts(session)
        print(f"[alertas] Avisos/alertas detectados: {len(alerts)}")
    except Exception as exc:
        errors += 1
        print(f"[alertas] ERROR al obtener datos de ACTV/AVM: {exc}", file=sys.stderr)

    if args.dry_run:
        print("\n--- DRY RUN: muestra de mareas (máx. 3) ---")
        for row in tides[:3]:
            print(" ", row)
        print("\n--- DRY RUN: muestra de alertas (máx. 5) ---")
        for row in alerts[:5]:
            print(" ", row)
        return 0 if errors < 2 else 1

    if tides:
        try:
            upsert_tides(session, supabase_url, service_key, tides)
            print(f"[supabase] mareas_tiempo_real actualizada ({len(tides)} estaciones).")
        except Exception as exc:
            errors += 1
            print(f"[supabase] ERROR en mareas_tiempo_real: {exc}", file=sys.stderr)

    if alerts:
        try:
            written = upsert_alerts(session, supabase_url, service_key, alerts)
            print(f"[supabase] alertas_sciopero sincronizada ({written} filas enviadas).")
        except Exception as exc:
            errors += 1
            print(f"[supabase] ERROR en alertas_sciopero: {exc}", file=sys.stderr)

    return 0 if errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
