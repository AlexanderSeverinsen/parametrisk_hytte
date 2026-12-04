import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { applyTiles, applyWood } from "./wood.js?v=1796419217";
import { compass, dayIntervals, hhmm, sunAt, sunVector } from "./sun.js?v=1796156752";
import { buildEnvironment } from "./environment.js?v=1796419217";

// Which design: ?design=<name> → web/model/<name>/, default the main design in web/model/
const DEFAULT_DESIGN = "kompakt";        // shown when the URL has no ?design=
const HIDDEN_DESIGNS = ["cabin"];         // left out of the design menu (still reachable with ?design=cabin)
const DESIGN = new URLSearchParams(location.search).get("design") ?? DEFAULT_DESIGN;
const BASE = DESIGN === "cabin" ? "model/" : `model/${DESIGN}/`;
const MODEL = BASE + "cabin.glb";
const DATA = BASE + "cabin.json";

// Views and layer groups come from model/layers.py via cabin.json
let PRESETS = {};
let GHOSTS = {};
const EDGED_LAYERS = new Set(["glulam", "clt_floor", "clt_wall", "clt_interior", "clt_roof", "clt_loft", "clt_joinery"]);

const $ = (id) => document.getElementById(id);
const fmt = (n, d = 0) => Number(n).toLocaleString("nb-NO", { maximumFractionDigits: d, minimumFractionDigits: d });

// ── Scene ─────────────────────────────────────────────────────────────
const dark = matchMedia("(prefers-color-scheme: dark)").matches;
const container = $("viewport");
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.NeutralToneMapping;
container.appendChild(renderer.domElement);

const labelRenderer = new CSS2DRenderer();
labelRenderer.setSize(innerWidth, innerHeight);
labelRenderer.domElement.className = "labels";
container.appendChild(labelRenderer.domElement);

const scene = new THREE.Scene();
const skyColor = new THREE.Color(dark ? 0x1b1f22 : 0xe9eef1);
scene.background = skyColor;
scene.fog = new THREE.Fog(skyColor, 40, 120);

const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight, 0.1, 500);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.maxPolarAngle = Math.PI * 0.495;
controls.minDistance = 2;
controls.maxDistance = 250;
let userMoved = false;
controls.addEventListener("start", () => (userMoved = true));

const hemi = new THREE.HemisphereLight(0xffffff, dark ? 0x30343a : 0x9aa58a, dark ? 1.2 : 1.6);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff4e5, dark ? 1.8 : 2.4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.bias = -0.0005;
scene.add(sun, sun.target);
let sunFrame = null;                      // centre/radius of the model, for placing the sun light

const ground = new THREE.Mesh(
  new THREE.CircleGeometry(60, 64).rotateX(-Math.PI / 2),
  new THREE.MeshStandardMaterial({ color: dark ? 0x3a423b : 0xc3ccb4, roughness: 1 })
);
ground.receiveShadow = true;
scene.add(ground);

// ── State ─────────────────────────────────────────────────────────────
const byLayer = new Map(); // layer → [mesh]
const visibleLayers = new Set();
let layerLabels = {};
let selected = null;
const highlight = new THREE.MeshStandardMaterial({ color: 0xffb703, emissive: 0x7a4a00, roughness: 0.6 });

// ── Load ──────────────────────────────────────────────────────────────
const [gltf, data] = await Promise.all([
  new GLTFLoader().loadAsync(MODEL),
  fetch(DATA).then((r) => r.json()),
]);
$("loading").remove();

