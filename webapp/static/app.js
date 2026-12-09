// printcheck web UI: upload -> server checks -> 3D view with coloured problem areas.
import * as THREE from "three";
import { OrbitControls } from "/static/vendor/OrbitControls.js";
// "Fat lines": normal WebGL lines are always 1 pixel wide, these can be thicker.
import { LineSegments2 } from "/static/vendor/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "/static/vendor/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "/static/vendor/lines/LineMaterial.js";

// ------------------------------------------------------------------
// Colours
// ------------------------------------------------------------------
const BASE_COLOR = new THREE.Color("#d8d2c2");          // neutral "bone" colour
// Every bigger loose part gets its own colour, so neighbouring fragments can
// be told apart. Tiny parts (< 1 % of the main body) share one muted colour.
const PART_COLORS = ["#b57bff", "#4f8cff", "#2ec27e", "#ff6ec7", "#a3e635", "#14b8a6", "#8b5cf6", "#f472b6"];
const SMALL_PART_COLOR = "#6d5a8c";
// Highlight colour per check. Checks without own triangles (watertight)
// are not listed. Order = priority: later entries paint over earlier ones.
const HIGHLIGHT = {
  bodies:     { color: "#b57bff", name: "Lose Teile" },
  thin_walls: { color: "#ff9f1c", name: "Zu dünn" },
  normals:    { color: "#22d3ee", name: "Umgedrehte Flächen" },
  open_edges: { color: "#ff4d6d", name: "Dreiecke am Loch" },
};
const EDGE_COLOR = "#ffd60a";                          // rims of holes (contrasts with red)
const STATUS_COLOR = { pass: "var(--pass)", warn: "var(--warn)", fail: "var(--fail)" };
const STATUS_SYMBOL = { pass: "✔", warn: "▲", fail: "✖" };

// ------------------------------------------------------------------
// Small helpers
// ------------------------------------------------------------------
const $ = (id) => document.getElementById(id);

/** Base64 text from the server -> raw bytes -> typed array (Float32Array, Uint32Array). */
function decode(b64, ArrayType) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new ArrayType(bytes.buffer);
}

/** German number format: 1234.5 -> "1.234,5" */
const pct = (v) => (v < 0.1 ? "< 0,1 %" : fmt(v, 1) + " %");
const fmt = (v, digits = 2) =>
  v === null || v === undefined ? "–"
    : v.toLocaleString("de-DE", { minimumFractionDigits: digits, maximumFractionDigits: digits });

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function download(filename, blob) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ------------------------------------------------------------------
// 3D scene
// ------------------------------------------------------------------
const canvas = $("canvas");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 10000);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;                         // smooth, "heavy" rotation

scene.add(new THREE.HemisphereLight(0xffffff, 0x445066, 1.4));
const keyLight = new THREE.DirectionalLight(0xffffff, 1.6);
camera.add(keyLight);                                  // light moves with the camera,
keyLight.position.set(1, 1.5, 2);                      // so the front is always lit
scene.add(camera);

// Everything belonging to the model sits in one group. The group turns the
// STL coordinate system (Z points up) into three.js's (Y points up).
const modelGroup = new THREE.Group();
modelGroup.rotation.x = -Math.PI / 2;
scene.add(modelGroup);

let modelMesh = null;       // the THREE.Mesh currently shown
let wireMesh = null;        // optional wireframe overlay
let edgeLines = null;       // rims of holes, drawn as lines
let modelRadius = 50;

