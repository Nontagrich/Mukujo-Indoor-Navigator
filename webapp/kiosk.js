const API = {
  mapData: "/api/map-data",
  search: "/api/search",
  route: "/api/route",
  ask: "/api/ask"
};

const TEXT = {
  th: {
    venue: "Grand Quartier AI Kiosk",
    title: "AI Customer Service",
    subtitle: "ค้นหาร้าน ถามข้อมูล และนำทางในห้าง",
    searchLabel: "ค้นหาร้านหรือสถานที่",
    searchPlaceholder: "เช่น Sephora, ร้านอาหาร, ลิฟต์",
    searchButton: "ค้นหา",
    start: "จุดเริ่มต้น",
    destination: "ปลายทาง",
    routeButton: "แสดงเส้นทาง",
    results: "สถานที่",
    chatTitle: "ถาม Mukujo",
    chatPlaceholder: "เช่น พาไป Sephora",
    askButton: "ถาม",
    readyTitle: "พร้อมให้บริการ",
    readyMeta: "ค้นหาร้านหรือถามทางได้เลย",
    noResults: "ยังไม่พบสถานที่ที่ตรงกัน",
    routeUnavailable: "ยังหาเส้นทางไม่ได้",
    showRoute: "นำทาง",
    info: "ข้อมูล",
    notConnected: "พบข้อมูลแล้ว แต่ยังไม่มีจุดเชื่อมกับเส้นทางเดิน",
    quick: [
      ["หาร้านอาหาร", "ร้านอาหาร"],
      ["พาไป Sephora", "พาไป Sephora"],
      ["ลิฟต์อยู่ไหน", "ลิฟต์"],
      ["ทางเข้าออก", "ทางออก"]
    ],
    welcome: "สวัสดีครับ ผมช่วยค้นหาร้านและนำทางใน Grand Quartier ได้"
  },
  en: {
    venue: "Grand Quartier AI Kiosk",
    title: "AI Customer Service",
    subtitle: "Directory, mall info, and indoor routing",
    searchLabel: "Find a place",
    searchPlaceholder: "Try Sephora, food, elevator",
    searchButton: "Search",
    start: "Start",
    destination: "Destination",
    routeButton: "Show route",
    results: "Places",
    chatTitle: "Ask Mukujo",
    chatPlaceholder: "Try route to Sephora",
    askButton: "Ask",
    readyTitle: "Ready",
    readyMeta: "Search a place or ask for directions.",
    noResults: "No matching places yet.",
    routeUnavailable: "Route is not available yet.",
    showRoute: "Route",
    info: "Info",
    notConnected: "I found it, but it is not connected to the walking route yet.",
    quick: [
      ["Find food", "food"],
      ["Route to Sephora", "route to Sephora"],
      ["Elevator", "elevator"],
      ["Entrance", "entrance"]
    ],
    welcome: "Hi, I can help you find places and show indoor routes in Grand Quartier."
  }
};

const STYLE = {
  walkways: { fill: "#ffffff", stroke: "#aab4b5", lineWidth: 1.1 },
  corridors: { fill: "#efe4c3", stroke: "#9d8a55", lineWidth: 0.8, alpha: 0.88 },
  units: { fill: "#94a3a1", stroke: "#2f3f3b", lineWidth: 0.7, alpha: 0.96 },
  verticals: { fill: "#9bd0aa", stroke: "#315a3f", lineWidth: 1.2 },
  pois: { pointFill: "#dc2626", pointStroke: "#ffffff", pointRadius: 4 }
};

const canvas = document.getElementById("mapCanvas");
const ctx = canvas.getContext("2d");
const routeBanner = document.getElementById("routeBanner");
const routeTitle = document.getElementById("routeTitle");
const routeMeta = document.getElementById("routeMeta");
const fitBtn = document.getElementById("fitBtn");
const langThBtn = document.getElementById("langThBtn");
const langEnBtn = document.getElementById("langEnBtn");
const venueLabel = document.getElementById("venueLabel");
const assistantTitle = document.getElementById("assistantTitle");
const assistantSubtitle = document.getElementById("assistantSubtitle");
const searchLabel = document.getElementById("searchLabel");
const searchInput = document.getElementById("searchInput");
const searchBtn = document.getElementById("searchBtn");
const quickActions = document.getElementById("quickActions");
const fromLabel = document.getElementById("fromLabel");
const toLabel = document.getElementById("toLabel");
const fromSelect = document.getElementById("fromSelect");
const toSelect = document.getElementById("toSelect");
const routeBtn = document.getElementById("routeBtn");
const resultsTitle = document.getElementById("resultsTitle");
const resultList = document.getElementById("resultList");
const chatTitle = document.getElementById("chatTitle");
const chatLog = document.getElementById("chatLog");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const askBtn = document.getElementById("askBtn");