const root = gltf.scene;
const edgeMat = new THREE.LineBasicMaterial({ color: 0x5c4826, transparent: true, opacity: 0.35 });
root.traverse((o) => {
  if (!o.isMesh) return;
  // GLTFLoader puts node extras on the parent node; meshes may be the node itself
  const meta = Object.keys(o.userData).length ? o.userData : o.parent.userData;
  o.userData = meta;
  o.castShadow = o.receiveShadow = !String(meta.layer).startsWith("glass");
  if (!byLayer.has(meta.layer)) byLayer.set(meta.layer, []);
  byLayer.get(meta.layer).push(o);
  if (EDGED_LAYERS.has(meta.layer)) {
    o.add(new THREE.LineSegments(new THREE.EdgesGeometry(o.geometry, 30), edgeMat));
  }
  if (String(meta.layer).startsWith("clt") || meta.layer === "floor_boards" || meta.layer === "kitchen_front")
    applyWood(o, data.finishes ?? [], data.floor);
  if (meta.layer === "tiles") applyTiles(o, (meta.tile ?? data.tile ?? [150, 75]).map((v) => v / 1000));
});
scene.add(root);

PRESETS = data.presets ?? { exterior: null };
GHOSTS = data.ghosts ?? {};
// Hide view buttons this design's model data doesn't have yet (e.g. built before the view existed)
document.querySelectorAll("#presets button").forEach((b) => (b.hidden = !(b.dataset.preset in PRESETS)));
buildUI(data);
updateViewOffset();
fitView(root);
// Surroundings: sea in front, mountains behind, terrain, trees
const box = new THREE.Box3().setFromObject(root);
const centre = box.getCenter(new THREE.Vector3()).setY(0);
const env = buildEnvironment(scene, renderer, {
  center: centre, sunDir: sun.position.clone().sub(sun.target.position).normalize(),
});
ground.visible = false;
scene.environmentIntensity = 0.35;
const envBtn = $("toggle-env");
const setEnv = (on) => {
  env.setVisible(on);
  ground.visible = !on;
  hemi.intensity = on ? 0.9 : (dark ? 1.2 : 1.6);
  envBtn.classList.toggle("active", on);
  envBtn.textContent = on ? "Omgivelser: på" : "Omgivelser: av";
};
envBtn.onclick = () => { setEnv(!env.group.visible); window.__applySun?.(); };
if (new URLSearchParams(location.search).get("env") === "off") setEnv(false);

// ── Sun at the real site: date and time sliders move the light, shadows and sky ──
if (data.site) setupSun(data.site);

