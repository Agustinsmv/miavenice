"""Dry-run: descarga la red peatonal de Venecia centro histórico (+ Giudecca/Tronchetto)
desde OpenStreetMap (Overpass), construye un grafo compacto para A* en el navegador,
mide su tamaño y prueba dos rutas reales con conteo de distancia y puentes.
"""

from __future__ import annotations

import heapq
import json
import math
from pathlib import Path

import requests

OUT_JSON = Path(r"C:\MiaVenice\Documentos\venice_walk_graph_dryrun.json")
HEADERS = {"User-Agent": "MiaVeniceBot/1.0 (https://miavenice.local; admin@miavenice.local)"}
BBOX = "45.420,12.300,45.450,12.368"


def dist_m(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = math.radians(la2 - la1), math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def fetch_walk_osm() -> dict:
    q = f"""
    [out:json][timeout:60];
    (
      way["highway"~"^(footway|pedestrian|steps|path|living_street|residential|service|unclassified|cycleway)$"]["access"!~"^(private|no)$"]({BBOX});
    );
    out body;
    >;
    out skel qt;
    """
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, headers=HEADERS, timeout=75)
    r.raise_for_status()
    return r.json()


def build_graph(osm: dict) -> dict:
    raw_nodes: dict[int, tuple[float, float]] = {}
    ways: list[dict] = []
    for el in osm.get("elements", []):
        if el["type"] == "node":
            raw_nodes[el["id"]] = (round(float(el["lat"]), 6), round(float(el["lon"]), 6))
        elif el["type"] == "way":
            ways.append(el)

    node_id_to_idx: dict[int, int] = {}
    nodes: list[list[float]] = []
    adj: list[list[list]] = []

    def get_idx(nid: int) -> int | None:
        if nid not in raw_nodes:
            return None
        if nid not in node_id_to_idx:
            node_id_to_idx[nid] = len(nodes)
            la, lo = raw_nodes[nid]
            nodes.append([la, lo])
            adj.append([])
        return node_id_to_idx[nid]

    edge_count = 0
    bridge_edges = 0
    seen_pairs: set[tuple[int, int]] = set()

    for w in ways:
        tags = w.get("tags") or {}
        if tags.get("foot") in ("no", "private"):
            continue
        hw = tags.get("highway", "")
        is_bridge = 1 if tags.get("bridge") in ("yes", "viaduct", "footbridge", "arch") else 0
        is_steps = 1 if (hw == "steps" and tags.get("ramp") != "yes" and tags.get("ramp:wheelchair") != "yes") else 0
        oneway_foot = tags.get("oneway:foot") == "yes"

        nds = w.get("nodes") or []
        for i in range(len(nds) - 1):
            u = get_idx(nds[i])
            v = get_idx(nds[i + 1])
            if u is None or v is None or u == v:
                continue
            d = round(dist_m(nodes[u][0], nodes[u][1], nodes[v][0], nodes[v][1]), 1)
            if d <= 0:
                d = 0.5
            if (u, v) not in seen_pairs:
                adj[u].append([v, d, is_bridge, is_steps])
                seen_pairs.add((u, v))
                edge_count += 1
                if is_bridge:
                    bridge_edges += 1
            if not oneway_foot and (v, u) not in seen_pairs:
                adj[v].append([u, d, is_bridge, is_steps])
                seen_pairs.add((v, u))
                edge_count += 1

    return {"nodes": nodes, "adj": adj, "edge_count": edge_count, "bridge_edges": bridge_edges}


def nearest_node(nodes: list[list[float]], lat: float, lon: float) -> tuple[int, float]:
    best_i = -1
    best_d = 999999.0
    for i, (la, lo) in enumerate(nodes):
        d = dist_m(lat, lon, la, lo)
        if d < best_d:
            best_d = d
            best_i = i
    return best_i, best_d


def astar(nodes: list[list[float]], adj: list[list[list]], start: int, goal: int) -> dict | None:
    gla, glo = nodes[goal]
    pq: list[tuple[float, float, int]] = [(dist_m(nodes[start][0], nodes[start][1], gla, glo), 0.0, start)]
    best_g: dict[int, float] = {start: 0.0}
    parent: dict[int, tuple[int, int]] = {}  # node -> (prev_node, is_bridge)

    while pq:
        _, g, u = heapq.heappop(pq)
        if u == goal:
            path = []
            bridges = 0
            in_bridge = False
            cur = goal
            while cur != start:
                p, br = parent[cur]
                path.append(cur)
                if br and not in_bridge:
                    bridges += 1
                    in_bridge = True
                elif not br:
                    in_bridge = False
                cur = p
            path.append(start)
            path.reverse()
            return {"dist_m": round(g, 1), "nodes": len(path), "bridges": bridges}
        if g > best_g.get(u, 1e18):
            continue
        for v, d, br, _ in adj[u]:
            ng = g + d
            if ng < best_g.get(v, 1e18):
                best_g[v] = ng
                parent[v] = (u, br)
                h = dist_m(nodes[v][0], nodes[v][1], gla, glo)
                heapq.heappush(pq, (ng + h, ng, v))
    return None


def main() -> None:
    osm = fetch_walk_osm()
    g = build_graph(osm)
    payload = {"nodes": g["nodes"], "adj": g["adj"]}
    OUT_JSON.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    size_mb = OUT_JSON.stat().st_size / (1024 * 1024)
    print(f"Nodos: {len(g['nodes'])} | Aristas dirigidas: {g['edge_count']} | Tramos puente: {g['bridge_edges']}")
    print(f"Tamano JSON sin comprimir: {size_mb:.2f} MB ({OUT_JSON})")

    # Pruebas A*
    s_idx, sd = nearest_node(g["nodes"], 45.4380, 12.3358)  # Rialto
    for name, (la, lo) in (
        ("Piazza San Marco", (45.4342, 12.3388)),
        ("Campo Santa Margherita", (45.4341, 12.3237)),
        ("Chiesa del Redentore (Giudecca)", (45.4250, 12.3324)),
    ):
        t_idx, td = nearest_node(g["nodes"], la, lo)
        res = astar(g["nodes"], g["adj"], s_idx, t_idx)
        print(f"  Rialto -> {name}: {res} (snap start={sd:.1f}m, end={td:.1f}m)")


if __name__ == "__main__":
    main()