function resize() {
  const { clientWidth: w, clientHeight: h } = canvas.parentElement;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(canvas.parentElement);

// Camera flight for the "Zeigen" button: from -> to over FLIGHT_MS.
const FLIGHT_MS = 650;
let flight = null;          // { fromPos, fromTarget, toPos, toTarget, start }

// Pulsing ring that marks the spot shown by "Zeigen" (small spots are easy
// to miss otherwise). It always faces the camera and is drawn on top.
const spotMarker = new THREE.Mesh(
  new THREE.RingGeometry(0.85, 1, 48),
  new THREE.MeshBasicMaterial({ color: 0xffffff, depthTest: false, transparent: true, side: THREE.DoubleSide }),
);
spotMarker.renderOrder = 20;
spotMarker.visible = false;
scene.add(spotMarker);
let markerStart = 0;
let markerSize = 1;
controls.addEventListener("start", () => { flight = null; });   // user takes over

renderer.setAnimationLoop((now) => {
  if (flight) {
    const t = Math.min((now - flight.start) / FLIGHT_MS, 1);
    const ease = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;   // smooth start and stop
    camera.position.lerpVectors(flight.fromPos, flight.toPos, ease);
    controls.target.lerpVectors(flight.fromTarget, flight.toTarget, ease);
    if (t === 1) flight = null;
  }
  if (spotMarker.visible) {
    const age = (now - markerStart) / 1000;
    const pulse = 1 + 0.25 * Math.sin(age * 6);
    spotMarker.scale.setScalar(markerSize * pulse);
    spotMarker.quaternion.copy(camera.quaternion);
    spotMarker.material.opacity = Math.max(0, 1 - Math.max(0, age - 3) / 1.5);   // fade after 3 s
    if (age > 4.5) spotMarker.visible = false;
  }
  controls.update();
  renderer.render(scene, camera);
});

/**
 * Build a three.js mesh from the server's vertex and face arrays.
 *
 * Every triangle gets its own three corners ("non-indexed" geometry).
 * That uses more memory, but lets us colour each triangle individually,
 * which is exactly what we need to highlight problem triangles.
 */
function buildMesh(vertices, faces) {
  const positions = new Float32Array(faces.length * 3);
  for (let i = 0; i < faces.length; i++) {
    const v = faces[i] * 3;
    positions[i * 3] = vertices[v];
    positions[i * 3 + 1] = vertices[v + 1];
    positions[i * 3 + 2] = vertices[v + 2];
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.BufferAttribute(new Float32Array(positions.length), 3));
  geometry.computeVertexNormals();                     // flat shading -> facets are visible
  geometry.computeBoundingSphere();

  const material = new THREE.MeshStandardMaterial({
    vertexColors: true,
    side: THREE.DoubleSide,                            // show insides through holes
    flatShading: true,
    roughness: 0.65,
    metalness: 0.05,
  });
  return new THREE.Mesh(geometry, material);
}

/** Thick bright lines along problem edges; visible even through the model. */
function buildEdgeLines(vertices, edgePairs, centre) {
  const positions = new Float32Array(edgePairs.length * 3);
  for (let i = 0; i < edgePairs.length; i++) {
    const v = edgePairs[i] * 3;
    positions[i * 3] = vertices[v] - centre.x;
    positions[i * 3 + 1] = vertices[v + 1] - centre.y;
    positions[i * 3 + 2] = vertices[v + 2] - centre.z;
  }
  const geometry = new LineSegmentsGeometry();
  geometry.setPositions(positions);
  const lines = new LineSegments2(geometry, new LineMaterial({
    color: EDGE_COLOR,
    linewidth: 4,                                      // in pixels
    depthTest: false,                                  // drawn on top of the model
    transparent: true,
  }));
  lines.renderOrder = 10;
  return lines;
}

function clearModel() {
  for (const obj of [modelMesh, wireMesh, edgeLines]) {
    if (!obj) continue;
    modelGroup.remove(obj);
    if (obj !== wireMesh) obj.geometry.dispose();     // the wireframe shares the mesh geometry
    obj.material.dispose();
  }
  modelMesh = wireMesh = edgeLines = null;
}

function showModel(result) {
  clearModel();

  const vertices = decode(result.mesh.vertices, Float32Array);
  const faces = decode(result.mesh.faces, Uint32Array);
  modelMesh = buildMesh(vertices, faces);

  // Centre the model at the origin, so it rotates around its middle.
  const sphere = modelMesh.geometry.boundingSphere;
  const centre = sphere.center.clone();
  modelMesh.geometry.translate(-centre.x, -centre.y, -centre.z);
  modelMesh.geometry.computeBoundingSphere();
  modelRadius = Math.max(sphere.radius, 1e-3);
  modelGroup.add(modelMesh);

  const holeCheck = result.checks.find((c) => c.key === "open_edges");
  const edgePairs = holeCheck ? decode(holeCheck.edges, Uint32Array) : new Uint32Array(0);
  if (edgePairs.length) {
    edgeLines = buildEdgeLines(vertices, edgePairs, centre);
    modelGroup.add(edgeLines);
  }

  setXray($("toggleXray").classList.contains("on"));
  if ($("toggleWire").classList.contains("on")) toggleWire(true);
  recolor();
  resetView();
}

function resetView() {
  flight = null;
  spotMarker.visible = false;
  const d = modelRadius / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 1.1;
  camera.position.set(d * 0.6, d * 0.45, d * 0.65);
  camera.near = d / 100;
  camera.far = d * 100;
  camera.updateProjectionMatrix();
  controls.target.set(0, 0, 0);
  controls.update();
}

/**
 * Group problem triangles into separate "spots" (problem areas).
 *
 * Problems are often scattered: a few thin triangles here, a few there.
 * Pointing the camera at all of them at once would just show the whole
 * model. So we sort triangles into a 3D grid of cells (like squared paper,
 * but in 3D) and join neighbouring occupied cells into one spot.
 * Returns spots sorted by size: [{ faces, centre, normal, size }, ...].
 */
function spotOfFaces(faceIds) {
  const pos = modelMesh.geometry.attributes.position;
  modelGroup.updateMatrixWorld();
  const box = new THREE.Box3();
  const p = new THREE.Vector3();
  for (const f of faceIds) {
    for (let k = 0; k < 3; k++) box.expandByPoint(p.fromBufferAttribute(pos, f * 3 + k).applyMatrix4(modelGroup.matrixWorld));
  }
  // A closed part has no single outward direction -> showSpot looks from the model centre outwards.
  return { faces: faceIds, centre: box.getCenter(new THREE.Vector3()), size: box.getSize(new THREE.Vector3()).length(), normal: null };
}

function clusterFaces(faceIds) {
  const pos = modelMesh.geometry.attributes.position;
  modelGroup.updateMatrixWorld();
  const m = modelGroup.matrixWorld;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  const cell = modelRadius * 0.08;
  const cells = new Map();                             // "i,j,k" -> list of face entries

  for (const f of faceIds) {
    a.fromBufferAttribute(pos, f * 3).applyMatrix4(m);
    b.fromBufferAttribute(pos, f * 3 + 1).applyMatrix4(m);
    c.fromBufferAttribute(pos, f * 3 + 2).applyMatrix4(m);
    const centre = a.clone().add(b).add(c).divideScalar(3);
    // Outward direction of the triangle (cross product of two edges), weighted by area.
    const normal = b.clone().sub(a).cross(c.clone().sub(a));
    const key = [centre.x, centre.y, centre.z].map((v) => Math.floor(v / cell)).join(",");
    if (!cells.has(key)) cells.set(key, []);
    cells.get(key).push({ f, centre, normal });
  }

  // Connected occupied cells (26 neighbours) form one spot.
  const spots = [];
  const seen = new Set();
  for (const start of cells.keys()) {
    if (seen.has(start)) continue;
    seen.add(start);
    const stack = [start];
    const entries = [];
    while (stack.length) {
      const key = stack.pop();
      entries.push(...cells.get(key));
      const [i, j, k] = key.split(",").map(Number);
      for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) for (let dk = -1; dk <= 1; dk++) {
        const n = `${i + di},${j + dj},${k + dk}`;
        if (cells.has(n) && !seen.has(n)) { seen.add(n); stack.push(n); }
      }
    }
    const box = new THREE.Box3();
    const normal = new THREE.Vector3();
    for (const e of entries) { box.expandByPoint(e.centre); normal.add(e.normal); }
    spots.push({
      faces: entries.map((e) => e.f),
      centre: box.getCenter(new THREE.Vector3()),
      size: box.getSize(new THREE.Vector3()).length(),
      normal: normal.lengthSq() > 0 ? normal.normalize() : null,
    });
  }
  return spots.sort((x, y) => y.faces.length - x.faces.length);
}