function setupSun(site) {
  const MONTHS = ["jan", "feb", "mar", "apr", "mai", "jun", "jul", "aug", "sep", "okt", "nov", "des"];
  const dayLabel = (d) => { const t = new Date(Date.UTC(site.year, 0, d)); return `${t.getUTCDate()}. ${MONTHS[t.getUTCMonth()]}`; };
  const dayEl = $("sun-day"), timeEl = $("sun-time");
  dayEl.value = 172; timeEl.value = 15 * 60;            // start: midsummer afternoon
  $("sun-panel").hidden = false;
  const sunBase = sun.intensity, hemiBase = () => (env.group.visible ? 0.9 : (dark ? 1.2 : 1.6));
  const envBase = scene.environmentIntensity;
  let lastDay = null;

  function apply() {
    const day = +dayEl.value, min = +timeEl.value;
    const s = sunAt(site, day, min);
    $("sun-day-label").textContent = dayLabel(day);
    $("sun-time-label").textContent = hhmm(min);
    const v = new THREE.Vector3(...sunVector(s.az, s.el, site.front_azimuth));
    if (sunFrame) {
      sun.position.copy(sunFrame.center).addScaledVector(v, sunFrame.radius * 3);
      sun.target.position.copy(sunFrame.center);
    }
    const day_ = THREE.MathUtils.clamp((s.el + 4) / 10, 0.12, 1);     // daylight (also when the sun is behind the mountain)
    sun.intensity = s.visible ? sunBase * THREE.MathUtils.clamp(Math.sin(THREE.MathUtils.degToRad(s.el)) * 2.5, 0.3, 1) : 0;
    hemi.intensity = hemiBase() * day_;
    scene.environmentIntensity = envBase * day_;
    env.setSun(v);
    const where = `${compass(s.az)} (${Math.round(s.az)}°)`;
    $("sun-info").textContent = s.el <= 0
      ? `Sola er under horisonten (${s.el.toFixed(0)}°) i ${where}.`
      : s.visible ? `Sola står ${s.el.toFixed(0)}° over horisonten i ${where}.`
        : `Sola står ${s.el.toFixed(0)}° høyt i ${where}, men bak fjellet (${s.terrain.toFixed(0)}°) – skygge.`;
    if (day !== lastDay) {
      lastDay = day;
      const iv = dayIntervals(site, day);
      const geo = dayIntervals(site, day, (x) => x.el > 0);
      const fmt = (ivs) => ivs.map(([a, b]) => `${hhmm(a)}–${hhmm(b)}`).join(", ");
      const midnight = geo.length === 1 && geo[0][0] === 0 && geo[0][1] === 1440;
      $("sun-day-info").textContent = (iv.length ? `Sol over fjellet ${fmt(iv)}.` : "Ingen direkte sol denne dagen.")
        + (midnight ? " Midnattssol – men bak fjellet om kvelden." : geo.length ? "" : " Mørketid: sola er under horisonten hele dagen.");
    }
  }
  window.__applySun = apply;
  dayEl.oninput = timeEl.oninput = apply;
  document.querySelectorAll("[data-sun]").forEach((b) => {
    b.onclick = () => {
      if (b.dataset.sun === "now") {
        const n = new Date();
        dayEl.value = Math.floor((Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()) - Date.UTC(n.getFullYear(), 0, 0)) / 86400000);
        timeEl.value = Math.round((n.getHours() * 60 + n.getMinutes()) / 10) * 10;
      } else dayEl.value = b.dataset.sun;
      apply();
    };
  });
  let timer = null;
  $("sun-play").onclick = () => {
    if (timer) { clearInterval(timer); timer = null; $("sun-play").textContent = "▶ Spill av dagen"; return; }
    $("sun-play").textContent = "❚❚ Stopp";
    timer = setInterval(() => {
      timeEl.value = (+timeEl.value + 10) % 1440;
      apply();
      if (+timeEl.value === 0) $("sun-play").click();
    }, 60);
  };
  apply();
}

applyPreset(PRESETS[new URLSearchParams(location.search).get("view")] !== undefined
  ? new URLSearchParams(location.search).get("view") : "exterior");

// ── View helpers ──────────────────────────────────────────────────────
// Shift the rendered image so the model is centred in the area not covered by the panel
function updateViewOffset() {
  const panel = $("panel").getBoundingClientRect();
  const sidePanel = innerWidth > 720;
  const dx = sidePanel ? -(panel.right) / 2 : 0;
  const dy = sidePanel ? 0 : (innerHeight - panel.top) / 2;
  camera.setViewOffset(innerWidth, innerHeight, dx, dy, innerWidth, innerHeight);
}

function fitView(obj) {
  const box = new THREE.Box3().setFromObject(obj);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const radius = size.length() / 2;

  controls.target.copy(center);
  const dir = new THREE.Vector3(0.55, 0.17, 1.0).normalize();   // from the side, low: sea to one side, mountains behind
  // Fit to the free area (beside the panel on desktop, above it on phones)
  const panel = $("panel").getBoundingClientRect();
  const side = innerWidth > 720;
  const freeW = side ? innerWidth - panel.right : innerWidth;
  const freeH = side ? innerHeight : panel.top;
  const tanV = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * (freeH / innerHeight);
  const tanH = tanV * (freeW / freeH);
  const dist = radius / Math.sin(Math.atan(Math.min(tanV, tanH))) * 1.55;
  camera.position.copy(center).addScaledVector(dir, dist);
  camera.near = dist / 100;
  camera.far = 6000;
  camera.updateProjectionMatrix();

  sunFrame = { center: center.clone(), radius };
  sun.position.copy(center).add(new THREE.Vector3(-radius * 1.2, radius * 2, radius * 1.5));
  sun.target.position.copy(center);
  window.__applySun?.();
  const s = sun.shadow.camera;
  s.left = s.bottom = -radius * 1.4;
  s.right = s.top = radius * 1.4;
  s.near = 0.1;
  s.far = radius * 6;
  s.updateProjectionMatrix();
}

