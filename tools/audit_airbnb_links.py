import argparse
import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SB_URL = os.environ.get("SUPABASE_URL", "https://mknzipucvymxccboxabt.supabase.co").rstrip("/")
SB_READ_KEY = os.environ.get(
    "SUPABASE_SERVICE_ROLE_KEY",
    "sb_publishable_FVBG3CIDPOXX-uZ8D_mpBQ_NMQD5juW",
)
OUT_JSON = ROOT_DIR / "Documentos" / "airbnb_links_audit.json"
OUT_SQL = ROOT_DIR / "database" / "clean_airbnb_410.sql"


def fetch_airbnb_rows():
    rows = []
    offset = 0
    while True:
        url = (
            f"{SB_URL}/rest/v1/lugares"
            f"?select=id,nombre,enlace_reserva&capa=eq.alojamiento"
            f"&enlace_reserva=ilike.*airbnb.com/rooms/*&order=id.asc&limit=1000&offset={offset}"
        )
        req = urllib.request.Request(
            url,
            headers={"apikey": SB_READ_KEY, "Authorization": f"Bearer {SB_READ_KEY}"},
        )
        batch = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
        if not batch:
            break
        rows.extend(batch)
        offset += 1000
    return rows


def check_one(row):
    url = row["enlace_reserva"]
    for method in ("HEAD", "GET"):
        for attempt in range(2):
            try:
                req = urllib.request.Request(
                    url,
                    method=method,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    return row["id"], resp.status
            except urllib.error.HTTPError as e:
                if e.code == 405 and method == "HEAD":
                    break
                if e.code == 429 and attempt == 0:
                    time.sleep(1.5)
                    continue
                return row["id"], e.code
            except Exception as e:
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                return row["id"], f"ERR:{type(e).__name__}"
    return row["id"], "ERR:UNKNOWN"


def apply_cleanup_to_supabase(broken_ids):
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not service_key:
        print("SUPABASE_SERVICE_ROLE_KEY no configurada; omitiendo PATCH en Supabase.")
        return 0

    updated = 0
    for i in range(0, len(broken_ids), 200):
        chunk = broken_ids[i : i + 200]
        id_list = ",".join(str(x) for x in chunk)
        url = f"{SB_URL}/rest/v1/lugares?id=in.({id_list})"
        body = json.dumps({"enlace_reserva": None}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            method="PATCH",
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            if resp.status in (200, 204):
                updated += len(chunk)
    return updated


def main():
    parser = argparse.ArgumentParser(description="Audita enlaces Airbnb de alojamientos en Supabase.")
    parser.add_argument("--apply", action="store_true", help="Limpia en Supabase los IDs con HTTP 404/410.")
    parser.add_argument("--force", action="store_true", help="Aplica incluso si hay muchos 404/410.")
    args = parser.parse_args()

    t0 = time.time()
    rows = fetch_airbnb_rows()
    print(f"Total Airbnb URLs a comprobar: {len(rows)}", flush=True)

    counts = Counter()
    broken_ids = []
    sample_broken = []

    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(check_one, r): r for r in rows}
        done = 0
        for fut in as_completed(futures):
            row = futures[fut]
            rid, status = fut.result()
            counts[str(status)] += 1
            if status in (404, 410):
                broken_ids.append(rid)
                if len(sample_broken) < 20:
                    sample_broken.append(
                        {"id": rid, "nombre": row["nombre"], "url": row["enlace_reserva"], "status": status}
                    )
            done += 1
            if done % 1000 == 0:
                print(
                    f"Progreso: {done}/{len(rows)} ({round(time.time() - t0, 1)}s) -> {dict(counts)}",
                    flush=True,
                )

    broken_ids.sort()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(
            {
                "total_checked": len(rows),
                "elapsed_sec": round(time.time() - t0, 1),
                "counts": dict(counts),
                "broken_count": len(broken_ids),
                "broken_ids": broken_ids,
                "sample_broken": sample_broken,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    sql_lines = [
        "-- Limpieza de enlaces de Airbnb rotos (HTTP 404 / 410) en public.lugares",
        f"-- Total comprobados: {len(rows)} | Rotos (404/410): {len(broken_ids)}",
        "BEGIN;",
        "",
    ]
    for i in range(0, len(broken_ids), 500):
        chunk = ",".join(str(x) for x in broken_ids[i : i + 500])
        sql_lines.append(f"UPDATE public.lugares SET enlace_reserva = NULL WHERE id IN ({chunk});")
    sql_lines.extend(["", "COMMIT;", ""])
    OUT_SQL.parent.mkdir(parents=True, exist_ok=True)
    OUT_SQL.write_text("\n".join(sql_lines), encoding="utf-8")

    print(f"COMPLETADO en {round(time.time() - t0, 1)}s | Counts: {dict(counts)} | Rotos: {len(broken_ids)}")

    if args.apply and broken_ids:
        if len(broken_ids) > 500 and not args.force:
            print("ABORTADO --apply por seguridad: >500 enlaces 404/410 detectados (usa --force si es intencional).")
            return
        updated = apply_cleanup_to_supabase(broken_ids)
        print(f"Supabase actualizado: {updated} enlaces rotos limpiados.")


if __name__ == "__main__":
    main()