let language = "th";
let data = null;
let places = [];
let placeById = new Map();
let bounds = null;
let projection = null;
let activeRoute = null;
let selectedPlace = null;
let hoverFeature = null;
let view = { scale: 1, panX: 0, panY: 0 };
let dragging = false;
let dragStart = null;

function t(key) {
  return TEXT[language][key];
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(`Request failed: ${url}`);
  return response.json();
}

async function boot() {
  data = await fetchJson(API.mapData);
  places = data.places.filter((place) => place.can_route);
  placeById = new Map(data.places.map((place) => [place.id, place]));
  setupProjection();
  resizeCanvas();
  fillSelects();
  setLanguage("th");
  fitToBounds();
  renderResults(places.slice(0, 8));
  addMessage("assistant", t("welcome"));
  draw();
}

function setLanguage(nextLanguage) {
  language = nextLanguage;
  document.documentElement.lang = language;
  langThBtn.classList.toggle("active", language === "th");
  langEnBtn.classList.toggle("active", language === "en");
  venueLabel.textContent = t("venue");
  assistantTitle.textContent = t("title");
  assistantSubtitle.textContent = t("subtitle");
  searchLabel.textContent = t("searchLabel");
  searchInput.placeholder = t("searchPlaceholder");
  searchBtn.textContent = t("searchButton");
  fromLabel.textContent = t("start");
  toLabel.textContent = t("destination");
  routeBtn.textContent = t("routeButton");
  resultsTitle.textContent = t("results");
  chatTitle.textContent = t("chatTitle");
  chatInput.placeholder = t("chatPlaceholder");
  askBtn.textContent = t("askButton");
  if (!activeRoute) {
    routeTitle.textContent = t("readyTitle");
    routeMeta.textContent = t("readyMeta");
  }
  renderQuickActions();
}

function renderQuickActions() {
  quickActions.innerHTML = "";
  t("quick").forEach(([label, query]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", () => {
      searchInput.value = query;
      chatInput.value = query;
      askQuestion(query);
    });
    quickActions.appendChild(button);
  });
}

function fillSelects() {
  [fromSelect, toSelect].forEach((select) => {
    select.innerHTML = "";
    places.forEach((place) => {
      const option = document.createElement("option");
      option.value = place.id;
      option.textContent = place.name;
      select.appendChild(option);
    });
  });
  const defaultStart = data.default_start_id || places[0]?.id;
  const defaultDestination = places.find((place) => place.id !== defaultStart && !place.name.startsWith("Unnamed"))?.id || places[1]?.id;
  fromSelect.value = defaultStart;
  toSelect.value = defaultDestination || defaultStart;
}

function collectCoordinates(geometry, out) {
  if (!geometry) return;
  const type = geometry.type;
  const coords = geometry.coordinates;
  if (type === "Point") out.push(coords);
  else if (type === "LineString" || type === "MultiPoint") coords.forEach((coord) => out.push(coord));
  else if (type === "Polygon" || type === "MultiLineString") coords.flat(1).forEach((coord) => out.push(coord));
  else if (type === "MultiPolygon") coords.flat(2).forEach((coord) => out.push(coord));
  else if (type === "GeometryCollection") geometry.geometries.forEach((geom) => collectCoordinates(geom, out));
}

function setupProjection() {
  const coords = [];
  ["walkways", "corridors", "units", "pois", "verticals", "nodes", "edges"].forEach((key) => {
    (data[key]?.features || []).forEach((feature) => collectCoordinates(feature.geometry, coords));
  });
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

function screenPoint(coord) {
  return worldToScreen(project(coord));
}

function resizeCanvas() {
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(rect.width * ratio));
  canvas.height = Math.max(1, Math.floor(rect.height * ratio));
  ctx.setTransform(1, 0, 0, 1, 0, 0);
}

