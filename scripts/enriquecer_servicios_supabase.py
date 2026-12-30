"""
Enriquece `C:\\MiaVenice\\web\\data\\servicios_venecia.json` en modo lectura desde Supabase
(`banos_veritas`, `puentes_accesibles`, `traghetti`), sin modificar tablas remotas ni CSV.
Idempotente: reejecutarlo actualiza sin duplicar registros.
"""

from __future__ import annotations

from collections import Counter
import json
import math
import os
from pathlib import Path
import re
from typing import Any

import requests


ROOT_DIR = Path(r"C:\MiaVenice")
ENV_PATH = ROOT_DIR / "scripts" / ".env"
SERVICIOS_JSON = ROOT_DIR / "web" / "data" / "servicios_venecia.json"


def load_env_file(env_path: Path) -> None:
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


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def detect_zone(sestiere: str, lat: float, lon: float) -> str:
    loc = sestiere.lower()
    if any(k in loc for k in ("mestre", "marghera", "chioggia", "favaro", "zelarino")):
        return "tierra_firme"
    if any(k in loc for k in ("san marco", "san polo", "santa croce", "dorsoduro", "cannaregio", "castello", "giudecca")):
        return "centro_historico"
    if 45.418 <= lat <= 45.450 and 12.300 <= lon <= 12.370:
        return "centro_historico"
    if "venezia-murano-burano" not in loc and any(
        k in loc for k in ("murano", "burano", "torcello", "lido", "pellestrina")
    ):
        return "islas"
    if lon >= 12.300 and 45.20 <= lat <= 45.51:
        return "islas"
    return "tierra_firme"


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name or "").lower())


def fetch_table(session: requests.Session, base_url: str, key: str, table: str, select_cols: str) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/rest/v1/{table}?select={select_cols}"
    resp = session.get(
        url,
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, list) else []


def next_srv_id(records: list[dict[str, Any]]) -> int:
    max_num = 0
    for rec in records:
        m = re.match(r"srv-(\d+)$", str(rec.get("id") or ""))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def clean_meta(raw_meta: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in raw_meta.items() if v not in (None, "", [])}


