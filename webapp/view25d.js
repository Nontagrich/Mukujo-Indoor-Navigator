import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const DATA_PATHS = {
  walkways: "../data_processed/walkways.geojson",
  corridors: "../data_processed/corridors.geojson",
  units: "../data_processed/units.geojson",
  pois: "../data_processed/pois.geojson",
  verticals: "../data_processed/vertical_connectors.geojson",
  nodes: "../data_routing/routing_nodes.geojson",
  edges: "../data_routing/routing_edges.geojson"
};

const STYLE = {
  walkways: { color: 0xffffff, edge: 0xb4c0bd, height: 0.08 },
  corridors: { color: 0xeadfbe, edge: 0xbba56d, height: 0.25 },
  units: { color: 0x899798, edge: 0x4f5c5d, height: 4.0 },
  verticals: { color: 0x1b8f76, edge: 0x0f5b4d, height: 4.0 },
  pois: { color: 0xef4444, edge: 0x991b1b, height: 0.5 }
};

const canvas = document.getElementById("sceneCanvas");
const statusText = document.getElementById("statusText");
const polygonCount = document.getElementById("polygonCount");
const routeCount = document.getElementById("routeCount");
const heightScaleInput = document.getElementById("heightScale");
const heightValue = document.getElementById("heightValue");

const toggles = {
  units: document.getElementById("unitsToggle"),
  walkways: document.getElementById("walkwaysToggle"),
  corridors: document.getElementById("corridorsToggle"),
  routes: document.getElementById("routesToggle"),
  nodes: document.getElementById("nodesToggle")
};

let data = {};
let projection = null;
let scene;
let camera;
let renderer;
let controls;
let groups = {};
let sourceMeshes = [];
let nodeMaterialCache = new Map();
let animationFrame = null;

function loadJson(path) {
  return fetch(path).then((response) => {
    if (!response.ok) throw new Error(`Cannot load ${path}`);
    return response.json();
  });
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
  projection = { refLon, refLat, metersPerDegLat, metersPerDegLon, minLon, maxLon, minLat, maxLat };
}

function project(coord) {
  return new THREE.Vector2(
    (coord[0] - projection.refLon) * projection.metersPerDegLon,
    (coord[1] - projection.refLat) * projection.metersPerDegLat
  );
}

function polygonRings(geometry) {
  if (!geometry) return [];
  if (geometry.type === "Polygon") return [geometry.coordinates];
  if (geometry.type === "MultiPolygon") return geometry.coordinates;
  return [];
}

function signedArea(points) {
  let area = 0;
  for (let idx = 0; idx < points.length; idx += 1) {
    const current = points[idx];
    const next = points[(idx + 1) % points.length];
    area += current.x * next.y - next.x * current.y;
  }
  return area / 2;
}

function shapeFromRings(rings) {
  if (!rings.length || rings[0].length < 4) return null;
  let outer = rings[0].map(project);
  if (signedArea(outer) < 0) outer = outer.reverse();
  const shape = new THREE.Shape(outer);

  rings.slice(1).forEach((ring) => {
    if (ring.length < 4) return;
    let holePoints = ring.map(project);
    if (signedArea(holePoints) > 0) holePoints = holePoints.reverse();
    shape.holes.push(new THREE.Path(holePoints));
  });
  return shape;
}

function layerHeight(feature, fallback) {
  const raw = Number(feature.properties?.extrude_height);
  return Number.isFinite(raw) && raw > 0 ? raw : fallback;
}

function makeMaterial(color, opacity = 1) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: 0.78,
    metalness: 0.02,
    transparent: opacity < 1,
    opacity,
    side: THREE.DoubleSide
  });
}

function addExtrudedLayer(key, features, options) {
  const group = groups[key];
  const material = makeMaterial(options.color, key === "walkways" ? 0.96 : 1);
  const lineMaterial = new THREE.LineBasicMaterial({ color: options.edge, transparent: true, opacity: 0.55 });
  let count = 0;

  features.forEach((feature) => {
    polygonRings(feature.geometry).forEach((rings) => {
      const shape = shapeFromRings(rings);
      if (!shape) return;
      const height = layerHeight(feature, options.height);
      const geometry = new THREE.ExtrudeGeometry(shape, {
        depth: height,
        bevelEnabled: false,
        curveSegments: 1
      });
      geometry.rotateX(-Math.PI / 2);
      const mesh = new THREE.Mesh(geometry, material);
      mesh.userData.baseHeight = height;
      mesh.userData.layer = key;
      group.add(mesh);
      sourceMeshes.push(mesh);

      const edgeGeometry = new THREE.EdgesGeometry(geometry);
      const edgeMesh = new THREE.LineSegments(edgeGeometry, lineMaterial);
      edgeMesh.userData.baseHeight = height;
      edgeMesh.userData.layer = key;
      group.add(edgeMesh);
      sourceMeshes.push(edgeMesh);
      count += 1;
    });
  });

  return count;
}