function fitToBounds() {
  const width = bounds.maxX - bounds.minX;
  const height = bounds.maxY - bounds.minY;
  view.scale = Math.min((canvas.width * 0.86) / width, (canvas.height * 0.86) / height);
  view.panX = -((bounds.minX + bounds.maxX) / 2) * view.scale;
  view.panY = ((bounds.minY + bounds.maxY) / 2) * view.scale;
  draw();
}

function centerRoute(route) {
  const points = route.line_groups.flat().map(project);
  if (!points.length) return;
  const minX = Math.min(...points.map((p) => p.x));
  const maxX = Math.max(...points.map((p) => p.x));
  const minY = Math.min(...points.map((p) => p.y));
  const maxY = Math.max(...points.map((p) => p.y));
  const width = Math.max(10, maxX - minX);
  const height = Math.max(10, maxY - minY);
  view.scale = Math.min(Math.max(Math.min((canvas.width * 0.72) / width, (canvas.height * 0.72) / height), 1), 80);
  view.panX = -((minX + maxX) / 2) * view.scale;
  view.panY = ((minY + maxY) / 2) * view.scale;
}

function draw() {
  if (!data) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#eef2ef";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  drawFeatures(data.walkways.features, STYLE.walkways);
  drawFeatures(data.corridors.features, STYLE.corridors);
  drawFeatures(data.units.features, STYLE.units);
  drawFeatures(data.verticals.features, STYLE.verticals);
  drawFeatures(data.pois.features, STYLE.pois);
  if (activeRoute) drawRoute(activeRoute);
  if (selectedPlace) drawPlaceMarker(selectedPlace, "#2563eb", 7);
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
  if (geometry.type === "Polygon") drawPolygon(geometry.coordinates, style);
  else if (geometry.type === "MultiPolygon") geometry.coordinates.forEach((polygon) => drawPolygon(polygon, style));
  else if (geometry.type === "Point") {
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
  ctx.lineWidth = style.lineWidth * (window.devicePixelRatio || 1);
  ctx.fill("evenodd");
  ctx.stroke();
}

function drawRoute(route) {
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  route.line_groups.forEach((coords) => {
    drawLine(coords, "rgba(255,255,255,0.96)", 10);
    drawLine(coords, "#dc2626", 5);
  });
  ctx.restore();
  if (route.line_groups.length) {
    drawMarker(route.line_groups[0][0], "#0f766e", 8);
    const lastGroup = route.line_groups[route.line_groups.length - 1];
    drawMarker(lastGroup[lastGroup.length - 1], "#dc2626", 8);
  }
}

function drawLine(coords, stroke, width) {
  if (!coords || coords.length < 2) return;
  ctx.beginPath();
  coords.forEach((coord, idx) => {
    const p = screenPoint(coord);
    if (idx === 0) ctx.moveTo(p.x, p.y);
    else ctx.lineTo(p.x, p.y);
  });
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width * (window.devicePixelRatio || 1);
  ctx.stroke();
}

function drawCircle(x, y, radius, fill, stroke) {
  const r = radius * (window.devicePixelRatio || 1);
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.4 * (window.devicePixelRatio || 1);
  ctx.fill();
  ctx.stroke();
}

function drawMarker(coord, color, radius) {
  const p = screenPoint(coord);
  drawCircle(p.x, p.y, radius, color, "#ffffff");
}

function drawPlaceMarker(place, color, radius) {
  if (place.center) drawMarker(place.center, color, radius);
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

function hitTestFeature(world) {
  const coord = [
    world.x / projection.metersPerDegLon + projection.refLon,
    world.y / projection.metersPerDegLat + projection.refLat
  ];
  for (let i = data.units.features.length - 1; i >= 0; i -= 1) {
    const feature = data.units.features[i];
    if (pointInGeometry(coord, feature.geometry)) return feature;
  }
  return null;
}

function renderResults(items) {
  resultList.innerHTML = "";
  if (!items.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = t("noResults");
    resultList.appendChild(empty);
    return;
  }
  items.forEach((place) => {
    const row = document.createElement("button");
    row.className = "result-item";
    row.type = "button";
    row.innerHTML = `
      <span class="result-dot ${place.kind}"></span>
      <span>
        <span class="result-name"></span>
        <span class="result-meta"></span>
      </span>
      <span class="route-chip"></span>
    `;
    row.querySelector(".result-name").textContent = place.name;
    row.querySelector(".result-meta").textContent = `${place.category} - floor ${place.level}`;
    row.querySelector(".route-chip").textContent = place.can_route ? t("showRoute") : t("info");
    row.addEventListener("click", () => {
      selectDestination(place.id);
      if (place.can_route) {
        runRoute();
      } else {
        activeRoute = null;
        routeTitle.textContent = place.name;
        routeMeta.textContent = t("notConnected");
        draw();
      }
    });
    resultList.appendChild(row);
  });
}

function selectDestination(placeId) {
  const place = placeById.get(placeId);
  if (!place) return;
  selectedPlace = place;
  if (place.can_route) toSelect.value = place.id;
  draw();
}

async function runSearch(query) {
  const searchQuery = query ?? searchInput.value;
  const params = new URLSearchParams({ q: searchQuery, limit: "8" });
  const result = await fetchJson(`${API.search}?${params.toString()}`);
  renderResults(result.results || []);
  if (result.results?.[0]) selectDestination(result.results[0].id);
}

async function runRoute() {
  const payload = { from_id: fromSelect.value, to_id: toSelect.value, language };
  const route = await fetchJson(API.route, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (route.status !== "ok") {
    activeRoute = null;
    routeTitle.textContent = t("routeUnavailable");
    routeMeta.textContent = route.message || "";
    draw();
    return;
  }
  activeRoute = route;
  selectedPlace = route.to;
  routeTitle.textContent = `${route.from.name} -> ${route.to.name}`;
  routeMeta.textContent = route.description.summary;
  centerRoute(route);
  draw();
}

function addMessage(role, text) {
  const message = document.createElement("div");
  message.className = `message ${role}`;
  message.textContent = text;
  chatLog.appendChild(message);
  chatLog.scrollTop = chatLog.scrollHeight;
}

async function askQuestion(text) {
  const question = text.trim();
  if (!question) return;
  addMessage("user", question);
  const response = await fetchJson(API.ask, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: question, language, current_place_id: fromSelect.value })
  });
  addMessage("assistant", response.answer_text || t("noResults"));
  if (response.places?.length) {
    renderResults(response.places);
    selectDestination(response.places[0].id);
    if (response.places[0].can_route) toSelect.value = response.places[0].id;
  }
  if (response.route?.status === "ok") {
    activeRoute = response.route;
    routeTitle.textContent = `${response.route.from.name} -> ${response.route.to.name}`;
    routeMeta.textContent = response.route.description.summary;
    centerRoute(activeRoute);
  }
  draw();
}

