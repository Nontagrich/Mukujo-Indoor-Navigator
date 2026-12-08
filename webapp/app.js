const DATA_PATHS = {
  walkways: "../data_processed/walkways.geojson",
  corridors: "../data_processed/corridors.geojson",
  units: "../data_processed/units.geojson",
  pois: "../data_processed/pois.geojson",
  verticals: "../data_processed/vertical_connectors.geojson",
  nodes: "../data_routing/routing_nodes.geojson",
  edges: "../data_routing/routing_edges.geojson"
};

const NODE_STYLE = {
  walkway_node: { fill: "#0877ff", stroke: "#ffffff", radius: 3.2, shape: "circle" },
  corridor_node: { fill: "#1d4ed8", stroke: "#ffffff", radius: 3.8, shape: "square" },
  unit_front_node: { fill: "#f59e0b", stroke: "#ffffff", radius: 3.5, shape: "circle" },
  unit_inside_node: { fill: "#8b5cf6", stroke: "#ffffff", radius: 3.0, shape: "circle" },
  poi_entrance: { fill: "#ef4444", stroke: "#ffffff", radius: 4.0, shape: "star" },
  elevator_node: { fill: "#10b981", stroke: "#ffffff", radius: 4.3, shape: "triangleUp" },
  escalator_node: { fill: "#0f766e", stroke: "#ffffff", radius: 4.3, shape: "triangleDown" }
};

const EDGE_STYLE = {
  walkway: "rgba(8, 119, 255, 0.22)",
  unit_entrance: "rgba(245, 158, 11, 0.55)",
  unit_internal: "rgba(139, 92, 246, 0.55)",
  poi_entrance: "rgba(239, 68, 68, 0.6)"
};

const canvas = document.getElementById("mapCanvas");
const ctx = canvas.getContext("2d");
const fromSelect = document.getElementById("fromSelect");
const toSelect = document.getElementById("toSelect");
const routeBtn = document.getElementById("routeBtn");
const swapBtn = document.getElementById("swapBtn");
const fitBtn = document.getElementById("fitBtn");
const searchInput = document.getElementById("searchInput");
const resultList = document.getElementById("resultList");
const edgesToggle = document.getElementById("edgesToggle");
const nodesToggle = document.getElementById("nodesToggle");
const labelsToggle = document.getElementById("labelsToggle");
const statusText = document.getElementById("statusText");
const distanceText = document.getElementById("distanceText");
const nodeCountText = document.getElementById("nodeCountText");

let data = {};
let bounds = null;
let projection = null;
let nodesById = new Map();
let edgesById = new Map();
let adjacency = new Map();
let destinations = [];
let destinationByKey = new Map();
let activeRoute = null;
let hoverFeature = null;
let selectedFeature = null;
let view = { scale: 1, panX: 0, panY: 0 };
let dragging = false;
let dragStart = null;

function featureName(feature, fallback) {
  const props = feature.properties || {};
  return props.name && !String(props.name).startsWith("Unnamed") ? props.name : fallback;
}

function loadJson(path) {
  return fetch(path).then((response) => {
    if (!response.ok) throw new Error(`Cannot load ${path}`);
    return response.json();
  });
}

async function boot() {
  const entries = await Promise.all(
    Object.entries(DATA_PATHS).map(([key, path]) => loadJson(path).then((json) => [key, json.features || []]))
  );
  data = Object.fromEntries(entries);
  setupProjection();
  setupGraph();
  setupDestinations();
  resizeCanvas();
  fitToBounds();
  runRoute();
  renderSearch("");
  statusText.textContent = "Ready";
}

function collectCoordinates(geometry, out) {
  if (!geometry) return;
  const type = geometry.type;
  const coords = geometry.coordinates;
  if (type === "Point") {
    out.push(coords);
  } else if (type === "LineString" || type === "MultiPoint") {
    coords.forEach((coord) => out.push(coord));
  } else if (type === "Polygon" || type === "MultiLineString") {
    coords.flat(1).forEach((coord) => out.push(coord));
  } else if (type === "MultiPolygon") {
    coords.flat(2).forEach((coord) => out.push(coord));
  } else if (type === "GeometryCollection") {
    geometry.geometries.forEach((geom) => collectCoordinates(geom, out));
  }
}