def main() -> None:
    load_env_file(ENV_PATH)
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key or service_key.startswith(("REEMPLAZAR_", "PEGA_AQUI_")):
        raise RuntimeError("Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY reales en scripts/.env")

    if not SERVICIOS_JSON.is_file():
        raise FileNotFoundError(f"No existe {SERVICIOS_JSON}")

    services: list[dict[str, Any]] = json.loads(SERVICIOS_JSON.read_text(encoding="utf-8"))
    before_counts = Counter(s.get("categoria") for s in services)

    session = requests.Session()
    banos_veritas = fetch_table(
        session,
        supabase_url,
        service_key,
        "banos_veritas",
        "nombre,sestiere_oficial,latitud,longitud,tarifa_eur,horario_referencia,accesible_pmr,notas",
    )
    puentes_acc = fetch_table(
        session,
        supabase_url,
        service_key,
        "puentes_accesibles",
        "nombre,sestiere_oficial,latitud,longitud,tipo_accesibilidad,notas",
    )
    traghetti = fetch_table(
        session,
        supabase_url,
        service_key,
        "traghetti",
        "nombre,sestiere_oficial,latitud,longitud,tarifa_visitante_eur,tarifa_noialtri_eur,horario_referencia,notas_marea",
    )

    seq_id = next_srv_id(services)
    banos_enriched = 0
    banos_added = 0

    for row in banos_veritas:
        lat = float(row["latitud"])
        lon = float(row["longitud"])
        nombre = str(row.get("nombre") or "").strip()
        sestiere = str(row.get("sestiere_oficial") or "").strip()
        horario = str(row.get("horario_referencia") or "").strip() or None
        meta = clean_meta(
            {
                "tarifa_eur": row.get("tarifa_eur"),
                "accesible_pmr": row.get("accesible_pmr"),
                "notas": str(row.get("notas") or "").strip() or None,
            }
        )

        best_orig = None
        best_orig_dist = 70.01
        best_self = None
        best_self_dist = 15.01

        for rec in services:
            if rec.get("categoria") != "banos":
                continue
            d = haversine_meters(lat, lon, float(rec["lat"]), float(rec["lon"]))
            if rec.get("fuente") == "Supabase banos_veritas":
                if d <= 15.0 and d < best_self_dist:
                    best_self_dist = d
                    best_self = rec
            else:
                if d <= 70.0 and d < best_orig_dist:
                    best_orig_dist = d
                    best_orig = rec

        target = best_orig or best_self
        if best_orig is not None and best_self is not None and best_self is not best_orig:
            services.remove(best_self)

        if target is not None:
            target["nombre"] = nombre or target["nombre"]
            if not target.get("direccion") or target.get("direccion") == "Venecia" or str(target.get("direccion")).isdigit():
                if sestiere:
                    target["direccion"] = sestiere
            if horario:
                target["horario_nota"] = horario
            target["fuente"] = "Supabase banos_veritas"
            target["verified"] = True
            target["audit_flags"] = [
                f
                for f in (target.get("audit_flags") or [])
                if f not in {"generic_name", "missing_source", "missing_address", "numeric_only_address"}
            ]
            target["meta"] = meta
            banos_enriched += 1
        else:
            services.append(
                {
                    "id": f"srv-{seq_id:04d}",
                    "nombre": nombre or "Baño Veritas",
                    "categoria": "banos",
                    "subtipo": "toilets",
                    "zona": detect_zone(sestiere, lat, lon),
                    "lat": round(lat, 6),
                    "lon": round(lon, 6),
                    "direccion": sestiere or None,
                    "horario_nota": horario,
                    "fuente": "Supabase banos_veritas",
                    "verified": True,
                    "audit_flags": [],
                    "meta": meta,
                }
            )
            seq_id += 1
            banos_added += 1

    def upsert_extra_category(
        rows: list[dict[str, Any]],
        categoria: str,
        subtipo: str,
        fuente_label: str,
        meta_builder: Any,
        horario_field: str | None = None,
    ) -> tuple[int, int]:
        nonlocal seq_id
        updated = 0
        added = 0
        for row in rows:
            lat = float(row["latitud"])
            lon = float(row["longitud"])
            nombre = str(row.get("nombre") or "").strip()
            sestiere = str(row.get("sestiere_oficial") or "").strip()
            horario = str(row.get(horario_field) or "").strip() or None if horario_field else None
            meta = clean_meta(meta_builder(row))
            norm = normalize_name(nombre)

            existing = None
            for rec in services:
                if rec.get("categoria") != categoria:
                    continue
                d = haversine_meters(lat, lon, float(rec["lat"]), float(rec["lon"]))
                if d <= 35.0 and (normalize_name(rec.get("nombre", "")) == norm or d <= 15.0):
                    existing = rec
                    break

            if existing is not None:
                existing["nombre"] = nombre or existing["nombre"]
                existing["zona"] = detect_zone(sestiere, lat, lon)
                existing["direccion"] = sestiere or existing.get("direccion")
                if horario:
                    existing["horario_nota"] = horario
                existing["fuente"] = fuente_label
                existing["verified"] = True
                existing["audit_flags"] = []
                existing["meta"] = meta
                updated += 1
            else:
                services.append(
                    {
                        "id": f"srv-{seq_id:04d}",
                        "nombre": nombre,
                        "categoria": categoria,
                        "subtipo": subtipo,
                        "zona": detect_zone(sestiere, lat, lon),
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "direccion": sestiere or None,
                        "horario_nota": horario,
                        "fuente": fuente_label,
                        "verified": True,
                        "audit_flags": [],
                        "meta": meta,
                    }
                )
                seq_id += 1
                added += 1
        return updated, added

    p_upd, p_add = upsert_extra_category(
        puentes_acc,
        "puentes_accesibles",
        "bridge_accessible",
        "Supabase puentes_accesibles",
        lambda r: {
            "tipo_accesibilidad": str(r.get("tipo_accesibilidad") or "").strip() or None,
            "notas": str(r.get("notas") or "").strip() or None,
        },
    )
    t_upd, t_add = upsert_extra_category(
        traghetti,
        "traghetti",
        "traghetto",
        "Supabase traghetti",
        lambda r: {
            "tarifa_visitante_eur": r.get("tarifa_visitante_eur"),
            "tarifa_noialtri_eur": r.get("tarifa_noialtri_eur"),
            "notas_marea": str(r.get("notas_marea") or "").strip() or None,
        },
        horario_field="horario_referencia",
    )

    SERVICIOS_JSON.write_text(
        json.dumps(services, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    after_counts = Counter(s.get("categoria") for s in services)
    print(f"banos_veritas -> enriquecidos: {banos_enriched}, nuevos añadidos: {banos_added}")
    print(f"puentes_accesibles -> actualizados: {p_upd}, añadidos: {p_add}")
    print(f"traghetti -> actualizados: {t_upd}, añadidos: {t_add}")
    print(f"\nTotal servicios: {sum(before_counts.values())} -> {sum(after_counts.values())}")
    print("=== RESUMEN ANTES / DESPUES ===")
    for cat in sorted(set(before_counts) | set(after_counts)):
        print(f"  {cat:20s}: {before_counts[cat]:3d} -> {after_counts[cat]:3d}")


if __name__ == "__main__":
    main()
