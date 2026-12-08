import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

// Light gradient theme (2026-07-09): walkway/corridor/unit/vertical colors pulled from the
// blue -> violet -> pink swatch palette used across the CSS. Highlight-polygon and
// routing-path colors (below / in setRoute, addRouteArrows) are deliberately left untouched
// per the user's request, so they stay distinct against the retheme.
export const LAYER_STYLE = {
  walkways: { color: 0xc7cef2, edge: 0x8f96c8, height: 0.08, opacity: 0.98 },
  corridors: { color: 0xf1ddf0, edge: 0xc99fc4, height: 0.22, opacity: 0.92 },
  units: { color: 0x3a8fdc, edge: 0x1c5aa0, height: 3.8, opacity: 1 },
  facilityUnits: { color: 0x14b8a6, edge: 0x0f766e, height: 3.8, opacity: 1 },
  unnamedUnits: { color: 0x3a3560, edge: 0x241f47, height: 3.8, opacity: 1 },
  verticals: { color: 0x8a6cd8, edge: 0x4a3570, height: 4.2, opacity: 1 }
};

export const SELECTED_DESTINATION_COLOR = 0xe31262;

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

export function makeProjection(data) {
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
  return { minLon, maxLon, minLat, maxLat, refLon, refLat, metersPerDegLat, metersPerDegLon };
}