function setupProjection() {
  const coords = [];
  Object.values(data).flat().forEach((feature) => collectCoordinates(feature.geometry, coords));
  const minLon = Math.min(...coords.map((coord) => coord[0]));
  const maxLon = Math.max(...coords.map((coord) => coord[0]));
  const minLat = Math.min(...coords.map((coord) => coord[1]));
  const maxLat = Math.max(...coords.map((coord) => coord[1]));
  const refLon = (minLon + maxLon) / 2;
  const refLat = (minLat + maxLat) / 2;
  const metersPerDegLat = 111320;
  const metersPerDegLon = metersPerDegLat * Math.cos((refLat * Math.PI) / 180);
  projection = { refLon, refLat, metersPerDegLat, metersPerDegLon };

  const projected = coords.map(project);
  bounds = {
    minX: Math.min(...projected.map((coord) => coord.x)),
    maxX: Math.max(...projected.map((coord) => coord.x)),
    minY: Math.min(...projected.map((coord) => coord.y)),
    maxY: Math.max(...projected.map((coord) => coord.y))
  };
}

function project(coord) {
  return {
    x: (coord[0] - projection.refLon) * projection.metersPerDegLon,
    y: (coord[1] - projection.refLat) * projection.metersPerDegLat
  };
}

function screenPoint(coord) {
  const p = project(coord);
  return worldToScreen(p);
}

function worldToScreen(point) {
  return {
    x: canvas.width / 2 + view.panX + point.x * view.scale,
    y: canvas.height / 2 + view.panY - point.y * view.scale
  };
}

function screenToWorld(x, y) {
  return {
    x: (x - canvas.width / 2 - view.panX) / view.scale,
    y: -(y - canvas.height / 2 - view.panY) / view.scale
  };
}

function setupGraph() {
  nodesById = new Map(data.nodes.map((feature) => [feature.properties.id, feature]));
  edgesById = new Map(data.edges.map((feature) => [feature.properties.id, feature]));
  adjacency = new Map();
  nodesById.forEach((_, id) => adjacency.set(id, []));

  data.edges.forEach((edge) => {
    const props = edge.properties || {};
    if (!props.accessible) return;
    const from = props.from;
    const to = props.to;
    if (!nodesById.has(from) || !nodesById.has(to)) return;
    const cost = Number(props.cost || props.distance_m || 1);
    adjacency.get(from).push({ to, cost, edgeId: props.id });
    if (props.bidirectional) {
      adjacency.get(to).push({ to: from, cost, edgeId: props.id });
    }
  });
}

function setupDestinations() {
  destinations = [];
  destinationByKey = new Map();

  data.units.forEach((feature) => {
    const props = feature.properties || {};
    if (props.routing_excluded || !nodesById.has(props.inside_node_id)) return;
    addDestination({
      key: `unit:${props.id}`,
      label: featureName(feature, props.id),
      meta: `${props.category || "unit"} - ${props.id}`,
      nodeId: props.inside_node_id,
      feature,
      kind: "unit"
    });
  });

  data.pois.forEach((feature) => {
    const props = feature.properties || {};
    if (!nodesById.has(props.nearest_node_id)) return;
    addDestination({
      key: `poi:${props.id}`,
      label: featureName(feature, props.id),
      meta: `${props.category || "poi"} - ${props.id}`,
      nodeId: props.nearest_node_id,
      feature,
      kind: "poi"
    });
  });

  const nodeBySource = new Map();
  data.nodes.forEach((node) => {
    const props = node.properties || {};
    if (props.source_feature_id) nodeBySource.set(props.source_feature_id, props.id);
  });
  data.verticals.forEach((feature) => {
    const props = feature.properties || {};
    const nodeId = nodeBySource.get(props.id);
    if (!nodeId || !nodesById.has(nodeId)) return;
    addDestination({
      key: `connector:${props.id}`,
      label: featureName(feature, props.id),
      meta: `${props.type || props.category || "connector"} - ${props.id}`,
      nodeId,
      feature,
      kind: "connector"
    });
  });

  destinations.sort((a, b) => {
    const aUnnamed = a.label.startsWith("Unnamed") ? 1 : 0;
    const bUnnamed = b.label.startsWith("Unnamed") ? 1 : 0;
    return aUnnamed - bUnnamed || a.label.localeCompare(b.label);
  });

  fillSelect(fromSelect);
  fillSelect(toSelect);
  const firstConnector = destinations.find((item) => item.kind === "connector");
  const firstUnit = destinations.find((item) => item.kind === "unit" && !item.label.startsWith("Unnamed"));
  const secondUnit = destinations.find((item) => item.kind === "unit" && item !== firstUnit && !item.label.startsWith("Unnamed"));
  fromSelect.value = (firstConnector || firstUnit || destinations[0]).key;
  toSelect.value = (firstUnit && firstUnit.key !== fromSelect.value ? firstUnit : secondUnit || destinations[1] || destinations[0]).key;
}