/** Fly the camera to one spot, looking at it from outside, and mark it. */
function showSpot(spot) {
  const dist = Math.max(spot.size * 2.5, modelRadius * 0.45);
  // Look along the spot's outward direction. The model is centred at the
  // origin, so "from the middle towards the spot" is a good fallback when the
  // normals cancel out (e.g. a small loose sphere) or point inwards (flipped faces).
  const radial = spot.centre.clone().normalize();
  let dir = spot.normal ? spot.normal.clone() : radial;
  if (radial.lengthSq() > 0 && dir.dot(radial) < -0.2) dir = radial;
  if (dir.lengthSq() === 0) dir = camera.position.clone().sub(controls.target).normalize();
  flight = {
    fromPos: camera.position.clone(),
    fromTarget: controls.target.clone(),
    toPos: spot.centre.clone().addScaledVector(dir, dist),
    toTarget: spot.centre.clone(),
    start: performance.now(),
  };
  spotMarker.position.copy(spot.centre);
  markerSize = Math.max(spot.size * 0.6, dist * 0.06);
  markerStart = performance.now();
  spotMarker.material.opacity = 1;
  spotMarker.visible = true;

  // On small screens the 3D view sits above the list: bring it into view.
  const viewer = $("viewer");
  if (viewer.getBoundingClientRect().bottom < 0 || viewer.getBoundingClientRect().top > window.innerHeight * 0.5) {
    viewer.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function toggleWire(on) {
  if (wireMesh) { modelGroup.remove(wireMesh); wireMesh.material.dispose(); wireMesh = null; }
  if (on && modelMesh) {
    wireMesh = new THREE.Mesh(modelMesh.geometry, new THREE.MeshBasicMaterial({
      color: 0x0b0f17, wireframe: true, transparent: true, opacity: 0.25,
    }));
    modelGroup.add(wireMesh);
  }
}

function setXray(on) {
  if (!modelMesh) return;
  modelMesh.material.transparent = on;
  modelMesh.material.opacity = on ? 0.45 : 1;
  modelMesh.material.depthWrite = !on;
  modelMesh.material.needsUpdate = true;
}

// ------------------------------------------------------------------
// App state
// ------------------------------------------------------------------
const state = {
  source: null,          // { file } or { example } - what was analysed
  results: { original: null, repaired: null },
  view: "original",
  visible: {},           // check key -> highlight on/off
  faceCache: {},         // check key -> Uint32Array of faces (current view)
  groupCache: {},        // check key -> [{ label, percent, small, faces, color }]
};

const current = () => state.results[state.view];

/** Paint the base colour, then every enabled problem category on top. */
function recolor() {
  if (!modelMesh) return;
  const colors = modelMesh.geometry.attributes.color;
  const arr = colors.array;
  for (let i = 0; i < arr.length; i += 3) {
    arr[i] = BASE_COLOR.r; arr[i + 1] = BASE_COLOR.g; arr[i + 2] = BASE_COLOR.b;
  }
  const c = new THREE.Color();
  for (const key of Object.keys(HIGHLIGHT)) {
    const faces = state.faceCache[key];
    if (!faces || !state.visible[key]) continue;
    const groups = state.groupCache[key];
    const paint = (list, color) => {
      c.set(color);
      for (const f of list) {
        for (let k = 0; k < 3; k++) {
          const j = (f * 3 + k) * 3;
          arr[j] = c.r; arr[j + 1] = c.g; arr[j + 2] = c.b;
        }
      }
    };
    if (groups && groups.length) groups.forEach((g) => paint(g.faces, g.color));
    else paint(faces, HIGHLIGHT[key].color);
  }
  colors.needsUpdate = true;
  if (edgeLines) edgeLines.visible = !!state.visible.open_edges;
  renderLegend();
}

// ------------------------------------------------------------------
// Sidebar rendering
// ------------------------------------------------------------------
function renderResults() {
  const r = current();
  $("results").hidden = false;
  $("empty").hidden = true;
  $("toolbar").hidden = false;
  $("help").hidden = false;
  $("tabs").hidden = !state.results.repaired;
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.dataset.view === state.view));

  // Overall verdict
  const n = r.counts;
  const v = $("verdict");
  v.style.setProperty("--c", STATUS_COLOR[r.overall.status]);
  v.innerHTML = `
    <div class="big">${STATUS_SYMBOL[r.overall.status]}</div>
    <div>
      <div class="name">${escapeHtml(r.filename)}</div>
      <div class="sub"><span class="status">${r.overall.label}</span> ·
        ${n.pass} bestanden · ${n.warn} ${n.warn === 1 ? "Warnung" : "Warnungen"} · ${n.fail} Fehler</div>
    </div>`;

  // Key figures
  const m = r.metrics;
  $("metrics").innerHTML = [
    ["Abmessungen", m.dimensions_mm.map((x) => fmt(x, 1)).join(" × ") + " mm"],
    ["Volumen", m.volume_cm3 === null ? "nicht bestimmbar" : fmt(m.volume_cm3) + " cm³"],
    ["Oberfläche", fmt(m.surface_area_cm2) + " cm²"],
    ["Dreiecke", m.triangles.toLocaleString("de-DE")],
  ].map(([l, val]) => `<div class="metric"><div class="l">${l}</div><div class="v">${val}</div></div>`).join("");

  // Checks
  state.faceCache = {};
  state.groupCache = {};
  $("checks").innerHTML = "";
  for (const check of r.checks) {
    state.faceCache[check.key] = decode(check.faces, Uint32Array);
    let bigIndex = 0;
    state.groupCache[check.key] = (check.groups || []).map((g) => ({
      ...g,
      faces: decode(g.faces, Uint32Array),
      color: g.small ? SMALL_PART_COLOR : PART_COLORS[bigIndex++ % PART_COLORS.length],
    }));
    const groups = state.groupCache[check.key];
    const bigParts = groups.filter((g) => !g.small);
    const smallParts = groups.filter((g) => g.small);
    if (!(check.key in state.visible)) state.visible[check.key] = true;
    const hl = HIGHLIGHT[check.key];
    const el = document.createElement("div");
    el.className = "check";
    el.style.setProperty("--c", STATUS_COLOR[check.status]);
    if (hl) el.style.setProperty("--hl", hl.color);
    const controlsHtml = hl && check.face_count > 0 ? `
      <div class="ctrl">
        <span class="swatch" title="Farbe im Modell"></span>
        <button class="mini" data-act="toggle" aria-pressed="${state.visible[check.key]}">
          ${state.visible[check.key] ? "Markiert" : "Markierung aus"}</button>
        <button class="mini" data-act="focus">Zeigen</button>
      </div>` : "<div></div>";
    el.innerHTML = `
      <div class="head"><span class="badge">${STATUS_SYMBOL[check.status]} ${check.label}</span>
        ${escapeHtml(check.title)}</div>
      ${controlsHtml}
      <div class="msg">${escapeHtml(check.message)}</div>
      ${groups.length ? `<ul class="parts">
        ${bigParts.map((g, i) => `<li><i class="swatch" style="--hl:${g.color}"></i>
          <span>${escapeHtml(g.label)} · ${pct(g.percent)} des Hauptkörpers</span>
          <button class="mini" data-part="${i}">Zeigen</button></li>`).join("")}
        ${smallParts.length ? `<li class="small"><i class="swatch" style="--hl:${SMALL_PART_COLOR}"></i>
          <span>+ ${smallParts.length} ${smallParts.length === 1 ? "sehr kleines Teil" : "sehr kleine Teile"}
          (je &lt; 1 %, zusammen ${pct(smallParts.reduce((s, g) => s + g.percent, 0))}) – nur aufgezählt</span></li>` : ""}
      </ul>` : ""}`;
    const toggleBtn = el.querySelector('[data-act="toggle"]');
    const setToggle = (on) => {
      state.visible[check.key] = on;
      toggleBtn.setAttribute("aria-pressed", on);
      toggleBtn.textContent = on ? "Markiert" : "Markierung aus";
      recolor();
    };
    toggleBtn?.addEventListener("click", () => setToggle(!state.visible[check.key]));

    // "Zeigen" steps through the problem spots: 1 of N, 2 of N, ...
    let spots = null;
    let spotIndex = -1;
    el.querySelector('[data-act="focus"]')?.addEventListener("click", (e) => {
      if (!modelMesh) return;
      if (!spots) {
        spots = groups.length
          ? bigParts.map((g) => ({ ...spotOfFaces(g.faces), label: g.label }))
          : clusterFaces(state.faceCache[check.key]);
        // Only tiny parts: there is nothing worth flying to one by one.
        if (!spots.length) spots = [spotOfFaces(state.faceCache[check.key])];
      }
      if (!spots.length) return;
      if (!state.visible[check.key]) setToggle(true);   // what we show must be coloured
      spotIndex = (spotIndex + 1) % spots.length;
      showSpot(spots[spotIndex]);
      const what = spots[spotIndex].label || `Stelle ${spotIndex + 1}`;
      e.currentTarget.textContent = spots.length > 1
        ? `${what} (${spotIndex + 1}/${spots.length}) → nächste` : "Zeigen";
    });
    el.querySelectorAll("[data-part]").forEach((btn) => btn.addEventListener("click", () => {
      if (!modelMesh) return;
      if (!state.visible[check.key]) setToggle(true);
      showSpot(spotOfFaces(bigParts[Number(btn.dataset.part)].faces));
    }));
    $("checks").appendChild(el);
  }

  // Repair section
  const repaired = state.results.repaired;
  const showRepair = state.view === "repaired" && repaired;
  $("repairBox").hidden = !showRepair;
  if (showRepair) {
    $("repairActions").innerHTML = repaired.repair_actions.map((a) => `<li>${escapeHtml(a)}</li>`).join("");
  }
  $("downloadStl").hidden = !repaired;
  $("repairBtn").hidden = !!repaired;

  showModel(r);
}