export function createMapRenderer(canvas, data, options = {}) {
  const projection = makeProjection(data);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0xf2f1fa);

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0xf2f1fa, 180, 560);

  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 1500);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 35;
  controls.maxDistance = 430;

  // Smooth camera transitions for "routing" (zoom to the path) and "unrouting" (zoom back
  // out) instead of an instant cut — driven from the render loop each frame.
  const cameraTween = { active: false, fromPos: new THREE.Vector3(), toPos: new THREE.Vector3(), fromTarget: new THREE.Vector3(), toTarget: new THREE.Vector3(), start: 0, duration: 700 };
  const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

  function flyTo(position, target, duration = cameraTween.duration) {
    cameraTween.fromPos.copy(camera.position);
    cameraTween.toPos.copy(position);
    cameraTween.fromTarget.copy(controls.target);
    cameraTween.toTarget.copy(target);
    cameraTween.start = performance.now();
    cameraTween.duration = duration;
    cameraTween.active = true;
  }

  function updateCameraTween() {
    if (!cameraTween.active) return;
    const elapsed = performance.now() - cameraTween.start;
    const progress = Math.min(1, elapsed / cameraTween.duration);
    const eased = easeInOutCubic(progress);
    camera.position.lerpVectors(cameraTween.fromPos, cameraTween.toPos, eased);
    controls.target.lerpVectors(cameraTween.fromTarget, cameraTween.toTarget, eased);
    if (progress >= 1) cameraTween.active = false;
  }

  const hemi = new THREE.HemisphereLight(0xffffff, 0xc7c2e0, 2.1);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffffff, 2.0);
  sun.position.set(-70, 140, 80);
  scene.add(sun);

  const groups = {
    walkways: new THREE.Group(),
    corridors: new THREE.Group(),
    units: new THREE.Group(),
    verticals: new THREE.Group(),
    route: new THREE.Group(),
    markers: new THREE.Group(),
    selection: new THREE.Group()
  };
  Object.values(groups).forEach((group) => scene.add(group));
  const unitFeaturesById = new Map((data.units.features || []).map((feature) => [feature.properties?.id, feature]));
  const placesById = new Map((data.places || []).map((place) => [place.id, place]));
  const clickableMeshes = [];
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let pointerDown = null;

  function project(coord) {
    return new THREE.Vector2(
      (coord[0] - projection.refLon) * projection.metersPerDegLon,
      (coord[1] - projection.refLat) * projection.metersPerDegLat
    );
  }

  function vector3(coord, z = 0.6) {
    const point = project(coord);
    return new THREE.Vector3(point.x, z, -point.y);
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

  function addExtrudedLayer(key, features, style) {
    const material = new THREE.MeshStandardMaterial({
      color: style.color,
      roughness: 0.8,
      metalness: 0.02,
      transparent: style.opacity < 1,
      opacity: style.opacity,
      side: THREE.DoubleSide
    });
    const edgeMaterial = new THREE.LineBasicMaterial({ color: style.edge, transparent: true, opacity: 0.5 });
    features.forEach((feature) => {
      polygonRings(feature.geometry).forEach((rings) => {
        const shape = shapeFromRings(rings);
        if (!shape) return;
        const rawHeight = Number(feature.properties?.extrude_height);
        const height = Number.isFinite(rawHeight) && rawHeight > 0 ? rawHeight : style.height;
        const geometry = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false, curveSegments: 1 });
        geometry.rotateX(-Math.PI / 2);
        const mesh = new THREE.Mesh(geometry, material);
        const place = key === "units" ? placesById.get(feature.properties?.id) : null;
        if (place?.can_route) {
          mesh.userData.placeId = place.id;
          clickableMeshes.push(mesh);
        }
        groups[key].add(mesh);
        const edgeGeometry = new THREE.EdgesGeometry(geometry);
        groups[key].add(new THREE.LineSegments(edgeGeometry, edgeMaterial));
      });
    });
  }

  function addExtrudedFeature(group, feature, style) {
    const material = new THREE.MeshStandardMaterial({
      color: style.color,
      roughness: 0.65,
      metalness: 0.02,
      transparent: style.opacity < 1,
      opacity: style.opacity,
      side: THREE.DoubleSide,
      emissive: style.emissive || 0x000000,
      emissiveIntensity: style.emissiveIntensity || 0
    });
    const edgeMaterial = new THREE.LineBasicMaterial({ color: style.edge, transparent: true, opacity: 0.72 });
    polygonRings(feature.geometry).forEach((rings) => {
      const shape = shapeFromRings(rings);
      if (!shape) return;
      const rawHeight = Number(feature.properties?.extrude_height);
      const height = Number.isFinite(rawHeight) && rawHeight > 0 ? rawHeight + 0.28 : style.height;
      const geometry = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false, curveSegments: 1 });
      geometry.rotateX(-Math.PI / 2);
      const mesh = new THREE.Mesh(geometry, material);
      group.add(mesh);
      group.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry), edgeMaterial));
    });
  }

  function makeLabelSprite(text) {
    const ratio = window.devicePixelRatio || 1;
    const canvas2d = document.createElement("canvas");
    const context = canvas2d.getContext("2d");
    const fontSize = 20;
    context.font = `800 ${fontSize}px Inter, Segoe UI, sans-serif`;
    const metrics = context.measureText(text);
    const width = Math.ceil(Math.min(Math.max(metrics.width + 36, 116), 330));
    const height = 46;
    canvas2d.width = width * ratio;
    canvas2d.height = height * ratio;
    context.scale(ratio, ratio);
    context.font = `800 ${fontSize}px Inter, Segoe UI, sans-serif`;
    context.textBaseline = "middle";
    context.fillStyle = "rgba(255,255,255,0.96)";
    roundRect(context, 0, 0, width, height, 9);
    context.fill();
    context.strokeStyle = "rgba(227,18,98,0.48)";
    context.lineWidth = 2;
    roundRect(context, 1, 1, width - 2, height - 2, 9);
    context.stroke();
    context.fillStyle = "#e31262";
    context.fillText(text, 18, height / 2);
    const texture = new THREE.CanvasTexture(canvas2d);
    texture.colorSpace = THREE.SRGBColorSpace;
    const sprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: texture,
        transparent: true,
        depthTest: false,
        depthWrite: false
      })
    );
    sprite.renderOrder = 1000;
    sprite.scale.set(width / 11, height / 11, 1);
    return sprite;
  }

  function roundRect(context, x, y, width, height, radius) {
    context.beginPath();
    context.moveTo(x + radius, y);
    context.arcTo(x + width, y, x + width, y + height, radius);
    context.arcTo(x + width, y + height, x, y + height, radius);
    context.arcTo(x, y + height, x, y, radius);
    context.arcTo(x, y, x + width, y, radius);
    context.closePath();
  }

  function highlightDestination(place) {
    clearGroup(groups.selection);
    const feature = unitFeaturesById.get(place?.id);
    if (!feature) return;
    addExtrudedFeature(groups.selection, feature, {
      color: SELECTED_DESTINATION_COLOR,
      edge: 0x7f0a37,
      height: 4.1,
      opacity: 1,
      emissive: SELECTED_DESTINATION_COLOR,
      emissiveIntensity: 0.18
    });
    if (place.center) {
      const label = makeLabelSprite(place.name);
      const position = vector3(place.center, 8.4);
      label.position.copy(position);
      groups.selection.add(label);
    }
  }

  function addPoint(coord, radius, color, z = 1.2) {
    const mesh = new THREE.Mesh(
      new THREE.SphereGeometry(radius, 16, 10),
      new THREE.MeshStandardMaterial({ color, roughness: 0.35, emissive: color, emissiveIntensity: 0.18 })
    );
    mesh.position.copy(vector3(coord, z));
    groups.markers.add(mesh);
    return mesh;
  }

  function clearGroup(group) {
    group.traverse((child) => {
      if (child.geometry) child.geometry.dispose();
      if (child.material) {
        if (Array.isArray(child.material)) child.material.forEach((item) => item.dispose());
        else child.material.dispose();
      }
    });
    group.clear();
  }

  function buildBaseMap() {
    addExtrudedLayer("walkways", data.walkways.features, LAYER_STYLE.walkways);
    addExtrudedLayer("corridors", data.corridors.features, LAYER_STYLE.corridors);
    const units = data.units.features || [];
    const isFacilityUnit = (feature) => placesById.get(feature.properties?.id)?.kind === "facility";
    const facilityUnits = units.filter(isFacilityUnit);
    const visibleUnits = units.filter((feature) => !feature.properties?.routing_excluded && !isFacilityUnit(feature));
    const unnamedUnits = units.filter((feature) => feature.properties?.routing_excluded && !isFacilityUnit(feature));
    addExtrudedLayer("units", visibleUnits, LAYER_STYLE.units);
    addExtrudedLayer("units", facilityUnits, LAYER_STYLE.facilityUnits);
    addExtrudedLayer("units", unnamedUnits, LAYER_STYLE.unnamedUnits);
    addExtrudedLayer("verticals", data.verticals.features, LAYER_STYLE.verticals);
    (data.pois.features || []).forEach((feature) => addPoint(feature.geometry.coordinates, 0.45, 0x8a6cd8, 1.0));
  }

  let routeVectors = [];
  let routeArrows = [];

  function routeDistance(points) {
    let total = 0;
    for (let index = 0; index < points.length - 1; index += 1) {
      total += points[index].distanceTo(points[index + 1]);
    }
    return total;
  }

  function sampleRoute(points, targetDistance) {
    let walked = 0;
    for (let index = 0; index < points.length - 1; index += 1) {
      const start = points[index];
      const end = points[index + 1];
      const segmentLength = start.distanceTo(end);
      if (segmentLength <= 0.001) continue;
      if (walked + segmentLength >= targetDistance) {
        const progress = (targetDistance - walked) / segmentLength;
        const position = start.clone().lerp(end, progress);
        const direction = end.clone().sub(start).normalize();
        return { position, direction };
      }
      walked += segmentLength;
    }
    const last = points[points.length - 1]?.clone();
    const beforeLast = points[points.length - 2]?.clone();
    if (!last || !beforeLast) return null;
    return { position: last, direction: last.clone().sub(beforeLast).normalize() };
  }

  function makeArrowGeometry(scale = 1) {
    const geometry = new THREE.BufferGeometry();
    const vertices = new Float32Array([
      0, 0, 1.48 * scale,
      -0.72 * scale, 0, -0.82 * scale,
      0.72 * scale, 0, -0.82 * scale
    ]);
    geometry.setAttribute("position", new THREE.BufferAttribute(vertices, 3));
    geometry.setIndex([0, 1, 2]);
    geometry.computeVertexNormals();
    return geometry;
  }

  function addRouteArrows(points) {
    routeArrows = [];
    const total = routeDistance(points);
    if (total <= 0) return;
    const arrowGeometry = makeArrowGeometry(1.8);
    const glowGeometry = makeArrowGeometry(1.75);
    const startSample = sampleRoute(points, 0);
    if (!startSample) return;

    const glow = new THREE.Mesh(
      glowGeometry,
      new THREE.MeshBasicMaterial({
        color: 0xff6b5f,
        transparent: true,
        opacity: 0.26,
        side: THREE.DoubleSide,
        depthWrite: false
      })
    );
    const arrow = new THREE.Mesh(
      arrowGeometry,
      new THREE.MeshBasicMaterial({
        color: 0xff2f2f,
        transparent: true,
        opacity: 0.94,
        side: THREE.DoubleSide,
        depthWrite: false
      })
    );
    [glow, arrow].forEach((mesh) => {
      mesh.position.copy(startSample.position);
      mesh.position.y = 1.75;
      mesh.rotation.y = Math.atan2(startSample.direction.x, startSample.direction.z);
      groups.route.add(mesh);
    });
    routeArrows.push({ arrow, glow, totalDistance: total });
  }

  // Fades the route line in from transparent instead of popping in at full opacity.
  const routeFade = { entries: [], start: 0, duration: 450 };

  function updateRouteFadeIn() {
    if (!routeFade.entries.length) return;
    const progress = Math.min(1, (performance.now() - routeFade.start) / routeFade.duration);
    routeFade.entries.forEach(({ material, target }) => {
      material.opacity = target * progress;
    });
    if (progress >= 1) {
      // `transparent: true` (needed mid-fade) changes Three.js's blending/fog behavior even
      // at opacity 1 — restore fully-opaque rendering for solid (target 1) materials once
      // settled so the route looks exactly as vivid as the non-animated version did.
      routeFade.entries.forEach(({ material, target }) => {
        if (target >= 1) material.transparent = false;
      });
      routeFade.entries = [];
    }
  }

  function setRoute(route) {
    clearGroup(groups.route);
    routeVectors = [];
    routeFade.entries = [];
    if (!route?.line_groups?.length) return;

    route.line_groups.forEach((coords) => {
      const points = coords.map((coord) => vector3(coord, 0.7));
      routeVectors.push(...points);
      if (points.length < 2) return;
      const curve = new THREE.CatmullRomCurve3(points, false, "centripetal", 0.2);
      const glow = new THREE.Mesh(
        new THREE.TubeGeometry(curve, Math.max(6, points.length * 6), 0.72, 12, false),
        new THREE.MeshBasicMaterial({ color: 0xff6b5f, transparent: true, opacity: 0 })
      );
      const core = new THREE.Mesh(
        new THREE.TubeGeometry(curve, Math.max(6, points.length * 6), 0.32, 12, false),
        new THREE.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.35, emissive: 0xdc2626, emissiveIntensity: 0.35, transparent: true, opacity: 0 })
      );
      groups.route.add(glow, core);
      routeFade.entries.push({ material: glow.material, target: 0.28 }, { material: core.material, target: 1 });
    });
    routeFade.start = performance.now();

    if (routeVectors.length) {
      addRouteArrows(routeVectors);
      fitToPoints(routeVectors);
    }
  }

  // --- Route walk-through: a glowing walker travels the route while the camera chases it,
  // giving the visitor a first-person-ish preview of the actual walk. ---
  const walkthrough = { active: false, start: 0, duration: 0, total: 0, group: null, ring: null, onDone: null };

  function makeWalker() {
    const group = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.CapsuleGeometry(0.85, 0.9, 6, 14),
      new THREE.MeshStandardMaterial({ color: 0x8a6cd8, roughness: 0.3, emissive: 0x8a6cd8, emissiveIntensity: 0.55 })
    );
    body.position.y = 1.5;
    const face = new THREE.Mesh(new THREE.SphereGeometry(0.34, 12, 10), new THREE.MeshBasicMaterial({ color: 0x8de8f5 }));
    face.position.set(0, 1.85, 0.62);
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(1.1, 1.75, 36),
      new THREE.MeshBasicMaterial({ color: 0x8a6cd8, transparent: true, opacity: 0.5, side: THREE.DoubleSide, depthWrite: false })
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.25;
    group.add(body, face, ring);
    return { group, ring };
  }

  function startWalkthrough({ onDone } = {}) {
    if (!routeVectors.length) return false;
    stopWalkthrough();
    const total = routeDistance(routeVectors);
    if (total <= 0) return false;
    const walker = makeWalker();
    groups.route.add(walker.group);
    walkthrough.active = true;
    walkthrough.start = performance.now();
    // Cinematic pace, not real walking speed: ~12 m/s, clamped so short routes still get a
    // readable fly-along and long ones don't hold the kiosk hostage.
    walkthrough.duration = Math.min(18000, Math.max(6000, (total / 12) * 1000));
    walkthrough.total = total;
    walkthrough.group = walker.group;
    walkthrough.ring = walker.ring;
    walkthrough.onDone = onDone || null;
    cameraTween.active = false;
    controls.enabled = false;
    // The looping route arrow would fight the walker for attention — hide it for the ride.
    routeArrows.forEach(({ arrow, glow }) => {
      arrow.material.opacity = 0;
      glow.material.opacity = 0;
    });
    return true;
  }

  function stopWalkthrough() {
    if (walkthrough.group) {
      groups.route.remove(walkthrough.group);
      walkthrough.group.traverse((child) => {
        if (child.geometry) child.geometry.dispose();
        if (child.material) child.material.dispose();
      });
    }
    walkthrough.group = null;
    walkthrough.ring = null;
    walkthrough.active = false;
    walkthrough.onDone = null;
    controls.enabled = true;
  }

  function updateWalkthrough() {
    if (!walkthrough.active || !walkthrough.group) return;
    const progress = Math.min(1, (performance.now() - walkthrough.start) / walkthrough.duration);
    const distance = easeInOutCubic(progress) * walkthrough.total;
    const sample = sampleRoute(routeVectors, distance);
    if (!sample) return;
    const pos = sample.position;
    walkthrough.group.position.set(pos.x, 0, pos.z);
    walkthrough.group.rotation.y = Math.atan2(sample.direction.x, sample.direction.z);
    const pulse = (Math.sin(performance.now() * 0.006) + 1) / 2;
    walkthrough.ring.scale.setScalar(1 + pulse * 0.25);
    walkthrough.ring.material.opacity = 0.3 + pulse * 0.3;
    // Chase camera: behind and above the walker, looking a little way down the path. Lerped
    // every frame so corners read as smooth banking turns instead of snaps.
    const desiredPos = new THREE.Vector3(pos.x - sample.direction.x * 40, 46, pos.z - sample.direction.z * 40);
    const desiredTarget = new THREE.Vector3(pos.x + sample.direction.x * 16, 1.5, pos.z + sample.direction.z * 16);
    camera.position.lerp(desiredPos, 0.055);
    controls.target.lerp(desiredTarget, 0.085);
    camera.lookAt(controls.target);
    if (progress >= 1) {
      const done = walkthrough.onDone;
      stopWalkthrough();
      done?.();
    }
  }

  function focusPlace(place) {
    clearGroup(groups.markers);
    (data.pois.features || []).forEach((feature) => addPoint(feature.geometry.coordinates, 0.45, 0x8a6cd8, 1.0));
    if (place?.center) {
      addPoint(place.center, 0.78, 0x3a8fd8, 2.2);
      highlightDestination(place);
      fitToPoints([vector3(place.center, 1.5)], 60);
    }
  }

  function fitToPoints(points, minimumSpan = 28, { instant = false } = {}) {
    if (!points.length) return;
    const box = new THREE.Box3().setFromPoints(points);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const span = Math.max(minimumSpan, size.x, size.z);
    const target = new THREE.Vector3(center.x, 0, center.z);
    const position = new THREE.Vector3(center.x, span * 0.86 + 52, center.z + span * 1.18 + 44);
    if (instant) {
      controls.target.copy(target);
      camera.position.copy(position);
      controls.update();
    } else {
      flyTo(position, target);
    }
  }

  function fitMap({ instant = false } = {}) {
    const width = (projection.maxLon - projection.minLon) * projection.metersPerDegLon;
    const height = (projection.maxLat - projection.minLat) * projection.metersPerDegLat;
    const span = Math.max(width, height);
    const position = new THREE.Vector3(0, span * 0.88, span * 1.15);
    const target = new THREE.Vector3(0, 0, 0);
    if (instant) {
      camera.position.copy(position);
      controls.target.copy(target);
      controls.update();
    } else {
      flyTo(position, target);
    }
  }

  function focusRouteTopDown({ instant = false } = {}) {
    // Bird's-eye view fitted to the active route path (used while navigating).
    if (!routeVectors.length) return;
    const box = new THREE.Box3().setFromPoints(routeVectors);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const vFov = (camera.fov * Math.PI) / 180;
    const hFov = 2 * Math.atan(Math.tan(vFov / 2) * camera.aspect);
    const heightForZ = (size.z / 2 + 14) / Math.tan(vFov / 2);
    const heightForX = (size.x / 2 + 14) / Math.tan(hFov / 2);
    const altitude = Math.max(60, heightForZ, heightForX);
    const target = new THREE.Vector3(center.x, 0, center.z);
    // Tiny z offset keeps OrbitControls stable (avoids a perfectly degenerate up-vector).
    const position = new THREE.Vector3(center.x, altitude, center.z + altitude * 0.04);
    if (instant) {
      controls.target.copy(target);
      camera.position.copy(position);
      controls.update();
    } else {
      flyTo(position, target, 850);
    }
  }

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    renderer.setSize(rect.width, rect.height, false);
    camera.aspect = rect.width / Math.max(1, rect.height);
    camera.updateProjectionMatrix();
  }

  function pickPlace(event) {
    const rect = canvas.getBoundingClientRect();
    pointer.x = ((event.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
    pointer.y = -((event.clientY - rect.top) / Math.max(1, rect.height)) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects(clickableMeshes, false)[0];
    if (!hit?.object?.userData?.placeId) return null;
    return placesById.get(hit.object.userData.placeId) || null;
  }

  canvas.addEventListener("pointerdown", (event) => {
    pointerDown = { x: event.clientX, y: event.clientY };
  });

  canvas.addEventListener("pointerup", (event) => {
    if (!pointerDown) return;
    const moved = Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y);
    pointerDown = null;
    if (moved > 8) return;
    const place = pickPlace(event);
    if (place) options.onUnitClick?.(place);
  });

  const clock = new THREE.Clock();
  function animate() {
    const elapsed = clock.getElapsedTime();
    if (routeArrows.length && routeVectors.length > 1 && !walkthrough.active) {
      routeArrows.forEach(({ arrow, glow, totalDistance }) => {
        const distance = (elapsed * 28) % totalDistance;
        const sample = sampleRoute(routeVectors, distance);
        if (!sample) return;
        const pulse = (Math.sin(elapsed * 8.4) + 1) / 2;
        const angle = Math.atan2(sample.direction.x, sample.direction.z);
        [arrow, glow].forEach((mesh) => {
          mesh.position.copy(sample.position);
          mesh.position.y = 1.75 + pulse * 0.22;
          mesh.rotation.y = angle;
        });
        arrow.material.opacity = 0.54 + pulse * 0.38;
        glow.material.opacity = 0.08 + pulse * 0.24;
      });
    }
    updateWalkthrough();
    updateCameraTween();
    updateRouteFadeIn();
    // OrbitControls' damping would fight the chase camera's per-frame lerp mid-walkthrough.
    if (!walkthrough.active) controls.update();
    renderer.render(scene, camera);
    requestAnimationFrame(animate);
  }

  buildBaseMap();
  resize();
  fitMap({ instant: true });
  animate();
  window.addEventListener("resize", resize);

  return {
    setRoute,
    clearRoute() {
      stopWalkthrough();
      clearGroup(groups.route);
      routeVectors = [];
      routeArrows = [];
    },
    focusPlace,
    highlightDestination,
    fitMap,
    focusRouteTopDown,
    startWalkthrough,
    stopWalkthrough,
    resize
  };
}