function addDestination(item) {
  destinations.push(item);
  destinationByKey.set(item.key, item);
}

function fillSelect(select) {
  select.innerHTML = "";
  destinations.forEach((item) => {
    const option = document.createElement("option");
    option.value = item.key;
    option.textContent = item.label;
    select.appendChild(option);
  });
}

function runRoute() {
  const from = destinationByKey.get(fromSelect.value);
  const to = destinationByKey.get(toSelect.value);
  selectedFeature = to?.feature || null;
  if (!from || !to || from.nodeId === to.nodeId) {
    activeRoute = null;
    statusText.textContent = "Choose places";
    distanceText.textContent = "-";
    nodeCountText.textContent = "-";
    draw();
    return;
  }
  activeRoute = shortestPath(from.nodeId, to.nodeId);
  if (!activeRoute) {
    statusText.textContent = "No path";
    distanceText.textContent = "-";
    nodeCountText.textContent = "-";
  } else {
    statusText.textContent = `${from.label} to ${to.label}`;
    distanceText.textContent = `${activeRoute.distance.toFixed(1)} m`;
    nodeCountText.textContent = String(activeRoute.nodes.length);
    centerRoute(activeRoute);
  }
  draw();
}

function shortestPath(start, goal) {
  const dist = new Map([[start, 0]]);
  const prev = new Map();
  const visited = new Set();
  const queue = [{ id: start, priority: 0 }];

  while (queue.length) {
    queue.sort((a, b) => a.priority - b.priority);
    const current = queue.shift().id;
    if (visited.has(current)) continue;
    visited.add(current);
    if (current === goal) break;
    for (const edge of adjacency.get(current) || []) {
      const nextDist = dist.get(current) + edge.cost;
      if (nextDist < (dist.get(edge.to) ?? Infinity)) {
        dist.set(edge.to, nextDist);
        prev.set(edge.to, { node: current, edgeId: edge.edgeId });
        queue.push({ id: edge.to, priority: nextDist });
      }
    }
  }

  if (!dist.has(goal)) return null;
  const nodes = [goal];
  const edgeIds = [];
  let cursor = goal;
  while (cursor !== start) {
    const item = prev.get(cursor);
    if (!item) return null;
    edgeIds.push(item.edgeId);
    cursor = item.node;
    nodes.push(cursor);
  }
  nodes.reverse();
  edgeIds.reverse();
  return { nodes, edgeIds, distance: dist.get(goal) };
}

function centerRoute(route) {
  const points = [];
  route.nodes.forEach((nodeId) => {
    const node = nodesById.get(nodeId);
    if (node) points.push(project(node.geometry.coordinates));
  });
  if (!points.length) return;
  const minX = Math.min(...points.map((p) => p.x));
  const maxX = Math.max(...points.map((p) => p.x));
  const minY = Math.min(...points.map((p) => p.y));
  const maxY = Math.max(...points.map((p) => p.y));
  const width = Math.max(10, maxX - minX);
  const height = Math.max(10, maxY - minY);
  const scale = Math.min((canvas.width * 0.72) / width, (canvas.height * 0.72) / height);
  view.scale = Math.min(Math.max(scale, 1), 70);
  view.panX = -((minX + maxX) / 2) * view.scale;
  view.panY = ((minY + maxY) / 2) * view.scale;
}

function fitToBounds() {
  const width = bounds.maxX - bounds.minX;
  const height = bounds.maxY - bounds.minY;
  view.scale = Math.min((canvas.width * 0.86) / width, (canvas.height * 0.86) / height);
  view.panX = -((bounds.minX + bounds.maxX) / 2) * view.scale;
  view.panY = ((bounds.minY + bounds.maxY) / 2) * view.scale;
  draw();
}

function resizeCanvas() {
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(rect.width * ratio));
  canvas.height = Math.max(1, Math.floor(rect.height * ratio));
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}

