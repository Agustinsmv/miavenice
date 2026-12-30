"""
Exporta `web/data/vaporetto_shapes.json` y `web/data/vaporetto_neighbors.json`
a partir del GTFS crudo en `C:\\MiaVenice\\vaporeto\\`.

Mejoras respecto a la exportación inicial:
1. Shapes: exporta todos los `shape_id` distintos usados por cada `route_id`
   en `trips.txt` (en lugar de quedarse solo con 1 por `direction_id`).
2. Neighbors: elige el `prev_id` no nulo más frecuente y el `next_id` no nulo
   más frecuente de cada parada dentro de la ruta, evitando marcar como
   terminales (`null`) paradas que sí tienen viajes continuos.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


GTFS_DIR = Path(r"C:\MiaVenice\vaporeto")
OUT_SHAPES = Path(r"C:\MiaVenice\web\data\vaporetto_shapes.json")
OUT_NEIGHBORS = Path(r"C:\MiaVenice\web\data\vaporetto_neighbors.json")


def export_vaporetto_gtfs() -> None:
    with (GTFS_DIR / "routes.txt").open("r", encoding="utf-8-sig", newline="") as f:
        routes = list(csv.DictReader(f))

    stops_map: dict[str, str] = {}
    with (GTFS_DIR / "stops.txt").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            sid = (row.get("stop_id") or "").strip()
            sname = (row.get("stop_name") or "").strip()
            if sid:
                stops_map[sid] = sname

    trip_to_route: dict[str, str] = {}
    route_shape_counts: dict[str, Counter[str]] = defaultdict(Counter)
    shape_direction: dict[str, str] = {}

    with (GTFS_DIR / "trips.txt").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            tid = (row.get("trip_id") or "").strip()
            rid = (row.get("route_id") or "").strip()
            sid = (row.get("shape_id") or "").strip()
            did = (row.get("direction_id") or "").strip()
            if tid and rid:
                trip_to_route[tid] = rid
            if rid and sid:
                route_shape_counts[rid][sid] += 1
                if sid not in shape_direction:
                    shape_direction[sid] = did

    shapes_coords: dict[str, list[tuple[int, float, float]]] = defaultdict(list)
    with (GTFS_DIR / "shapes.txt").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            sid = (row.get("shape_id") or "").strip()
            seq_raw = (row.get("shape_pt_sequence") or "").strip()
            lat_raw = (row.get("shape_pt_lat") or "").strip()
            lon_raw = (row.get("shape_pt_lon") or "").strip()
            if sid and seq_raw.isdigit() and lat_raw and lon_raw:
                shapes_coords[sid].append(
                    (int(seq_raw), round(float(lat_raw), 6), round(float(lon_raw), 6))
                )

    shapes_out: dict[str, list[dict[str, object]]] = {}
    for route in routes:
        rid = (route.get("route_id") or "").strip()
        if not rid:
            continue
        entries = []
        for shape_id, _cnt in route_shape_counts.get(rid, Counter()).most_common():
            pts = shapes_coords.get(shape_id)
            if not pts:
                continue
            pts_sorted = sorted(pts, key=lambda x: x[0])
            entries.append(
                {
                    "direction": shape_direction.get(shape_id, ""),
                    "shape_id": shape_id,
                    "coords": [[lat, lon] for _, lat, lon in pts_sorted],
                }
            )
        shapes_out[rid] = entries

    trip_stops: dict[str, list[tuple[int, str]]] = defaultdict(list)
    with (GTFS_DIR / "stop_times.txt").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            tid = (row.get("trip_id") or "").strip()
            sid = (row.get("stop_id") or "").strip()
            seq_raw = (row.get("stop_sequence") or "").strip()
            if tid in trip_to_route and sid and seq_raw.isdigit():
                trip_stops[tid].append((int(seq_raw), sid))

    prev_counts: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    next_counts: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    route_stops_seen: dict[str, set[str]] = defaultdict(set)

    for tid, seq_list in trip_stops.items():
        rid = trip_to_route[tid]
        seq_list.sort(key=lambda x: x[0])
        sids = [s for _, s in seq_list]
        for i, sid in enumerate(sids):
            route_stops_seen[rid].add(sid)
            if i > 0:
                prev_counts[rid][sid][sids[i - 1]] += 1
            if i + 1 < len(sids):
                next_counts[rid][sid][sids[i + 1]] += 1

    neighbors_out: dict[str, dict[str, dict[str, object]]] = {}
    for rid in sorted(route_stops_seen):
        neighbors_out[rid] = {}
        for sid in sorted(route_stops_seen[rid]):
            best_prev = (
                prev_counts[rid][sid].most_common(1)[0][0]
                if prev_counts[rid][sid]
                else None
            )
            best_next = (
                next_counts[rid][sid].most_common(1)[0][0]
                if next_counts[rid][sid]
                else None
            )
            neighbors_out[rid][sid] = {
                "stop_name": stops_map.get(sid, sid),
                "prev_id": best_prev,
                "prev_name": stops_map.get(best_prev, best_prev) if best_prev else None,
                "next_id": best_next,
                "next_name": stops_map.get(best_next, best_next) if best_next else None,
            }

    OUT_SHAPES.parent.mkdir(parents=True, exist_ok=True)
    OUT_SHAPES.write_text(
        json.dumps(shapes_out, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    OUT_NEIGHBORS.write_text(
        json.dumps(neighbors_out, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    total_shapes = sum(len(v) for v in shapes_out.values())
    null_prev = sum(
        1 for sdict in neighbors_out.values() for v in sdict.values() if v["prev_id"] is None
    )
    null_next = sum(
        1 for sdict in neighbors_out.values() for v in sdict.values() if v["next_id"] is None
    )
    print(f"Exportadas rutas shapes: {len(shapes_out)}, total polilineas: {total_shapes} ({OUT_SHAPES.stat().st_size} bytes)")
    print(f"Exportadas rutas neighbors: {len(neighbors_out)}, null_prev: {null_prev}, null_next: {null_next} ({OUT_NEIGHBORS.stat().st_size} bytes)")


if __name__ == "__main__":
    export_vaporetto_gtfs()
