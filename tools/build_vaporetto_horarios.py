"""Genera `web/data/vaporetto_horarios.json` a partir del GTFS de ACTV en `C:\\MiaVenice\\vaporeto\\`.
Agrupa salidas por `stop_id`, tipo de día (`wk` lun-vie, `sa` sab, `su` dom), línea y destino (`headsign`),
en minutos desde medianoche para mantener un JSON muy ligero.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
GTFS_DIR = ROOT_DIR / "vaporeto"
OUT_PATH = ROOT_DIR / "web" / "data" / "vaporetto_horarios.json"


def parse_hhmm_to_min(raw: str) -> int | None:
    parts = (raw or "").strip().split(":")
    if len(parts) < 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
        return h * 60 + m
    except ValueError:
        return None


def main() -> None:
    # 1. Routes: route_id -> route_short_name
    routes: dict[str, str] = {}
    with open(GTFS_DIR / "routes.txt", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            routes[row["route_id"]] = (row.get("route_short_name") or row["route_id"]).strip()

    # 2. Calendar: service_id -> set of buckets ('wk', 'sa', 'su')
    svc_buckets: dict[str, set[str]] = defaultdict(set)
    with open(GTFS_DIR / "calendar.txt", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            sid = row["service_id"]
            if any(row.get(d) == "1" for d in ("monday", "tuesday", "wednesday", "thursday", "friday")):
                svc_buckets[sid].add("wk")
            if row.get("saturday") == "1":
                svc_buckets[sid].add("sa")
            if row.get("sunday") == "1":
                svc_buckets[sid].add("su")

    # 3. Trips: trip_id -> (short_name, headsign, buckets)
    trips: dict[str, tuple[str, str, set[str]]] = {}
    with open(GTFS_DIR / "trips.txt", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            tid = row["trip_id"]
            rid = row["route_id"]
            sid = row["service_id"]
            short = routes.get(rid, rid)
            head = (row.get("trip_headsign") or "").strip()
            buckets = svc_buckets.get(sid, {"wk", "sa", "su"})
            trips[tid] = (short, head, buckets)

    # 4. Stop times -> stop_id -> bucket -> (line, headsign) -> set(minutes)
    acc: dict[str, dict[str, dict[tuple[str, str], set[int]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(set))
    )

    with open(GTFS_DIR / "stop_times.txt", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if (row.get("pickup_type") or "").strip() == "1":
                continue
            tid = row["trip_id"]
            t_info = trips.get(tid)
            if not t_info:
                continue
            stop_id = (row.get("stop_id") or "").strip()
            dep_min = parse_hhmm_to_min(row.get("departure_time") or row.get("arrival_time") or "")
            if not stop_id or dep_min is None:
                continue
            short, trip_head, buckets = t_info
            head = (row.get("stop_headsign") or "").strip() or trip_head
            for b in buckets:
                acc[stop_id][b][(short, head)].add(dep_min)

    stops_out: dict[str, dict[str, list]] = {}
    for stop_id, b_map in acc.items():
        stops_out[stop_id] = {}
        for b in ("wk", "sa", "su"):
            entries = []
            for (line, head), mins in sorted(b_map.get(b, {}).items(), key=lambda kv: (kv[0][0], kv[0][1])):
                entries.append([line, head, sorted(mins)])
            if entries:
                stops_out[stop_id][b] = entries

    payload = {
        "fuente": "ACTV GTFS (feed_info 20261120-20261223)",
        "stops": stops_out,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Generado {OUT_PATH} | paradas={len(stops_out)} | tamaño={round(OUT_PATH.stat().st_size/1024, 1)} KB")


if __name__ == "__main__":
    main()