function renderLegend() {
  const r = current();
  const items = r ? r.checks.filter((c) => HIGHLIGHT[c.key] && c.face_count > 0 && state.visible[c.key]) : [];
  const entries = items.map((c) => {
    const groups = state.groupCache[c.key] || [];
    if (!groups.length) {
      return `<span><i class="swatch" style="--hl:${HIGHLIGHT[c.key].color}"></i>${HIGHLIGHT[c.key].name}</span>`;
    }
    const big = groups.filter((g) => !g.small).slice(0, PART_COLORS.length);
    const swatches = big.map((g) => `<i class="swatch" style="--hl:${g.color}"></i>`).join("");
    const small = groups.some((g) => g.small) ? `<i class="swatch" style="--hl:${SMALL_PART_COLOR}"></i>` : "";
    return `<span>${swatches}${small}Lose Teile</span>`;
  });
  if (edgeLines && edgeLines.visible) {
    entries.push(`<span><i class="line-swatch" style="--hl:${EDGE_COLOR}"></i>Offene Kante</span>`);
  }
  $("legend").hidden = entries.length === 0;
  $("legend").innerHTML = entries.join("");
}

// ------------------------------------------------------------------
// Talking to the server
// ------------------------------------------------------------------
async function callApi(endpoint, loadingText) {
  const form = new FormData();
  form.append("min_wall", $("minWall").value);
  if (state.source.file) form.append("file", state.source.file);
  else form.append("example", state.source.example);

  $("error").hidden = true;
  $("loadingText").textContent = loadingText;
  $("loading").hidden = false;
  try {
    const res = await fetch(endpoint, { method: "POST", body: form });
    const data = await res.json().catch(() => ({ error: `Serverfehler (${res.status})` }));
    if (!res.ok) throw new Error(data.error || `Serverfehler (${res.status})`);
    return data;
  } catch (err) {
    $("error").textContent = err.message.includes("fetch")
      ? "Server nicht erreichbar. Läuft webapp/app.py noch?" : err.message;
    $("error").hidden = false;
    return null;
  } finally {
    $("loading").hidden = true;
  }
}