function setLayer(layer, on) {
  on ? visibleLayers.add(layer) : visibleLayers.delete(layer);
  for (const m of byLayer.get(layer) ?? []) m.visible = on;
  const box = document.querySelector(`input[data-layer="${layer}"]`);
  if (box) box.checked = on;
  if (selected && !selected.visible) select(null);
}

// See-through context layers (e.g. walls and floors in the "Elektrisk" view)
const ghostMat = new THREE.MeshBasicMaterial({ color: 0x9aa3ad, transparent: true, opacity: 0.12, depthWrite: false });
function setGhosts(layers) {
  for (const [layer, meshes] of byLayer) {
    const ghost = layers.includes(layer);
    for (const m of meshes) {
      if (ghost && !m.userData._ghost) {
        m.userData._ghost = m.material;
        m.material = ghostMat;
      } else if (!ghost && m.userData._ghost) {
        m.material = m.userData._ghost;
        delete m.userData._ghost;
      }
    }
  }
}

function applyPreset(name) {
  const keep = PRESETS[name];
  if (selected) select(null);
  setGhosts(GHOSTS[name] ?? []);
  for (const layer of byLayer.keys()) setLayer(layer, !keep || keep.includes(layer));
  document.querySelectorAll("#presets button").forEach((b) => b.classList.toggle("active", b.dataset.preset === name));
  window.__syncGroups?.();
}

function select(mesh) {
  if (selected) selected.material = selected.userData._material;
  selected = mesh;
  $("selection").hidden = !mesh;
  if (!mesh) return;
  mesh.userData._material = mesh.material;
  mesh.material = highlight;

  const m = mesh.userData;
  const rows = [["Lag", layerLabels[m.layer] ?? m.layer]];
  if (m.clt) {
    const [a, b] = m.size.split("x").map(Number);
    rows.push(["Massivtre", m.clt + " mm"], ["Størrelse", `${fmt(a)} × ${fmt(b)} mm`],
              ["Brutto", fmt(m.gross_m2, 2) + " m²"]);
  }
  if (m.group) rows.push(["Gruppe", m.group]);
  if (m.section) rows.push(["Dimensjon", m.section.replace("x", " × ") + " mm"]);
  if (m.length) rows.push(["Lengde", fmt(m.length) + " mm"]);
  $("selection-body").innerHTML =
    `<p class="name">${mesh.name.replace(/_/g, " ")}</p><dl>` +
    rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("") + "</dl>";
}

