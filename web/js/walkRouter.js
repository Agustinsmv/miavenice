/**
 * Motor peatonal e intermodal propio de MiaVenice:
 * - A* sobre grafo peatonal OSM de Venecia (`venice_walk_graph.json`)
 * - Fallback intermodal Pie + Vaporetto sobre GTFS (`gtfs_stops`, `gtfs_routes`, `vaporetto_neighbors.json`)
 *   cuando el destino está en otra isla (Giudecca, San Giorgio, Murano, Burano, Lido, etc.).
 */

import { getGtfsRoutes, getGtfsStops } from "./supabase.js";

const GRAPH_URL = "./data/venice_walk_graph.json";
const NEIGHBORS_URL = "./data/vaporetto_neighbors.json";
const SHAPES_URL = "./data/vaporetto_shapes.json";
const COTAS_URL = "./data/cotas_calles_venezia.json";

let cotasPromise = null;
let cotasGrid = null;

async function ensureCotasGridLoaded() {
  if (cotasGrid) return cotasGrid;
  if (!cotasPromise) {
    cotasPromise = fetch(COTAS_URL)
      .then((r) => (r.ok ? r.json() : []))
      .then((pts) => {
        const grid = new Map();
        for (const pt of Array.isArray(pts) ? pts : []) {
          const [lat, lon, zmps] = pt;
          const key = `${Math.floor(lat * 1000)}:${Math.floor(lon * 700)}`;
          if (!grid.has(key)) grid.set(key, []);
          grid.get(key).push([lat, lon, zmps]);
        }
        cotasGrid = grid;
        return cotasGrid;
      })
      .catch(() => {
        cotasGrid = new Map();
        return cotasGrid;
      });
  }
  return cotasPromise;
}

export async function evaluateRouteDryness(walkCoordsList, liveTideCm) {
  if (!Number.isFinite(liveTideCm) || !Array.isArray(walkCoordsList) || !walkCoordsList.length) {
    return null;
  }
  const grid = await ensureCotasGridLoaded();
  if (!grid || grid.size === 0) return null;

  let minCotaCm = Infinity;
  for (const coords of walkCoordsList) {
    if (!Array.isArray(coords)) continue;
    const step = Math.max(1, Math.floor(coords.length / 45));
    for (let i = 0; i < coords.length; i += step) {
      const [lon, lat] = coords[i];
      const gx = Math.floor(lat * 1000);
      const gy = Math.floor(lon * 700);
      let bestD = 999999;
      let bestZ = null;
      for (let dx = -1; dx <= 1; dx += 1) {
        for (let dy = -1; dy <= 1; dy += 1) {
          const cell = grid.get(`${gx + dx}:${gy + dy}`);
          if (!cell) continue;
          for (const [plat, plon, pzmps] of cell) {
            const d = haversineMeters(lat, lon, plat, plon);
            if (d < bestD) {
              bestD = d;
              bestZ = pzmps;
            }
          }
        }
      }
      if (bestZ !== null && bestD <= 45 && bestZ < minCotaCm) {
        minCotaCm = bestZ;
      }
    }
  }

  if (!Number.isFinite(minCotaCm)) return null;
  const marginCm = Math.round(minCotaCm - liveTideCm);
  const status = marginCm <= 0 ? "flood" : marginCm <= 15 ? "warn" : "dry";
  return { minCotaCm, marginCm, status };
}

const ROUTE_SOURCE_ID = "miavenice-walk-route-source";
const ROUTE_CASING_LAYER_ID = "miavenice-walk-route-casing";
const ROUTE_LINE_LAYER_ID = "miavenice-walk-route-line";

const WATER_SOURCE_ID = "miavenice-water-route-source";
const WATER_CASING_LAYER_ID = "miavenice-water-route-casing";
const WATER_LINE_LAYER_ID = "miavenice-water-route-line";
const WATER_STOPS_SOURCE_ID = "miavenice-water-stops-source";
const WATER_STOPS_LAYER_ID = "miavenice-water-stops-layer";

let graphPromise = null;
let graphData = null;
let transitPromise = null;
let transitData = null;

let lastDrawnWalkCoords = null;
let lastDrawnWaterCoords = null;
let lastDrawnWaterStops = null;
let lastStopClickHandler = null;
let waterStopMarkers = [];