function draw() {
  if (!data.walkways) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#f3f5f4";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  drawFeatures(data.walkways, { fill: "#ffffff", stroke: "#aab4b5", lineWidth: 1.2 });
  drawFeatures(data.corridors, { fill: "#eadfbe", stroke: "#9d8a55", lineWidth: 0.9, alpha: 0.88 });
  drawFeatures(data.units, { fill: "#899698", stroke: "#293436", lineWidth: 0.75, alpha: 0.96 });
  drawFeatures(data.verticals, { fill: "#8ec5a2", stroke: "#315a3f", lineWidth: 1.3 });
  drawFeatures(data.pois, { pointFill: "#ef4444", pointStroke: "#ffffff", pointRadius: 4 });

  if (edgesToggle.checked) drawEdges(data.edges, 0.8);
  if (activeRoute) drawRoute(activeRoute);
  if (nodesToggle.checked) drawNodes(data.nodes);
  if (labelsToggle.checked) drawLabels();
  if (selectedFeature) drawFeatureOutline(selectedFeature, "#ef4444", 2.4);
  if (hoverFeature) drawFeatureOutline(hoverFeature, "#0f766e", 1.8);
}

function drawFeatures(features, style) {
  ctx.save();
  ctx.globalAlpha = style.alpha ?? 1;
  features.forEach((feature) => drawGeometry(feature.geometry, style));
  ctx.restore();
}

function drawGeometry(geometry, style) {
  if (!geometry) return;
  if (geometry.type === "Polygon") {
    drawPolygon(geometry.coordinates, style);
  } else if (geometry.type === "MultiPolygon") {
    geometry.coordinates.forEach((polygon) => drawPolygon(polygon, style));
  } else if (geometry.type === "Point") {
    const p = screenPoint(geometry.coordinates);
    drawCircle(p.x, p.y, style.pointRadius || 3, style.pointFill || "#111827", style.pointStroke || "#ffffff");
  }
}