// ── UI ────────────────────────────────────────────────────────────────
function buildUI(d) {
  layerLabels = d.layers;
  document.title = d.name;
  setupDesignSwitch();
  $("title").textContent = d.name;
  $("subtitle").textContent = `${fmt(d.size_mm[0] / 1000, 1)} × ${fmt(d.size_mm[1] / 1000, 1)} m`;

  const i = d.info;
  const stats = [
    ["BYA", fmt(i.bya_m2, 1), "m²"],
    ["BRA", fmt(i.bra_m2, 1), "m²"],
    ...(i.heated_bra_m2 !== undefined && Math.abs(i.heated_bra_m2 - i.bra_m2) > 0.05 ? [["Oppvarmet BRA", fmt(i.heated_bra_m2, 1), "m²"]] : []),
    ...(i.outdoor_rooms_m2 ? [["Uterom under tak", fmt(i.outdoor_rooms_m2, 1), "m²"]] : []),
    ["Hems (ikke BRA)", fmt(i.loft_floor_m2 ?? 0, 1), "m²"],
    ["Hems maks høyde", fmt((i.loft_max_h ?? 0) / 1000, 2), "m"],
    ["Mønehøyde", fmt(i.ridge_height / 1000, 2), "m"],
    ["Gulvhøyde", fmt(i.floor_level / 1000, 2), "m"],
    ["Massivtre", fmt(i.clt_m3, 1), "m³"],
    ["Elementer", d.clt.length, "stk"],
  ];
  $("stats").innerHTML = stats
    .map(([k, v, u]) => `<div><dt>${k}</dt><dd>${v} <small>${u}</small></dd></div>`)
    .join("");

  // Layers grouped; each group has a master checkbox and can be expanded
  const GROUPS = (d.groups ?? []).map(([name, ls]) => [name, [...ls]]);
  const known = new Set(GROUPS.flatMap(([, ls]) => ls));
  const rest = Object.keys(d.layers).filter((k) => !known.has(k));
  if (rest.length) GROUPS.push(["Annet", rest]);
  const item = (key) =>
    `<li><label><input type="checkbox" data-layer="${key}" checked>` +
    `<span class="swatch" style="background:${d.colors[key] ?? "#ccc"}"></span>${d.layers[key]}</label></li>`;
  $("layers").innerHTML = GROUPS.map(([name, ls], gi) => {
    const present = ls.filter((k) => d.layers[k]);
    if (!present.length) return "";
    return `<li class="layer-group" data-group="${gi}">
      <div class="group-head">
        <label><input type="checkbox" data-group="${gi}" checked>${name}</label>
        <button class="expand" aria-expanded="false" aria-label="Vis lag i ${name}">${present.length} ▾</button>
      </div>
      <ul class="group-items" hidden>${present.map(item).join("")}</ul>
    </li>`;
  }).join("");
  const groupLayers = (gi) => GROUPS[gi][1].filter((k) => d.layers[k]);
  const syncGroups = () => {
    document.querySelectorAll('input[data-group]').forEach((cb) => {
      const ls = groupLayers(+cb.dataset.group);
      const on = ls.filter((k) => visibleLayers.has(k)).length;
      cb.checked = on === ls.length;
      cb.indeterminate = on > 0 && on < ls.length;
    });
  };
  window.__syncGroups = syncGroups;
  $("layers").addEventListener("change", (e) => {
    if (e.target.dataset.group !== undefined) {
      for (const k of groupLayers(+e.target.dataset.group)) setLayer(k, e.target.checked);
    } else {
      setLayer(e.target.dataset.layer, e.target.checked);
    }
    syncGroups();
    document.querySelectorAll("#presets button").forEach((b) => b.classList.remove("active"));
  });
  $("layers").addEventListener("click", (e) => {
    const b = e.target.closest("button.expand");
    if (!b) return;
    const list = b.closest(".layer-group").querySelector(".group-items");
    list.hidden = !list.hidden;
    b.setAttribute("aria-expanded", !list.hidden);
    b.textContent = b.textContent.replace(/[▾▴]/, list.hidden ? "▾" : "▴");
  });
  $("toggle-layers").onclick = () => {
    const sec = $("layers");
    sec.hidden = !sec.hidden;
    $("toggle-layers").textContent = sec.hidden ? "Vis lag ▾" : "Skjul lag ▴";
  };
  $("presets").addEventListener("click", (e) => e.target.dataset.preset && applyPreset(e.target.dataset.preset));

  if (d.warnings.length) {
    $("warnings").hidden = false;
    $("warning-list").innerHTML = d.warnings.map((w) => `<li>${w}</li>`).join("");
  }

  $("timber").innerHTML =
    `<span>Brutto ${fmt(i.clt_gross_m2, 1)} m²</span><span>${fmt(i.clt_m3, 1)} m³</span>` +
    Object.entries(d.timber_m).map(([s, m]) => `<span>Limtre ${s}: ${fmt(m, 1)} m</span>`).join("");
  $("cutlist-body").innerHTML = d.clt
    .map((e) => `<tr><td>${e.kind}</td><td>${e.name}</td><td class="num">${e.thickness}</td>` +
                `<td class="num">${fmt(e.length)} × ${fmt(e.width)}</td><td class="num">${fmt(e.gross_m2, 1)}</td></tr>`)
    .join("");
  const toggle = (show) => {
    $("cutlist").hidden = !show;
    $("toggle-cutlist").textContent = show ? "Skjul elementliste" : "Vis elementliste";
  };
  $("toggle-cutlist").onclick = () => toggle($("cutlist").hidden);

  // Floor plan overlay (click the drawing to zoom, Esc to close)
  let planName = "plantegning";
  const loadPlan = () => {
    const f = `${BASE}${planName}.svg`;
    $("plan-img").src = f + "?" + Date.now();
    $("plan-open").href = f;
    $("plan-download").href = f;
    $("plan-download").download = planName + ".svg";
    document.querySelectorAll(".plan-tab").forEach((b) => b.classList.toggle("active", b.dataset.plan === planName));
  };
  if (!data.has_loft_plan) document.querySelector('.plan-tab[data-plan="plantegning_hems"]')?.remove();
  document.querySelectorAll(".plan-tab").forEach((b) => {
    b.onclick = () => { planName = b.dataset.plan; loadPlan(); };
  });
  const showPlan = (on) => {
    $("plan").hidden = !on;
    if (on) loadPlan();
  };
  $("open-plan").onclick = () => showPlan(true);
  $("close-plan").onclick = () => showPlan(false);
  $("plan-img").onclick = () => $("plan-img").parentElement.classList.toggle("zoomed");
  addEventListener("keydown", (e) => e.key === "Escape" && showPlan(false));
  if (new URLSearchParams(location.search).has("plan")) showPlan(true);

  // Selected products
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const prods = d.products ?? [];
  const card = (p, i) => {
    const figs = [];
    if (p.qty) figs.push(["Mengde", `${fmt(p.qty, 1)} ${esc(p.unit)}`]);
    figs.push(p.cost ? ["Anslag", `≈ ${fmt(p.cost)} kr`] : ["Pris", p.price ? `${fmt(p.price)} kr` : "på forespørsel"]);
    const links = [p.url && `<a href="${esc(p.url)}" target="_blank" rel="noopener">Produktside ↗</a>`,
                   ...(p.docs ?? []).map((x) => `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)} ↗</a>`)]
                  .filter(Boolean).join("");
    const detail = `
      ${p.price && p.cost ? `<p class="unitprice">${fmt(p.price)} kr per ${esc(p.unit)}</p>` : ""}
      ${p.parts_list?.length ? `<h4>Fra modellen</h4><ul>${p.parts_list.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
      ${p.notes?.length ? `<h4>Merknader</h4><ul>${p.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
      ${links ? `<h4>Dokumenter</h4><div class="links">${links}</div>` : ""}`;
    return `<article class="product">
      <div class="product-main">
        ${p.image ? `<img class="product-img" src="model/${esc(p.image)}" alt="${esc(p.name)}" loading="lazy">` : ""}
        <div class="product-title">
          <h3>${esc(p.name)}</h3>
          <p class="sup">${esc(p.supplier)}${p.variant ? " · " + esc(p.variant) : ""}</p>
        </div>
        <dl class="figures">${figs.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>
        <button class="more" aria-expanded="false" aria-controls="pd-${i}">Les mer</button>
      </div>
      <div class="product-detail" id="pd-${i}" hidden>${detail}</div>
    </article>`;
  };
  const cats = [...new Set(prods.map((p) => p.category))];
  const total = prods.reduce((a, p) => a + (p.cost ?? 0), 0);
  const unpriced = prods.filter((p) => !p.cost).length;
  $("product-list").innerHTML =
    `<p class="product-total">Anslag for prisede produkter: <strong>≈ ${fmt(total)} kr</strong>` +
    (unpriced ? ` <span class="muted">· ${unpriced} uten pris</span>` : "") + `</p>` +
    cats.map((c) => `<section class="product-group"><h3 class="cat">${esc(c)}</h3>` +
      prods.map((p, i) => [p, i]).filter(([p]) => p.category === c).map(([p, i]) => card(p, i)).join("") +
      `</section>`).join("");
  $("product-list").onclick = (e) => {
    const b = e.target.closest("button.more");
    if (!b) return;
    const det = document.getElementById(b.getAttribute("aria-controls"));
    const open = det.hidden;
    det.hidden = !open;
    b.setAttribute("aria-expanded", open);
    b.textContent = open ? "Vis mindre" : "Les mer";
  };
  const showProducts = (on) => ($("products").hidden = !on);
  $("open-products").onclick = () => showProducts(true);
  $("close-products").onclick = () => showProducts(false);
  addEventListener("keydown", (e) => e.key === "Escape" && showProducts(false));
  if (new URLSearchParams(location.search).has("produkter")) showProducts(true);
  $("close-cutlist").onclick = () => toggle(false);
}

// ── Picking (click, not drag) ─────────────────────────────────────────
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let downAt = null;
renderer.domElement.addEventListener("pointerdown", (e) => (downAt = [e.clientX, e.clientY]));
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
  pointer.set((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  raycaster.setFromCamera(pointer, camera);
  const hit = raycaster
    .intersectObject(root, true)
    .find((h) => h.object.isMesh && h.object.visible && visibleLayers.has(h.object.userData.layer)
      && !h.object.userData._ghost);
  if (measuring) { if (hit) measurePoint(hit.point); return; }
  select(hit ? hit.object : null);
});

// ── Dimensions ("Mål") and measuring tool ("Mål selv") ───────────────
const toV = ([x, y, z]) => new THREE.Vector3(x / 1000, z / 1000, -y / 1000);   // model mm (z up) → scene m
const dimMat = new THREE.LineBasicMaterial({ color: 0xffd166, depthTest: false, transparent: true });
const measMat = new THREE.LineBasicMaterial({ color: 0x4cc9f0, depthTest: false, transparent: true });
function label(text, pos, cls = "dim-label") {
  const el = document.createElement("div");
  el.className = cls; el.textContent = text;
  const o = new CSS2DObject(el); o.position.copy(pos); return o;
}
function line(points, mat) {
  const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), mat);
  l.renderOrder = 10; return l;
}
const dimGroup = new THREE.Group();
dimGroup.visible = false;
scene.add(dimGroup);
for (const d of data.dims ?? []) {
  const a = toV(d.a), b = toV(d.b), e = toV(d.ext);
  const A = a.clone().add(e), B = b.clone().add(e);
  dimGroup.add(line([A, B], dimMat));
  if (e.length() > 0) { dimGroup.add(line([a, A], dimMat)); dimGroup.add(line([b, B], dimMat)); }
  // ticks across the line
  const dir = B.clone().sub(A).normalize();
  const n = Math.abs(dir.y) > 0.9 ? new THREE.Vector3(0.12, 0, 0) : new THREE.Vector3(0, 0.12, 0);
  for (const P of [A, B]) dimGroup.add(line([P.clone().sub(n), P.clone().add(n)], dimMat));
  dimGroup.add(label(d.label, A.clone().add(B).multiplyScalar(0.5)));
}
const setDims = (on) => {
  dimGroup.visible = on;
  for (const o of dimGroup.children) if (o.isCSS2DObject) o.element.style.display = on ? "" : "none";
  $("toggle-dims").classList.toggle("active", on);
};
setDims(false);
$("toggle-dims").onclick = () => setDims(!dimGroup.visible);
if (new URLSearchParams(location.search).has("mal")) setDims(true);