function addPointMarker(coord, radius, color, group, z = 0.35) {
  const position = project(coord);
  const key = `${color}:${radius}`;
  if (!nodeMaterialCache.has(key)) {
    nodeMaterialCache.set(key, new THREE.MeshStandardMaterial({ color, roughness: 0.45 }));
  }
  const geometry = new THREE.SphereGeometry(radius, 12, 8);
  const marker = new THREE.Mesh(geometry, nodeMaterialCache.get(key));
  marker.position.set(position.x, z, -position.y);
  group.add(marker);
}

function addRoutes() {
  const routeGroup = groups.routes;
  const routeMaterial = new THREE.LineBasicMaterial({ color: 0x0877ff, transparent: true, opacity: 0.85 });
  const entranceMaterial = new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.55 });

  data.edges.forEach((edge) => {
    const coords = edge.geometry?.coordinates || [];
    if (coords.length < 2) return;
    const points = coords.map((coord) => {
      const projected = project(coord);
      return new THREE.Vector3(projected.x, 0.28, -projected.y);
    });
    const geometry = new THREE.BufferGeometry().setFromPoints(points);
    const material = edge.properties?.type === "unit_entrance" ? entranceMaterial : routeMaterial;
    routeGroup.add(new THREE.Line(geometry, material));
  });

  const nodesGroup = groups.nodes;
  data.nodes.forEach((node) => {
    const type = node.properties?.type;
    if (type === "walkway_node") {
      addPointMarker(node.geometry.coordinates, 0.45, 0x0877ff, nodesGroup, 0.5);
    } else if (type === "unit_inside_node") {
      addPointMarker(node.geometry.coordinates, 0.36, 0x8b5cf6, nodesGroup, 0.75);
    }
  });
}

function setupScene() {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0xeef2f0);
  renderer.shadowMap.enabled = true;

  scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0xeef2f0, 180, 520);

  camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1500);
  camera.position.set(0, 170, 210);

  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxPolarAngle = Math.PI * 0.48;
  controls.minDistance = 40;
  controls.maxDistance = 420;

  const hemi = new THREE.HemisphereLight(0xffffff, 0xb9c3c1, 1.9);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffffff, 2.2);
  sun.position.set(-80, 140, 70);
  scene.add(sun);

  groups = {
    walkways: new THREE.Group(),
    corridors: new THREE.Group(),
    units: new THREE.Group(),
    verticals: new THREE.Group(),
    routes: new THREE.Group(),
    nodes: new THREE.Group()
  };
  Object.values(groups).forEach((group) => scene.add(group));
}

function buildScene() {
  let polygons = 0;
  polygons += addExtrudedLayer("walkways", data.walkways, STYLE.walkways);
  polygons += addExtrudedLayer("corridors", data.corridors, STYLE.corridors);
  polygons += addExtrudedLayer("units", data.units, STYLE.units);
  polygons += addExtrudedLayer("verticals", data.verticals, STYLE.verticals);
  addRoutes();

  polygonCount.textContent = String(polygons);
  routeCount.textContent = String(data.edges.length);
  applyHeightScale();
  applyToggles();
  fitCamera();
}

function fitCamera() {
  const width = (projection.maxLon - projection.minLon) * projection.metersPerDegLon;
  const height = (projection.maxLat - projection.minLat) * projection.metersPerDegLat;
  const span = Math.max(width, height);
  camera.position.set(0, span * 0.85, span * 1.1);
  controls.target.set(0, 0, 0);
  controls.update();
}

function applyHeightScale() {
  const scale = Number(heightScaleInput.value);
  heightValue.textContent = `${scale.toFixed(2).replace(/\.00$/, "")}x`;
  sourceMeshes.forEach((object) => {
    object.scale.y = scale;
  });
}

function applyToggles() {
  groups.units.visible = toggles.units.checked;
  groups.walkways.visible = toggles.walkways.checked;
  groups.corridors.visible = toggles.corridors.checked;
  groups.verticals.visible = toggles.units.checked;
  groups.routes.visible = toggles.routes.checked;
  groups.nodes.visible = toggles.nodes.checked;
}

function resize() {
  const rect = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(rect.width, rect.height, false);
  camera.aspect = rect.width / Math.max(1, rect.height);
  camera.updateProjectionMatrix();
}

function animate() {
  controls.update();
  renderer.render(scene, camera);
  animationFrame = requestAnimationFrame(animate);
}

async function boot() {
  try {
    statusText.textContent = "Loading";
    const entries = await Promise.all(
      Object.entries(DATA_PATHS).map(([key, path]) => loadJson(path).then((json) => [key, json.features || []]))
    );
    data = Object.fromEntries(entries);
    setupProjection();
    setupScene();
    buildScene();
    resize();
    window.addEventListener("resize", resize);
    Object.values(toggles).forEach((toggle) => toggle.addEventListener("change", applyToggles));
    heightScaleInput.addEventListener("input", applyHeightScale);
    statusText.textContent = "Ready";
    animate();
  } catch (error) {
    statusText.textContent = "Error";
    console.error(error);
  }
}

boot();

window.addEventListener("beforeunload", () => {
  if (animationFrame) cancelAnimationFrame(animationFrame);
});