function drawPolygon(rings, style) {
  if (!rings.length) return;
  ctx.beginPath();
  rings.forEach((ring) => {
    ring.forEach((coord, idx) => {
      const p = screenPoint(coord);
      if (idx === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    });
    ctx.closePath();
  });
  ctx.fillStyle = style.fill;
  ctx.strokeStyle = style.stroke;
  ctx.lineWidth = style.lineWidth;
  ctx.fill("evenodd");
  ctx.stroke();
}

function drawEdges(edges, alpha) {
  ctx.save();
  ctx.globalAlpha = alpha;
  edges.forEach((edge) => {
    const type = edge.properties?.type;
    ctx.strokeStyle = EDGE_STYLE[type] || "rgba(17,24,39,0.3)";
    ctx.lineWidth = type === "walkway" ? 0.75 : 1.1;
    drawLineString(edge.geometry.coordinates);
  });
  ctx.restore();
}

function drawRoute(route) {
  const lineGroups = routeToLineGroups(route);
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  lineGroups.forEach((coords) => {
    ctx.strokeStyle = "rgba(255,255,255,0.95)";
    ctx.lineWidth = 9;
    drawLineString(coords);
    ctx.strokeStyle = "#dc2626";
    ctx.lineWidth = 4.5;
    drawLineString(coords);
  });
  ctx.restore();

  const start = nodesById.get(route.nodes[0]);
  const end = nodesById.get(route.nodes[route.nodes.length - 1]);
  if (start) drawMarker(start.geometry.coordinates, "#0f766e", 7);
  if (end) drawMarker(end.geometry.coordinates, "#dc2626", 7);
}

function routeToLineGroups(route) {
  const groups = [];
  for (let idx = 0; idx < route.edgeIds.length; idx += 1) {
    const edge = edgesById.get(route.edgeIds[idx]);
    if (!edge) continue;
    const fromNode = route.nodes[idx];
    const coords = edge.geometry.coordinates.slice();
    if (edge.properties.from !== fromNode) coords.reverse();
    groups.push(coords);
  }
  return groups;
}

function drawLineString(coords) {
  if (!coords || coords.length < 2) return;
  ctx.beginPath();
  coords.forEach((coord, idx) => {
    const p = screenPoint(coord);
    if (idx === 0) ctx.moveTo(p.x, p.y);
    else ctx.lineTo(p.x, p.y);
  });
  ctx.stroke();
}

function drawNodes(nodes) {
  nodes.forEach((node) => {
    const type = node.properties?.type;
    const style = NODE_STYLE[type];
    if (!style) return;
    const p = screenPoint(node.geometry.coordinates);
    if (style.shape === "square") drawSquare(p.x, p.y, style.radius, style.fill, style.stroke);
    else if (style.shape === "triangleUp") drawTriangle(p.x, p.y, style.radius, style.fill, style.stroke, -1);
    else if (style.shape === "triangleDown") drawTriangle(p.x, p.y, style.radius, style.fill, style.stroke, 1);
    else if (style.shape === "star") drawStar(p.x, p.y, style.radius, style.fill, style.stroke);
    else drawCircle(p.x, p.y, style.radius, style.fill, style.stroke);
  });
}

function drawCircle(x, y, radius, fill, stroke) {
  ctx.beginPath();
  ctx.arc(x, y, radius * (window.devicePixelRatio || 1), 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.4 * (window.devicePixelRatio || 1);
  ctx.fill();
  ctx.stroke();
}

function drawSquare(x, y, radius, fill, stroke) {
  const r = radius * (window.devicePixelRatio || 1);
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.2 * (window.devicePixelRatio || 1);
  ctx.fillRect(x - r, y - r, r * 2, r * 2);
  ctx.strokeRect(x - r, y - r, r * 2, r * 2);
}

function drawTriangle(x, y, radius, fill, stroke, direction) {
  const r = radius * (window.devicePixelRatio || 1);
  ctx.beginPath();
  ctx.moveTo(x, y + direction * r);
  ctx.lineTo(x - r, y - direction * r);
  ctx.lineTo(x + r, y - direction * r);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.2 * (window.devicePixelRatio || 1);
  ctx.fill();
  ctx.stroke();
}

function drawStar(x, y, radius, fill, stroke) {
  const r = radius * (window.devicePixelRatio || 1);
  ctx.beginPath();
  for (let i = 0; i < 10; i += 1) {
    const angle = -Math.PI / 2 + (i * Math.PI) / 5;
    const length = i % 2 === 0 ? r : r * 0.45;
    const px = x + Math.cos(angle) * length;
    const py = y + Math.sin(angle) * length;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.2 * (window.devicePixelRatio || 1);
  ctx.fill();
  ctx.stroke();
}

function drawMarker(coord, color, radius) {
  const p = screenPoint(coord);
  drawCircle(p.x, p.y, radius, color, "#ffffff");
}

function drawLabels() {
  ctx.save();
  ctx.font = `${12 * (window.devicePixelRatio || 1)}px sans-serif`;
  ctx.fillStyle = "#17201f";
  ctx.strokeStyle = "rgba(255,255,255,0.9)";
  ctx.lineWidth = 3 * (window.devicePixelRatio || 1);
  data.units.forEach((feature) => {
    const name = featureName(feature, "");
    if (!name) return;
    const center = polygonCenter(feature.geometry);
    if (!center) return;
    const p = screenPoint(center);
    ctx.strokeText(name, p.x + 4, p.y - 4);
    ctx.fillText(name, p.x + 4, p.y - 4);
  });
  ctx.restore();
}

function drawFeatureOutline(feature, color, width) {
  if (!feature?.geometry) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = width * (window.devicePixelRatio || 1);
  ctx.setLineDash([6 * (window.devicePixelRatio || 1), 4 * (window.devicePixelRatio || 1)]);
  if (feature.geometry.type === "Polygon") drawPolygonOutline(feature.geometry.coordinates);
  if (feature.geometry.type === "MultiPolygon") feature.geometry.coordinates.forEach(drawPolygonOutline);
  ctx.restore();
}

function drawPolygonOutline(rings) {
  const ring = rings[0];
  ctx.beginPath();
  ring.forEach((coord, idx) => {
    const p = screenPoint(coord);
    if (idx === 0) ctx.moveTo(p.x, p.y);
    else ctx.lineTo(p.x, p.y);
  });
  ctx.closePath();
  ctx.stroke();
}

function polygonCenter(geometry) {
  if (!geometry) return null;
  const coords = [];
  collectCoordinates(geometry, coords);
  if (!coords.length) return null;
  return [
    coords.reduce((sum, coord) => sum + coord[0], 0) / coords.length,
    coords.reduce((sum, coord) => sum + coord[1], 0) / coords.length
  ];
}

function hitTestFeature(world) {
  const coord = [
    world.x / projection.metersPerDegLon + projection.refLon,
    world.y / projection.metersPerDegLat + projection.refLat
  ];
  for (let i = data.units.length - 1; i >= 0; i -= 1) {
    const feature = data.units[i];
    if (pointInGeometry(coord, feature.geometry)) return feature;
  }
  return null;
}

function pointInGeometry(point, geometry) {
  if (!geometry) return false;
  if (geometry.type === "Polygon") return pointInPolygon(point, geometry.coordinates);
  if (geometry.type === "MultiPolygon") return geometry.coordinates.some((polygon) => pointInPolygon(point, polygon));
  return false;
}

function pointInPolygon(point, rings) {
  if (!rings.length || !pointInRing(point, rings[0])) return false;
  return !rings.slice(1).some((ring) => pointInRing(point, ring));
}

function pointInRing(point, ring) {
  let inside = false;
  const x = point[0];
  const y = point[1];
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0];
    const yi = ring[i][1];
    const xj = ring[j][0];
    const yj = ring[j][1];
    const intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function renderSearch(query) {
  const q = query.trim().toLowerCase();
  const matches = destinations
    .filter((item) => !q || `${item.label} ${item.meta}`.toLowerCase().includes(q))
    .slice(0, 24);
  resultList.innerHTML = "";
  matches.forEach((item) => {
    const button = document.createElement("button");
    button.className = "result-item";
    button.type = "button";
    button.innerHTML = `<span class="dot ${item.kind}"></span><span><span class="result-name"></span><span class="result-meta"></span></span>`;
    button.querySelector(".result-name").textContent = item.label;
    button.querySelector(".result-meta").textContent = item.meta;
    button.addEventListener("click", () => {
      toSelect.value = item.key;
      selectedFeature = item.feature;
      runRoute();
    });
    resultList.appendChild(button);
  });
}

routeBtn.addEventListener("click", runRoute);
swapBtn.addEventListener("click", () => {
  const from = fromSelect.value;
  fromSelect.value = toSelect.value;
  toSelect.value = from;
  runRoute();
});
fitBtn.addEventListener("click", fitToBounds);
fromSelect.addEventListener("change", runRoute);
toSelect.addEventListener("change", runRoute);
searchInput.addEventListener("input", (event) => renderSearch(event.target.value));
[edgesToggle, nodesToggle, labelsToggle].forEach((toggle) => toggle.addEventListener("change", draw));

canvas.addEventListener("mousedown", (event) => {
  dragging = true;
  dragStart = { x: event.clientX, y: event.clientY, panX: view.panX, panY: view.panY };
  canvas.classList.add("dragging");
});

window.addEventListener("mouseup", () => {
  dragging = false;
  canvas.classList.remove("dragging");
});

window.addEventListener("mousemove", (event) => {
  if (!dragging) return;
  const ratio = window.devicePixelRatio || 1;
  view.panX = dragStart.panX + (event.clientX - dragStart.x) * ratio;
  view.panY = dragStart.panY + (event.clientY - dragStart.y) * ratio;
  draw();
});

canvas.addEventListener("mousemove", (event) => {
  if (dragging) return;
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  hoverFeature = hitTestFeature(screenToWorld((event.clientX - rect.left) * ratio, (event.clientY - rect.top) * ratio));
  draw();
});

canvas.addEventListener("click", (event) => {
  if (!hoverFeature) return;
  const props = hoverFeature.properties || {};
  const key = `unit:${props.id}`;
  if (!destinationByKey.has(key)) return;
  toSelect.value = key;
  selectedFeature = hoverFeature;
  runRoute();
});

canvas.addEventListener("wheel", (event) => {
  event.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  const before = screenToWorld((event.clientX - rect.left) * ratio, (event.clientY - rect.top) * ratio);
  const factor = event.deltaY < 0 ? 1.14 : 0.88;
  view.scale = Math.min(Math.max(view.scale * factor, 0.5), 120);
  const after = screenToWorld((event.clientX - rect.left) * ratio, (event.clientY - rect.top) * ratio);
  view.panX += (after.x - before.x) * view.scale;
  view.panY -= (after.y - before.y) * view.scale;
  draw();
}, { passive: false });

window.addEventListener("resize", () => {
  resizeCanvas();
  fitToBounds();
});

boot().catch((error) => {
  console.error(error);
  statusText.textContent = error.message;
});