let measuring = false, measStart = null;
const measGroup = new THREE.Group();
scene.add(measGroup);
function clearMeasure() {
  for (const o of [...measGroup.children]) { if (o.isCSS2DObject) o.element.remove(); measGroup.remove(o); }
  measStart = null;
}
function measurePoint(p) {
  const dot = new THREE.Mesh(new THREE.SphereGeometry(0.04, 12, 8),
    new THREE.MeshBasicMaterial({ color: 0x4cc9f0, depthTest: false }));
  dot.position.copy(p); dot.renderOrder = 11; measGroup.add(dot);
  if (!measStart) { measStart = p.clone(); $("measure-hint").textContent = "Klikk på punkt 2"; return; }
  measGroup.add(line([measStart, p], measMat));
  const mm = Math.round(measStart.distanceTo(p) * 1000);
  measGroup.add(label(`${fmt(mm)} mm`, measStart.clone().add(p).multiplyScalar(0.5), "dim-label measure"));
  measStart = null;
  $("measure-hint").textContent = "Klikk på to nye punkter, eller Esc for å avslutte";
}
const setMeasure = (on) => {
  measuring = on;
  $("toggle-measure").classList.toggle("active", on);
  $("measure-hint").hidden = !on;
  $("measure-hint").textContent = "Klikk på punkt 1";
  renderer.domElement.style.cursor = on ? "crosshair" : "";
  if (!on) clearMeasure();
  if (on) select(null);
};
$("toggle-measure").onclick = () => setMeasure(!measuring);
addEventListener("keydown", (e) => e.key === "Escape" && measuring && setMeasure(false));