async function analyse(source) {
  state.source = source;
  const data = await callApi("/api/analyze", "Prüfe Modell …");
  if (!data) return;
  state.results = { original: data, repaired: null };
  state.view = "original";
  renderResults();
}

async function repair() {
  $("repairBtn").disabled = true;
  const data = await callApi("/api/repair", "Repariere Modell …");
  $("repairBtn").disabled = false;
  if (!data) return;
  state.results.repaired = data;
  state.view = "repaired";
  renderResults();
}

// ------------------------------------------------------------------
// Event wiring
// ------------------------------------------------------------------
const drop = $("drop");
$("file").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (file) { $("example").value = ""; analyse({ file }); }
  e.target.value = "";                                 // allow re-selecting the same file
});
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => {
  e.preventDefault(); drop.classList.add("over");
}));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => {
  e.preventDefault(); drop.classList.remove("over");
}));
drop.addEventListener("drop", (e) => {
  const file = e.dataTransfer.files[0];
  if (file) { $("example").value = ""; analyse({ file }); }
});
// Also accept files dropped anywhere on the 3D view.
$("viewer").addEventListener("dragover", (e) => e.preventDefault());
$("viewer").addEventListener("drop", (e) => {
  e.preventDefault();
  const file = e.dataTransfer.files[0];
  if (file) { $("example").value = ""; analyse({ file }); }
});