searchBtn.addEventListener("click", () => runSearch());
searchInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") runSearch();
});
routeBtn.addEventListener("click", runRoute);
fromSelect.addEventListener("change", () => {
  activeRoute = null;
  draw();
});
toSelect.addEventListener("change", () => selectDestination(toSelect.value));
fitBtn.addEventListener("click", fitToBounds);
langThBtn.addEventListener("click", () => setLanguage("th"));
langEnBtn.addEventListener("click", () => setLanguage("en"));

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = chatInput.value;
  chatInput.value = "";
  askQuestion(text).catch((error) => addMessage("assistant", error.message));
});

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

canvas.addEventListener("click", () => {
  if (!hoverFeature) return;
  const id = hoverFeature.properties?.id;
  if (id && placeById.has(id)) {
    selectDestination(id);
    runRoute();
  }
});

canvas.addEventListener("wheel", (event) => {
  event.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  const before = screenToWorld((event.clientX - rect.left) * ratio, (event.clientY - rect.top) * ratio);
  view.scale = Math.min(Math.max(view.scale * (event.deltaY < 0 ? 1.14 : 0.88), 0.5), 130);
  const after = screenToWorld((event.clientX - rect.left) * ratio, (event.clientY - rect.top) * ratio);
  view.panX += (after.x - before.x) * view.scale;
  view.panY -= (after.y - before.y) * view.scale;
  draw();
}, { passive: false });

window.addEventListener("resize", () => {
  resizeCanvas();
  if (activeRoute) centerRoute(activeRoute);
  else fitToBounds();
  draw();
});

boot().catch((error) => {
  console.error(error);
  routeTitle.textContent = "Error";
  routeMeta.textContent = error.message;
});
