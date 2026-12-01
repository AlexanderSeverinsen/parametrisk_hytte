// Procedural surroundings for the cabin: sky, sea in front, terrain, mountains
// behind, trees and rocks. Everything is generated here – no external assets.
//
// Coordinates: metres, y up. The cabin's front faces +z (towards the sea),
// the back faces -z (towards the mountains).

import * as THREE from "three";
import { Sky } from "three/addons/objects/Sky.js";

// ── Small deterministic noise ─────────────────────────────────────────
function mulberry32(seed) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const hash = (x, y) => {
  const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return s - Math.floor(s);
};
function valueNoise(x, y) {
  const xi = Math.floor(x), yi = Math.floor(y);
  const xf = x - xi, yf = y - yi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  const a = hash(xi, yi), b = hash(xi + 1, yi), c = hash(xi, yi + 1), d = hash(xi + 1, yi + 1);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}
function fbm(x, y, oct = 5) {
  let sum = 0, amp = 0.5, f = 1;
  for (let i = 0; i < oct; i++) { sum += amp * valueNoise(x * f, y * f); f *= 2; amp *= 0.5; }
  return sum;
}
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

export const SEA_LEVEL = -2.5;

export function buildEnvironment(scene, renderer, { center, sunDir }) {
  const group = new THREE.Group();
  group.name = "environment";
  const cx = center.x, cz = center.z;

  // ── Terrain height: flat at the cabin, down to the shore in front, up behind,
  //    with a mountain range far behind
  function height(x, z) {
    const dx = x - cx, dz = z - cz;             // dz > 0 towards the sea
    const r = Math.hypot(dx * 0.8, dz);
    const flat = smooth(9, 22, r);              // 0 at the cabin, 1 further out
    let h = (fbm(x * 0.03, z * 0.03) - 0.5) * 3 * flat;
    h += dz > 6 ? -0.28 * (dz - 6) * (1 + 0.25 * Math.sin(x * 0.04)) : 0;  // down to the shore ~10 m in front
    if (dz > -25 && dx < -14) h -= 0.22 * (-dx - 14) * smooth(-25, 0, dz);  // a bay wrapping round the left side
    h += dz < -12 ? 0.07 * (-dz - 12) + fbm(x * 0.02, z * 0.02) * 4 * smooth(-12, -60, dz) : 0;
    // Mountains: ridged noise rising behind
    const m = smooth(-330, -520, dz);           // mountain range far behind
    if (m > 0) {
      const ridge = 1 - Math.abs(fbm(x * 0.004 + 3, z * 0.004, 5) * 2 - 1);
      h += m * (50 + 190 * ridge * ridge + 40 * fbm(x * 0.012, z * 0.012));
    }
    return h;
  }

  // ── Terrain mesh with vertex colours by height and slope
  const size = 1700, seg = 300;
  const geo = new THREE.PlaneGeometry(size, size, seg, seg).rotateX(-Math.PI / 2);
  geo.translate(cx, 0, cz - 560);
  const pos = geo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  const cGrass = new THREE.Color(0x6f8250), cHeath = new THREE.Color(0x8b8659), cRock = new THREE.Color(0x7c7f82);
  const cSnow = new THREE.Color(0xf1f4f7), cShore = new THREE.Color(0x9a9282), c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getZ(i);
    const h = height(x, z);
    pos.setY(i, h);
    const n = fbm(x * 0.08, z * 0.08, 3);
    if (h < SEA_LEVEL + 1.2) c.copy(cShore).lerp(cRock, n * 0.4);
    else if (h < 25) c.copy(cGrass).lerp(cHeath, smooth(0.35, 0.75, n));
    else if (h < 120) c.copy(cHeath).lerp(cRock, smooth(20, 90, h + n * 30));
    else c.copy(cRock).lerp(cSnow, smooth(120, 165, h + n * 30));
    colors.set([c.r, c.g, c.b], i * 3);
  }
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  geo.computeVertexNormals();
  const terrain = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95, flatShading: true }));
  terrain.receiveShadow = true;
  group.add(terrain);

  // ── Sea: a gently moving surface that reflects the sky
  const seaGeo = new THREE.PlaneGeometry(2400, 1400, 160, 90).rotateX(-Math.PI / 2);
  seaGeo.translate(cx, SEA_LEVEL, cz + 700);
  const seaBase = Float32Array.from(seaGeo.attributes.position.array);
  const sea = new THREE.Mesh(seaGeo, new THREE.MeshStandardMaterial({
    color: 0x24566b, roughness: 0.12, metalness: 0.35, flatShading: true,
  }));
  group.add(sea);

  // ── Sky and sun, matched to the scene's directional light
  const sky = new Sky();
  sky.scale.setScalar(10000);
  const u = sky.material.uniforms;
  u.turbidity.value = 4; u.rayleigh.value = 1.4; u.mieCoefficient.value = 0.004; u.mieDirectionalG.value = 0.85;
  u.sunPosition.value.copy(sunDir);
  scene.add(sky);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const skyScene = new THREE.Scene();
  const skyCopy = new Sky(); skyCopy.scale.setScalar(10000);
  Object.assign(skyCopy.material.uniforms, THREE.UniformsUtils.clone(u));
  skyCopy.material.uniforms.sunPosition.value.copy(sunDir);
  skyScene.add(skyCopy);
  const envMap = pmrem.fromScene(skyScene).texture;

  // ── Trees (low-poly conifers and a few birches) and rocks, as instanced meshes
  const rand = mulberry32(7);
  const spots = [];
  for (let i = 0; i < 4000 && spots.length < 900; i++) {
    const x = cx + (rand() - 0.5) * 360;
    const z = cz + 30 - rand() * 210;
    const dz = z - cz, r = Math.hypot(x - cx, dz);
    const h = height(x, z);
    if (r < 22 || h < SEA_LEVEL + 1.5 || h > 55) continue;
    if (r < 45 && rand() > 0.35) continue;      // sparse near the cabin
    if (dz > -8 && r < 80) continue;            // keep the sea side and the default view open
    if (dz > 6 && rand() > 0.15) continue;      // only a few trees towards the sea
    if (fbm(x * 0.04 + 9, z * 0.04) < 0.42 && rand() > 0.25) continue;   // clusters
    spots.push([x, h, z, 0.6 + rand() * 0.9, rand()]);
  }
  const trunkGeo = new THREE.CylinderGeometry(0.12, 0.2, 1, 6).translate(0, 0.5, 0);
  const crownGeo = new THREE.ConeGeometry(1, 1, 7).translate(0, 0.5, 0);
  const trunks = new THREE.InstancedMesh(trunkGeo, new THREE.MeshStandardMaterial({ color: 0x5b4632, roughness: 1 }), spots.length);
  const crowns = new THREE.InstancedMesh(crownGeo, new THREE.MeshStandardMaterial({ roughness: 0.9, flatShading: true }), spots.length * 2);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
  const greens = [0x2f4a2c, 0x35532f, 0x3d5c34, 0x2a4228].map((g) => new THREE.Color(g));
  let k = 0;
  spots.forEach(([x, h, z, sc, rr], i) => {
    const H = 6 * sc + 3;
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rr * 6.28);
    m4.compose(p.set(x, h - 0.2, z), q, s.set(1, H * 0.35, 1));
    trunks.setMatrixAt(i, m4);
    // Two stacked cones per tree
    for (const [y0, r, hh] of [[0.25, 0.32, 0.55], [0.55, 0.22, 0.45]]) {
      m4.compose(p.set(x, h + H * y0, z), q, s.set(H * r, H * hh, H * r));
      crowns.setMatrixAt(k, m4);
      crowns.setColorAt(k, greens[Math.floor(rr * greens.length)]);
      k++;
    }
  });
  crowns.count = k;
  trunks.castShadow = crowns.castShadow = true;
  group.add(trunks, crowns);

  const rockGeo = new THREE.DodecahedronGeometry(1, 0);
  const rocks = new THREE.InstancedMesh(rockGeo, new THREE.MeshStandardMaterial({ color: 0x86898c, roughness: 1, flatShading: true }), 140);
  let nr = 0;
  for (let i = 0; i < 2000 && nr < 140; i++) {
    const x = cx + (rand() - 0.5) * 220;
    const z = cz + 4 + rand() * 16 - (rand() < 0.35 ? 70 : 0);
    const h = height(x, z);
    if (Math.hypot(x - cx, z - cz) < 13 || h < SEA_LEVEL - 0.6) continue;
    const sc = 0.3 + rand() ** 2 * 2.2;
    m4.compose(p.set(x, h - sc * 0.3, z),
      q.setFromEuler(new THREE.Euler(rand() * 3, rand() * 3, rand() * 3)), s.set(sc * 1.3, sc * 0.8, sc));
    rocks.setMatrixAt(nr++, m4);
  }
  rocks.count = nr;
  rocks.castShadow = rocks.receiveShadow = true;
  group.add(rocks);

  scene.add(group);

  // ── Switching on/off restores the plain studio look
  const plain = { background: scene.background, fog: scene.fog, environment: scene.environment };
  const horizon = new THREE.Color(0xc9d6df);
  function setVisible(on) {
    group.visible = sky.visible = on;
    scene.background = on ? null : plain.background;
    scene.fog = on ? new THREE.FogExp2(horizon, 0.0012) : plain.fog;
    scene.environment = on ? envMap : plain.environment;
  }
  setVisible(true);

  function update(t) {
    if (!group.visible) return;
    const a = seaGeo.attributes.position;
    for (let i = 0; i < a.count; i++) {
      const x = seaBase[i * 3], z = seaBase[i * 3 + 2];
      a.array[i * 3 + 1] = SEA_LEVEL + 0.12 * Math.sin(x * 0.08 + t * 0.9) + 0.08 * Math.sin(z * 0.11 - t * 1.3)
        + 0.05 * Math.sin((x + z) * 0.21 + t * 1.7);
    }
    a.needsUpdate = true;
    seaGeo.computeVertexNormals();
  }

  function setSun(dir) {                 // move the sky's sun (the env map keeps its first lighting)
    u.sunPosition.value.copy(dir);
  }

  return { group, setVisible, update, height, setSun };
}