// ── Loop ──────────────────────────────────────────────────────────────
addEventListener("resize", () => {
  camera.aspect = innerWidth / innerHeight;
  renderer.setSize(innerWidth, innerHeight);
  labelRenderer.setSize(innerWidth, innerHeight);
  updateViewOffset();
  if (!userMoved) fitView(root);
});
const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  controls.update();
  env.update(clock.getElapsedTime());
  renderer.render(scene, camera);
  labelRenderer.render(scene, camera);
});

// ── Fold the side panel down to just the title ──
{
  const panel = $("panel"), btn = $("toggle-panel");
  const setCollapsed = (on) => {
    panel.classList.toggle("collapsed", on);
    btn.textContent = on ? "+" : "−";
    btn.setAttribute("aria-expanded", String(!on));
    btn.setAttribute("aria-label", on ? "Vis meny" : "Skjul meny");
  };
  try { setCollapsed(localStorage.getItem("panelCollapsed") === "1"); } catch {}
  btn.onclick = () => {
    const on = !panel.classList.contains("collapsed");
    setCollapsed(on);
    try { localStorage.setItem("panelCollapsed", on ? "1" : "0"); } catch {}
  };
}

window.cabin = { scene, camera, controls, applyPreset, select, byLayer, env }; // for debugging


// ── Switch between designs (web/model/designs.json, written by build.py) ──
async function setupDesignSwitch() {
  let designs;
  try { designs = await (await fetch("model/designs.json?" + Date.now())).json(); } catch { return; }
  const keys = Object.keys(designs).filter((k) => k === DESIGN || !HIDDEN_DESIGNS.includes(k));
  if (keys.length < 2) return;
  const sel = document.createElement("select");
  sel.id = "design-switch";
  sel.setAttribute("aria-label", "Velg design");
  for (const k of keys) {
    const o = document.createElement("option");
    o.value = k; o.textContent = designs[k].name;
    if (DESIGN === k) o.selected = true;
    sel.append(o);
  }
  sel.onchange = () => {
    const q = new URLSearchParams(location.search);
    sel.value === DEFAULT_DESIGN ? q.delete("design") : q.set("design", sel.value);
    location.search = q.toString();
  };
  $("title").after(sel);
}