$("example").addEventListener("change", (e) => {
  if (e.target.value) analyse({ example: e.target.value });
});
$("minWall").addEventListener("change", () => { if (state.source) analyse(state.source); });

$("repairBtn").addEventListener("click", repair);
document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => {
  if (tab.dataset.view === state.view) return;
  state.view = tab.dataset.view;
  renderResults();
}));

$("downloadReport").addEventListener("click", () => {
  const r = current();
  const name = r.filename.replace(/\.stl$/i, "") + "_bericht.html";
  download(name, new Blob([r.report_html], { type: "text/html" }));
});
$("downloadStl").addEventListener("click", () => {
  const r = state.results.repaired;
  download(r.repaired_filename, new Blob([decode(r.repaired_stl, Uint8Array)], { type: "model/stl" }));
});

$("resetView").addEventListener("click", resetView);
$("toggleWire").addEventListener("click", (e) => {
  const on = e.currentTarget.classList.toggle("on");
  toggleWire(on);
});
$("toggleXray").addEventListener("click", (e) => {
  setXray(e.currentTarget.classList.toggle("on"));
});

// Fill the example list.
fetch("/api/examples").then((r) => r.json()).then((names) => {
  // "Beckenfraktur_PENGWIN-006" -> label "Beckenfraktur (PENGWIN-006)"
  for (const n of names) $("example").append(new Option(n.replace(/_(.+)$/, " ($1)"), n));
}).catch(() => {});

// Expose state for debugging in the browser console.
window.printcheck = { state, scene };