function haversineMeters(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export async function ensureWalkGraphLoaded() {
  if (graphData) {
    return graphData;
  }
  if (!graphPromise) {
    graphPromise = fetch(GRAPH_URL)
      .then((res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status} cargando grafo peatonal`);
        }
        return res.json();
      })
      .then((data) => {
        if (!data || !Array.isArray(data.nodes) || !Array.isArray(data.adj)) {
          throw new Error("Formato inválido de venice_walk_graph.json");
        }
        graphData = data;
        return graphData;
      })
      .catch((err) => {
        graphPromise = null;
        throw err;
      });
  }
  return graphPromise;
}

async function ensureTransitDataLoaded() {
  if (transitData) {
    return transitData;
  }
  if (!transitPromise) {
    transitPromise = Promise.all([
      getGtfsRoutes(),
      getGtfsStops(),
      fetch(NEIGHBORS_URL).then((r) => (r.ok ? r.json() : {})),
      fetch(SHAPES_URL).then((r) => (r.ok ? r.json() : {})).catch(() => ({})),
    ])
      .then(([routes, stops, neighbors, shapes]) => {
        const stopById = new Map();
        const stopsList = [];
        for (const s of Array.isArray(stops) ? stops : []) {
          const sid = String(s.stop_id || "").trim();
          const lat = Number(s.latitud);
          const lon = Number(s.longitud);
          if (!sid || !Number.isFinite(lat) || !Number.isFinite(lon)) continue;
          const obj = { stop_id: sid, stop_name: s.stop_name || sid, lat, lon };
          stopById.set(sid, obj);
          stopsList.push(obj);
        }

        const routeById = new Map();
        for (const r of Array.isArray(routes) ? routes : []) {
          if (r.route_id) {
            routeById.set(String(r.route_id).trim(), r);
          }
        }

        transitData = {
          stopById,
          stopsList,
          routeById,
          neighbors: neighbors && typeof neighbors === "object" ? neighbors : {},
          shapes: shapes && typeof shapes === "object" ? shapes : {},
        };
        return transitData;
      })
      .catch((err) => {
        transitPromise = null;
        throw err;
      });
  }
  return transitPromise;
}

function findNearestNode(nodes, lat, lon, maxSnapMeters = 180) {
  let bestIdx = -1;
  let bestDist = Infinity;
  for (let i = 0; i < nodes.length; i += 1) {
    const d = haversineMeters(lat, lon, nodes[i][0], nodes[i][1]);
    if (d < bestDist) {
      bestDist = d;
      bestIdx = i;
    }
  }
  if (bestIdx === -1 || bestDist > maxSnapMeters) {
    return null;
  }
  return { idx: bestIdx, snapDist: bestDist };
}

class MinHeap {
  constructor() {
    this.items = [];
  }
  get size() {
    return this.items.length;
  }
  push(item) {
    this.items.push(item);
    let i = this.items.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (this.items[p].f <= this.items[i].f) break;
      [this.items[p], this.items[i]] = [this.items[i], this.items[p]];
      i = p;
    }
  }
  pop() {
    const top = this.items[0];
    const last = this.items.pop();
    if (this.items.length > 0) {
      this.items[0] = last;
      let i = 0;
      const n = this.items.length;
      while (true) {
        let smallest = i;
        const l = 2 * i + 1;
        const r = 2 * i + 2;
        if (l < n && this.items[l].f < this.items[smallest].f) smallest = l;
        if (r < n && this.items[r].f < this.items[smallest].f) smallest = r;
        if (smallest === i) break;
        [this.items[i], this.items[smallest]] = [this.items[smallest], this.items[i]];
        i = smallest;
      }
    }
    return top;
  }
}

export async function findWalkingRoute({ fromLat, fromLon, toLat, toLon }) {
  const { nodes, adj } = await ensureWalkGraphLoaded();
  const start = findNearestNode(nodes, fromLat, fromLon, 200);
  const goal = findNearestNode(nodes, toLat, toLon, 200);
  if (!start || !goal) {
    return { ok: false, reason: "out_of_bounds" };
  }
  if (start.idx === goal.idx) {
    return {
      ok: true,
      mode: "walk",
      coords: [
        [fromLon, fromLat],
        [toLon, toLat],
      ],
      distanceMeters: Math.round(haversineMeters(fromLat, fromLon, toLat, toLon)),
      minutes: 1,
      bridges: 0,
    };
  }

  const gLat = nodes[goal.idx][0];
  const gLon = nodes[goal.idx][1];
  const bestG = new Float64Array(nodes.length);
  bestG.fill(Infinity);
  const prevNode = new Int32Array(nodes.length);
  prevNode.fill(-1);
  const prevBridge = new Uint8Array(nodes.length);

  bestG[start.idx] = 0;
  const heap = new MinHeap();
  heap.push({
    node: start.idx,
    g: 0,
    f: haversineMeters(nodes[start.idx][0], nodes[start.idx][1], gLat, gLon),
  });

  let found = false;
  while (heap.size > 0) {
    const cur = heap.pop();
    if (cur.node === goal.idx) {
      found = true;
      break;
    }
    if (cur.g > bestG[cur.node]) {
      continue;
    }
    const neighbors = adj[cur.node];
    for (let i = 0; i < neighbors.length; i += 1) {
      const [v, d, isBridge] = neighbors[i];
      const ng = cur.g + d;
      if (ng < bestG[v]) {
        bestG[v] = ng;
        prevNode[v] = cur.node;
        prevBridge[v] = isBridge ? 1 : 0;
        const h = haversineMeters(nodes[v][0], nodes[v][1], gLat, gLon);
        heap.push({ node: v, g: ng, f: ng + h });
      }
    }
  }

  if (!found) {
    return { ok: false, reason: "no_walk_route" };
  }

  const pathIndices = [];
  let bridges = 0;
  let inBridge = false;
  let cur = goal.idx;
  while (cur !== -1) {
    pathIndices.push(cur);
    if (cur !== start.idx) {
      const br = prevBridge[cur] === 1;
      if (br && !inBridge) {
        bridges += 1;
        inBridge = true;
      } else if (!br) {
        inBridge = false;
      }
    }
    cur = prevNode[cur];
  }
  pathIndices.reverse();

  const coords = [[fromLon, fromLat]];
  for (const idx of pathIndices) {
    coords.push([nodes[idx][1], nodes[idx][0]]);
  }
  coords.push([toLon, toLat]);

  const totalDist = Math.round(bestG[goal.idx] + start.snapDist + goal.snapDist);
  const minutes = Math.max(1, Math.round(totalDist / 72));
  return {
    ok: true,
    mode: "walk",
    coords,
    distanceMeters: totalDist,
    minutes,
    bridges,
  };
}

function getNearestStops(stopsList, lat, lon, limit = 5, maxMeters = 1400) {
  return stopsList
    .map((s) => ({ stop: s, dist: haversineMeters(lat, lon, s.lat, s.lon) }))
    .filter((x) => x.dist <= maxMeters)
    .sort((a, b) => a.dist - b.dist)
    .slice(0, limit);
}

function sliceShapeBetweenStops(shapesForRoute, stopA, stopB) {
  if (!Array.isArray(shapesForRoute) || shapesForRoute.length === 0) {
    return null;
  }
  let bestSeg = null;
  let bestSpan = Infinity;

  for (const entry of shapesForRoute) {
    const coords = entry?.coords;
    if (!Array.isArray(coords) || coords.length < 2) continue;

    let idxA = -1;
    let distA = Infinity;
    let idxB = -1;
    let distB = Infinity;

    for (let i = 0; i < coords.length; i += 1) {
      const [la, lo] = coords[i];
      const da = haversineMeters(stopA.lat, stopA.lon, la, lo);
      if (da < distA) {
        distA = da;
        idxA = i;
      }
      const db = haversineMeters(stopB.lat, stopB.lon, la, lo);
      if (db < distB) {
        distB = db;
        idxB = i;
      }
    }

    if (distA <= 130 && distB <= 130 && idxA !== idxB) {
      const span = Math.abs(idxB - idxA);
      if (span < bestSpan) {
        bestSpan = span;
        const slice =
          idxA < idxB
            ? coords.slice(idxA, idxB + 1)
            : coords.slice(idxB, idxA + 1).reverse();
        bestSeg = slice.map(([la, lo]) => [lo, la]);
      }
    }
  }
  return bestSeg;
}

function buildWaterLegCoords(routeId, stopsSeq, shapes) {
  const shapesForRoute = shapes?.[routeId] || shapes?.[String(routeId).trim()] || [];
  const out = [];
  for (let i = 0; i < stopsSeq.length - 1; i += 1) {
    const a = stopsSeq[i];
    const b = stopsSeq[i + 1];
    const seg = sliceShapeBetweenStops(shapesForRoute, a, b);
    const pts = seg && seg.length >= 2 ? seg : [[a.lon, a.lat], [b.lon, b.lat]];
    if (out.length > 0) {
      out.push(...pts.slice(1));
    } else {
      out.push(...pts);
    }
  }
  return out;
}

function buildVaporettoItinerary(
  goalKey,
  prevState,
  stopById,
  routeById,
  shapes
) {
  const states = [];
  let k = goalKey;
  while (k) {
    const [stopId, routeId] = k.split("|");
    states.push({ stopId, routeId });
    k = prevState.get(k);
  }
  states.reverse();

  const waterLegs = [];
  let curLeg = null;
  for (const st of states) {
    const stop = stopById.get(st.stopId);
    if (!stop) continue;
    if (!curLeg || curLeg.routeId !== st.routeId) {
      const rMeta = routeById.get(st.routeId);
      curLeg = {
        routeId: st.routeId,
        routeShortName: rMeta?.route_short_name || st.routeId.replace("_UN", ""),
        fromStop: stop,
        toStop: stop,
        stopsCount: 0,
        stops: [stop],
      };
      waterLegs.push(curLeg);
    } else {
      curLeg.toStop = stop;
      curLeg.stopsCount += 1;
      curLeg.stops.push(stop);
    }
  }

  const validLegs = waterLegs.filter((l) => l.stopsCount > 0);
  if (validLegs.length === 0) return null;

  for (const leg of validLegs) {
    leg.coords = buildWaterLegCoords(leg.routeId, leg.stops, shapes);
  }
  const waterStops = [];
  const seenStopIds = new Set();
  for (const leg of validLegs) {
    for (const s of leg.stops) {
      if (!seenStopIds.has(s.stop_id)) {
        seenStopIds.add(s.stop_id);
        waterStops.push(s);
      }
    }
  }

  return {
    legs: validLegs,
    waterStops,
    signature: validLegs.map((l) => l.routeShortName).join("+"),
  };
}

export async function findVaporettoRoutes({
  fromLat,
  fromLon,
  toLat,
  toLon,
  maxRoutes = 3,
}) {
  const { stopById, stopsList, routeById, neighbors, shapes } =
    await ensureTransitDataLoaded();

  const originStops = getNearestStops(stopsList, fromLat, fromLon, 6, 1500);
  const rawDestStops = getNearestStops(stopsList, toLat, toLon, 6, 1500);
  if (originStops.length === 0 || rawDestStops.length === 0) {
    return [];
  }
  const minDestDist = rawDestStops[0].dist;
  const destStops = rawDestStops.filter(
    (d) => d.dist <= Math.min(1500, minDestDist + 120)
  );

  const destStopSet = new Set(destStops.map((d) => d.stop.stop_id));
  const destDistById = new Map(destStops.map((d) => [d.stop.stop_id, d.dist]));

  // Índice rápido: stopId -> rutas que pasan por él
  const routesAtStop = new Map();
  for (const [routeId, stopsMap] of Object.entries(neighbors)) {
    for (const sid of Object.keys(stopsMap)) {
      if (!routesAtStop.has(sid)) routesAtStop.set(sid, []);
      routesAtStop.get(sid).push(routeId);
    }
  }

  const isNightRoute = (rid) =>
    rid === "N_UN" || rid === "NLN_UN" || rid === "NMU_UN";

  // Dijkstra sobre estados (stopId|routeId) recogiendo varias líneas alternativas
  const bestCost = new Map();
  const prevState = new Map();
  const heap = new MinHeap();

  for (const { stop, dist } of originStops) {
    const rList = routesAtStop.get(stop.stop_id) || [];
    for (const rid of rList) {
      const key = `${stop.stop_id}|${rid}`;
      const initCost = Math.round(dist * 0.08) + (isNightRoute(rid) ? 40 : 0);
      if (!bestCost.has(key) || initCost < bestCost.get(key)) {
        bestCost.set(key, initCost);
        prevState.set(key, null);
        heap.push({
          key,
          stopId: stop.stop_id,
          routeId: rid,
          f: initCost,
        });
      }
    }
  }

  const goalKeys = [];
  let firstGoalCost = null;
  while (heap.size > 0) {
    const cur = heap.pop();
    const curCost = bestCost.get(cur.key);
    if (cur.f > curCost) continue;
    if (firstGoalCost !== null && curCost > firstGoalCost * 2.1 + 40) {
      break;
    }

    if (destStopSet.has(cur.stopId)) {
      if (firstGoalCost === null) firstGoalCost = curCost;
      goalKeys.push(cur.key);
      if (goalKeys.length >= 16) break;
      continue;
    }

    const rMap = neighbors[cur.routeId];
    const info = rMap ? rMap[cur.stopId] : null;
    if (info) {
      const hopCost = isNightRoute(cur.routeId) ? 35 : 10;
      for (const nextSid of [info.next_id, info.prev_id]) {
        if (!nextSid || !rMap[nextSid] || !stopById.has(nextSid)) continue;
        const nKey = `${nextSid}|${cur.routeId}`;
        const nCost = curCost + hopCost;
        if (!bestCost.has(nKey) || nCost < bestCost.get(nKey)) {
          bestCost.set(nKey, nCost);
          prevState.set(nKey, cur.key);
          heap.push({ key: nKey, stopId: nextSid, routeId: cur.routeId, f: nCost });
        }
      }
    }

    // Transbordo a pie en el mismo embarcadero o cercanos (<= 380 m)
    const curStop = stopById.get(cur.stopId);
    if (curStop) {
      for (const cand of stopsList) {
        const d = haversineMeters(curStop.lat, curStop.lon, cand.lat, cand.lon);
        if (d > 380) continue;
        const rList = routesAtStop.get(cand.stop_id) || [];
        const baseTransfer = d <= 60 ? 22 : 32 + Math.round(d * 0.08);
        for (const nextRid of rList) {
          if (nextRid === cur.routeId && cand.stop_id === cur.stopId) continue;
          const tKey = `${cand.stop_id}|${nextRid}`;
          const tCost =
            curCost + baseTransfer + (isNightRoute(nextRid) ? 40 : 0);
          if (!bestCost.has(tKey) || tCost < bestCost.get(tKey)) {
            bestCost.set(tKey, tCost);
            prevState.set(tKey, cur.key);
            heap.push({ key: tKey, stopId: cand.stop_id, routeId: nextRid, f: tCost });
          }
        }
      }
    }
  }

  const results = [];
  const seenSignatures = new Set();
  for (const gKey of goalKeys) {
    const itin = buildVaporettoItinerary(gKey, prevState, stopById, routeById, shapes);
    if (!itin || seenSignatures.has(itin.signature)) continue;
    seenSignatures.add(itin.signature);

    const firstStop = itin.legs[0].fromStop;
    const lastStop = itin.legs[itin.legs.length - 1].toStop;

    const walkTo = await findWalkingRoute({
      fromLat,
      fromLon,
      toLat: firstStop.lat,
      toLon: firstStop.lon,
    });
    const walkToCoords = walkTo.ok
      ? walkTo.coords
      : [
          [fromLon, fromLat],
          [firstStop.lon, firstStop.lat],
        ];
    const walkToDist = walkTo.ok
      ? walkTo.distanceMeters
      : Math.round(haversineMeters(fromLat, fromLon, firstStop.lat, firstStop.lon));

    const walkFrom = await findWalkingRoute({
      fromLat: lastStop.lat,
      fromLon: lastStop.lon,
      toLat,
      toLon,
    });
    const walkFromCoords = walkFrom.ok
      ? walkFrom.coords
      : [
          [lastStop.lon, lastStop.lat],
          [toLon, toLat],
        ];
    const walkFromDist = walkFrom.ok
      ? walkFrom.distanceMeters
      : Math.round(
          destDistById.get(lastStop.stop_id) ??
            haversineMeters(lastStop.lat, lastStop.lon, toLat, toLon)
        );

    const totalWalkDist = walkToDist + walkFromDist;
    const stopsTotal = itin.legs.reduce((acc, l) => acc + l.stopsCount, 0);
    const transfers = Math.max(0, itin.legs.length - 1);
    const estimatedMinutes = Math.max(
      4,
      Math.round(totalWalkDist / 72 + stopsTotal * 2.5 + 3 + transfers * 4)
    );

    results.push({
      ok: true,
      mode: "vaporetto",
      signature: itin.signature,
      walkCoordsList: [walkToCoords, walkFromCoords],
      waterCoordsList: itin.legs.map((l) => l.coords),
      waterStops: itin.waterStops,
      walkToDist,
      walkFromDist,
      minutes: estimatedMinutes,
      legs: itin.legs,
    });
    if (results.length >= maxRoutes) break;
  }

  return results;
}

export async function findRouteOptions({ fromLat, fromLon, toLat, toLon }) {
  const walkRes = await findWalkingRoute({ fromLat, fromLon, toLat, toLon });
  const options = [];
  if (walkRes.ok) {
    options.push(walkRes);
  }

  if (!walkRes.ok || walkRes.distanceMeters >= 650) {
    const vapRoutes = await findVaporettoRoutes({
      fromLat,
      fromLon,
      toLat,
      toLon,
      maxRoutes: 3,
    });
    for (const vapRes of vapRoutes) {
      const totalVapWalk = vapRes.walkToDist + vapRes.walkFromDist;
      if (!walkRes.ok || totalVapWalk < walkRes.distanceMeters - 120) {
        options.push(vapRes);
      }
    }
  }

  if (options.length === 0) {
    return {
      ok: false,
      reason: walkRes.reason || "no_walk_route",
      options: [],
    };
  }

  options.sort((a, b) => a.minutes - b.minutes);
  return { ok: true, options };
}

function ensureRouteLayers(map) {
  if (!map) return;

  if (!map.getSource(WATER_SOURCE_ID)) {
    map.addSource(WATER_SOURCE_ID, {
      type: "geojson",
      data: { type: "FeatureCollection", features: [] },
    });
  }
  if (!map.getLayer(WATER_CASING_LAYER_ID)) {
    map.addLayer({
      id: WATER_CASING_LAYER_ID,
      type: "line",
      source: WATER_SOURCE_ID,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#ffffff", "line-width": 7, "line-opacity": 0.9 },
    });
  }
  if (!map.getLayer(WATER_LINE_LAYER_ID)) {
    map.addLayer({
      id: WATER_LINE_LAYER_ID,
      type: "line",
      source: WATER_SOURCE_ID,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#8B1E24", "line-width": 4.2, "line-opacity": 0.95 },
    });
  }

  if (!map.getSource(ROUTE_SOURCE_ID)) {
    map.addSource(ROUTE_SOURCE_ID, {
      type: "geojson",
      data: { type: "FeatureCollection", features: [] },
    });
  }
  if (!map.getLayer(ROUTE_CASING_LAYER_ID)) {
    map.addLayer({
      id: ROUTE_CASING_LAYER_ID,
      type: "line",
      source: ROUTE_SOURCE_ID,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": "#ffffff", "line-width": 7, "line-opacity": 0.9 },
    });
  }
  if (!map.getLayer(ROUTE_LINE_LAYER_ID)) {
    map.addLayer({
      id: ROUTE_LINE_LAYER_ID,
      type: "line",
      source: ROUTE_SOURCE_ID,
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": "#0F4C5C",
        "line-width": 4,
        "line-dasharray": [2, 1.4],
      },
    });
  }

  if (!map.getSource(WATER_STOPS_SOURCE_ID)) {
    map.addSource(WATER_STOPS_SOURCE_ID, {
      type: "geojson",
      data: { type: "FeatureCollection", features: [] },
    });
  }
  if (!map.getLayer(WATER_STOPS_LAYER_ID)) {
    map.addLayer({
      id: WATER_STOPS_LAYER_ID,
      type: "circle",
      source: WATER_STOPS_SOURCE_ID,
      paint: {
        "circle-radius": 5,
        "circle-color": "#8B1E24",
        "circle-stroke-width": 2,
        "circle-stroke-color": "#ffffff",
      },
    });
  }
}

export function drawRouteOnMap(
  map,
  { walkCoordsList = [], waterCoordsList = [], waterStops = [] },
  { fitBounds = true, onStopClick = null } = {}
) {
  if (!map) return;
  lastDrawnWalkCoords = walkCoordsList;
  lastDrawnWaterCoords = waterCoordsList;
  lastDrawnWaterStops = waterStops;
  if (typeof onStopClick === "function") {
    lastStopClickHandler = onStopClick;
  }
  ensureRouteLayers(map);

  const walkFeatures = walkCoordsList
    .filter((c) => Array.isArray(c) && c.length >= 2)
    .map((c) => ({
      type: "Feature",
      geometry: { type: "LineString", coordinates: c },
      properties: {},
    }));
  const waterFeatures = waterCoordsList
    .filter((c) => Array.isArray(c) && c.length >= 2)
    .map((c) => ({
      type: "Feature",
      geometry: { type: "LineString", coordinates: c },
      properties: {},
    }));
  const stopFeatures = (Array.isArray(waterStops) ? waterStops : []).map((s) => ({
    type: "Feature",
    geometry: { type: "Point", coordinates: [s.lon, s.lat] },
    properties: { name: s.stop_name || "" },
  }));

  map.getSource(ROUTE_SOURCE_ID)?.setData({
    type: "FeatureCollection",
    features: walkFeatures,
  });
  map.getSource(WATER_SOURCE_ID)?.setData({
    type: "FeatureCollection",
    features: waterFeatures,
  });
  map.getSource(WATER_STOPS_SOURCE_ID)?.setData({
    type: "FeatureCollection",
    features: stopFeatures,
  });

  for (const m of waterStopMarkers) {
    m.remove();
  }
  waterStopMarkers = [];
  if (window.maplibregl && Array.isArray(waterStops)) {
    waterStops.forEach((s, idx) => {
      const lbl = document.createElement("button");
      lbl.type = "button";
      lbl.className = "walk-water-stop-label";
      lbl.textContent = `${idx + 1}. ${s.stop_name || s.stop_id}`;
      lbl.title = `${s.stop_name || s.stop_id}`;
      lbl.addEventListener("click", (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (typeof lastStopClickHandler === "function") {
          lastStopClickHandler(s);
        }
      });
      const marker = new window.maplibregl.Marker({
        element: lbl,
        anchor: "bottom",
        offset: [0, -8],
      })
        .setLngLat([s.lon, s.lat])
        .addTo(map);
      waterStopMarkers.push(marker);
    });
  }

  if (fitBounds && window.maplibregl) {
    const allPts = [...walkCoordsList.flat(), ...waterCoordsList.flat()];
    if (allPts.length >= 2) {
      const bounds = new window.maplibregl.LngLatBounds(allPts[0], allPts[0]);
      for (const pt of allPts) {
        bounds.extend(pt);
      }
      map.fitBounds(bounds, { padding: 72, maxZoom: 17, duration: 600 });
    }
  }
}

export function refreshWalkingRouteOnStyleLoad(map) {
  if (lastDrawnWalkCoords || lastDrawnWaterCoords) {
    drawRouteOnMap(
      map,
      {
        walkCoordsList: lastDrawnWalkCoords || [],
        waterCoordsList: lastDrawnWaterCoords || [],
        waterStops: lastDrawnWaterStops || [],
      },
      { fitBounds: false }
    );
  }
}

export function clearWalkingRouteOnMap(map) {
  lastDrawnWalkCoords = null;
  lastDrawnWaterCoords = null;
  lastDrawnWaterStops = null;
  for (const m of waterStopMarkers) {
    m.remove();
  }
  waterStopMarkers = [];
  if (!map) return;
  map.getSource(ROUTE_SOURCE_ID)?.setData({ type: "FeatureCollection", features: [] });
  map.getSource(WATER_SOURCE_ID)?.setData({ type: "FeatureCollection", features: [] });
  map.getSource(WATER_STOPS_SOURCE_ID)?.setData({ type: "FeatureCollection", features: [] });
}
