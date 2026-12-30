"""
Exporta desde el GTFS crudo en `C:\\MiaVenice\\vaporeto\\`:
1. `web/data/vaporetto_shapes.json` (todos los shape_id por route_id)
2. `web/data/vaporetto_neighbors.json` (vecinos prev/next no nulos más frecuentes)
3. `web/data/vaporetto_corridors.json` (subpolilíneas exactas por route_id -> stop_id)
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


GTFS_DIR = Path(r"C:\MiaVenice\vaporeto")
WEB_DATA_DIR = Path(r"C:\MiaVenice\web\data")
OUT_SHAPES = WEB_DATA_DIR / "vaporetto_shapes.json"
OUT_NEIGHBORS = WEB_DATA_DIR / "vaporetto_neighbors.json"
OUT_CORRIDORS = WEB_DATA_DIR / "vaporetto_corridors.json"

MAX_STOP_TO_SHAPE_METERS = 250.0


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def polyline_length_meters(pts: list[list[float]]) -> float:
    total = 0.0
    for i in range(1, len(pts)):
        total += haversine_meters(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1])
    return total


def extract_subpolyline(
    shape_pts: list[list[float]],
    a_coord: tuple[float, float],
    b_coord: tuple[float, float],
) -> tuple[list[list[float]] | None, str | None]:
    """
    Proyecta A y B sobre `shape_pts` buscando el par (i <= j) que minimiza
    dist(A, shape[i]) + dist(B, shape[j]) dentro del umbral máximo.
    """
    if len(shape_pts) < 2:
        return None, "shape_too_short"

    dists_a = [haversine_meters(a_coord[0], a_coord[1], p[0], p[1]) for p in shape_pts]
    dists_b = [haversine_meters(b_coord[0], b_coord[1], p[0], p[1]) for p in shape_pts]

    best_score = float("inf")
    best_pair = None
    # Mantenemos i <= j con un pequeño margen de ruido GPS si ya están muy cerca
    min_b_suffix_val = [0.0] * len(shape_pts)
    min_b_suffix_idx = [0] * len(shape_pts)
    cur_val = float("inf")
    cur_idx = len(shape_pts) - 1
    for j in range(len(shape_pts) - 1, -1, -1):
        if dists_b[j] < cur_val:
            cur_val = dists_b[j]
            cur_idx = j
        min_b_suffix_val[j] = cur_val
        min_b_suffix_idx[j] = cur_idx

    for i in range(len(shape_pts)):
        if dists_a[i] > MAX_STOP_TO_SHAPE_METERS:
            continue
        j = min_b_suffix_idx[i]
        if min_b_suffix_val[i] > MAX_STOP_TO_SHAPE_METERS:
            continue
        score = dists_a[i] + min_b_suffix_val[i]
        if score < best_score:
            best_score = score
            best_pair = (i, j)

    if best_pair is None:
        min_a = min(dists_a)
        min_b = min(dists_b)
        return None, f"stop_to_shape_exceeded (min_a={min_a:.1f}m, min_b={min_b:.1f}m)"

    i, j = best_pair
    sub = shape_pts[i : j + 1]
    if len(sub) < 2:
        sub = [[a_coord[0], a_coord[1]], [b_coord[0], b_coord[1]]]

    direct_m = haversine_meters(a_coord[0], a_coord[1], b_coord[0], b_coord[1])
    seg_m = polyline_length_meters(sub)
    if direct_m > 0 and seg_m > max(3500.0, direct_m * 6.0):
        return None, f"anomalous_jump (seg={seg_m:.0f}m vs direct={direct_m:.0f}m)"

    return sub, None


def export_vaporetto_gtfs() -> None:
    with (GTFS_DIR / "routes.txt").open("r", encoding="utf-8-sig", newline="") as f:
        routes = list(csv.DictReader(f))

    stops_map: dict[str, str] = {}
    stops_coords: dict[str, tuple[float, float]] = {}
    with (GTFS_DIR / "stops.txt").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            sid = (row.get("stop_id") or "").strip()
            sname = (row.get("stop_name") or "").strip()
            lat_s = (row.get("stop_lat") or "").strip()
            lon_s = (row.get("stop_lon") or "").strip()
            if sid:
                stops_map[sid] = sname
                if lat_s and lon_s:
                    stops_coords[sid] = (float(lat_s), float(lon_s))

    trip_to_route: dict[str, str] = {}
    trip_to_shape: dict[str, str] = {}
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
            if tid and sid:
                trip_to_shape[tid] = sid
            if rid and sid:
                route_shape_counts[rid][sid] += 1
                if sid not in shape_direction:
                    shape_direction[sid] = did

    shapes_coords: dict[str, list[list[float]]] = {}
    raw_shapes: dict[str, list[tuple[int, float, float]]] = defaultdict(list)
    with (GTFS_DIR / "shapes.txt").open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            sid = (row.get("shape_id") or "").strip()
            seq_raw = (row.get("shape_pt_sequence") or "").strip()
            lat_raw = (row.get("shape_pt_lat") or "").strip()
            lon_raw = (row.get("shape_pt_lon") or "").strip()
            if sid and seq_raw.isdigit() and lat_raw and lon_raw:
                raw_shapes[sid].append(
                    (int(seq_raw), round(float(lat_raw), 6), round(float(lon_raw), 6))
                )

    for sid, pts in raw_shapes.items():
        pts.sort(key=lambda x: x[0])
        shapes_coords[sid] = [[lat, lon] for _, lat, lon in pts]

    shapes_out: dict[str, list[dict[str, object]]] = {}
    routes_without_shape: list[str] = []
    for route in routes:
        rid = (route.get("route_id") or "").strip()
        if not rid:
            continue
        entries = []
        for shape_id, _cnt in route_shape_counts.get(rid, Counter()).most_common():
            coords = shapes_coords.get(shape_id)
            if not coords:
                continue
            entries.append(
                {
                    "direction": shape_direction.get(shape_id, ""),
                    "shape_id": shape_id,
                    "coords": coords,
                }
            )
        shapes_out[rid] = entries
        if not entries:
            routes_without_shape.append(rid)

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
    pair_shape_counts: dict[str, dict[tuple[str, str], Counter[str]]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    route_stops_seen: dict[str, set[str]] = defaultdict(set)

    for tid, seq_list in trip_stops.items():
        rid = trip_to_route[tid]
        shape_id = trip_to_shape.get(tid)
        seq_list.sort(key=lambda x: x[0])
        sids = [s for _, s in seq_list]
        for i, sid in enumerate(sids):
            route_stops_seen[rid].add(sid)
            if i > 0:
                p_id = sids[i - 1]
                prev_counts[rid][sid][p_id] += 1
                if shape_id:
                    pair_shape_counts[rid][(p_id, sid)][shape_id] += 1
            if i + 1 < len(sids):
                n_id = sids[i + 1]
                next_counts[rid][sid][n_id] += 1
                if shape_id:
                    pair_shape_counts[rid][(sid, n_id)][shape_id] += 1

    neighbors_out: dict[str, dict[str, dict[str, object]]] = {}
    corridors_out: dict[str, dict[str, dict[str, object]]] = {}
    total_segments = 0
    rejected_segments: list[tuple[str, str, str, str, str]] = []

    for rid in sorted(route_stops_seen):
        neighbors_out[rid] = {}
        corridors_out[rid] = {}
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

            segments: list[list[list[float]]] = []
            for a_id, b_id in ((best_prev, sid), (sid, best_next)):
                if not a_id or not b_id:
                    continue
                if a_id not in stops_coords or b_id not in stops_coords:
                    rejected_segments.append((rid, sid, a_id, b_id, "missing_stop_coords"))
                    continue
                shape_counter = pair_shape_counts[rid].get((a_id, b_id))
                if not shape_counter:
                    if rid not in routes_without_shape:
                        rejected_segments.append((rid, sid, a_id, b_id, "no_shape_for_pair"))
                    continue

                extracted = None
                last_reason = "unknown"
                for cand_shape_id, _cnt in shape_counter.most_common():
                    pts = shapes_coords.get(cand_shape_id)
                    if not pts:
                        last_reason = "shape_not_in_shapes_txt"
                        continue
                    sub, err = extract_subpolyline(pts, stops_coords[a_id], stops_coords[b_id])
                    if sub is not None:
                        extracted = sub
                        break
                    last_reason = err or "extract_failed"

                if extracted is not None:
                    segments.append(extracted)
                    total_segments += 1
                else:
                    rejected_segments.append((rid, sid, a_id, b_id, last_reason))

            corridors_out[rid][sid] = {
                "prev": best_prev,
                "next": best_next,
                "segments": segments,
            }

    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_SHAPES.write_text(
        json.dumps(shapes_out, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    OUT_NEIGHBORS.write_text(
        json.dumps(neighbors_out, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    OUT_CORRIDORS.write_text(
        json.dumps(corridors_out, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    print("=== AUDITORIA DE EXPORTACION VAPORETTO ===")
    print(f"Rutas sin shape: {routes_without_shape}")
    print(f"Segmentos de corredor validos exportados: {total_segments}")
    print(f"Tramos rechazados: {len(rejected_segments)}")
    for item in rejected_segments[:15]:
        print(f"  REJECTED {item[0]} stop={item[1]} ({item[2]} -> {item[3]}): {item[4]}")
    r52 = corridors_out.get("5.2_UN", {}).get("5038")
    print(
        f"Reporte 5.2_UN en 5038 (Rialto D): prev={r52['prev']}, next={r52['next']}, "
        f"segments={len(r52['segments'])}, pts={[len(s) for s in r52['segments']]}"
    )


if __name__ == "__main__":
    export_vaporetto_gtfs()
