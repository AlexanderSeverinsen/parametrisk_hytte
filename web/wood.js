// Procedural CLT (massivtre) look for three.js meshes:
//  • lamination layers on all edges of a CLT element (alternating light/darker
//    layers with thin glue lines), from the element's thickness direction;
//  • spruce face texture (lamellas, growth rings, knots) on every CLT face –
//    untreated by default, or white wax (Osmo Dekorvoks 3111 Hvit) / light oil
//    where an interior finish region applies;
//  • stained fronts (layer kitchen_front): wood grain under a transparent coloured wax
//    (e.g. Osmo Dekorvoks Transparent 3131 Grønn) – the layer colour tints the grain.
// Everything is computed in the shader from world position: no UVs or images.

import * as THREE from "three";

const MAX_REGIONS = 4;
const FINISH = { white_wax: 1, oil_light: 2 };

const GLSL_NOISE = /* glsl */ `
  float wHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float wNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(wHash(i), wHash(i + vec2(1, 0)), u.x), mix(wHash(i + vec2(0, 1)), wHash(i + vec2(1, 1)), u.x), u.y);
  }
  float wFbm(vec2 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { s += a * wNoise(p); p *= 2.03; a *= 0.5; } return s; }

  // Spruce face: u across the lamellas, v along them (metres)
  uniform float uPlankW;                              // lamella / floor board width (m)
  uniform float uBoards;                              // 1 = floor boards: staggered end joints
  vec3 spruce(float u, float v) {
    float w = uPlankW;
    float k = floor(u / w);
    float hk = wHash(vec2(k, 7.3));
    float lu = u - k * w;
    vec3 light = vec3(0.93, 0.84, 0.66), dark = vec3(0.80, 0.64, 0.42);
    light *= 0.95 + 0.08 * hk;
    // growth rings: stretched along v, wavy
    float f = wFbm(vec2(lu * 18.0 + k * 3.1, v * 1.6 + k * 11.0));
    float rings = 0.5 + 0.5 * sin((lu * 95.0 + f * 9.0 + hk * 20.0));
    rings = smoothstep(0.55, 0.95, rings);
    vec3 col = mix(light, dark, rings * 0.55);
    // fine fibre streaks
    col *= 0.96 + 0.06 * wNoise(vec2(lu * 300.0, v * 4.0 + k));
    // knots: a few per lamella
    float cell = floor(v / 0.55);
    float hc = wHash(vec2(k, cell));
    if (hc > 0.62) {
      vec2 c = vec2(0.03 + 0.10 * wHash(vec2(cell, k + 1.7)), (cell + 0.2 + 0.6 * wHash(vec2(k + 3.3, cell))) * 0.55);
      float r = 0.006 + 0.012 * wHash(vec2(k * 1.3, cell * 2.1));
      vec2 d = vec2(lu, v) - c; d.y *= 0.55;
      float dist = length(d);
      float halo = smoothstep(r * 3.2, r, dist);
      col = mix(col, dark * 0.95, halo * 0.45);
      col = mix(col, vec3(0.45, 0.30, 0.16), smoothstep(r, r * 0.6, dist));
    }
    // lamella joint (thin darker line)
    if (uBoards < 0.5) col *= mix(0.86, 1.0, smoothstep(0.0, 0.0025, lu) * smoothstep(w, w - 0.0025, lu));
    // floor boards: each board its own tone, clear long-side and end joints.
    // Joint width follows the screen (fwidth) so it never gets thinner than ~1 px.
    if (uBoards > 0.5) {
      float len = 0.9 + 1.5 * wHash(vec2(k, 5.1));            // random lengths 0.9–2.4 m
      float vs = v + wHash(vec2(k, 9.7)) * 3.0;                // staggered per board
      float lv = mod(vs, len);
      float piece = floor(vs / len);
      col *= 0.94 + 0.10 * wHash(vec2(k, piece));              // tone per board piece (subtle)
      float fu = max(fwidth(u), 0.0008), fv = max(fwidth(v), 0.0008);
      float side = min(lu, w - lu), end = min(lv, len - lv);
      float js = 1.0 - smoothstep(0.6 * fu, 1.6 * fu, side);   // long-side joint
      float je = 1.0 - smoothstep(0.6 * fv, 1.6 * fv, end);    // end joint
      col *= 1.0 - 0.28 * max(js, je);                         // soft joints
      col *= mix(1.0, 1.02, smoothstep(1.6 * fu, 6.0 * fu, lu) * (1.0 - smoothstep(6.0 * fu, 14.0 * fu, lu)));  // soft bevel highlight
    }
    return col;
  }
`;

export function applyWood(mesh, finishes, floor = null) {
  const m = mesh.userData;
  const boards = m.layer === "floor_boards";
  const front = m.layer === "kitchen_front";
  const whitened = m.layer === "clt_worktop";        // white transparent wax (Osmo Dekorvoks 3186) under TopOil
  const blackened = m.layer === "clt_table_top";     // black transparent wax (Osmo Dekorvoks 3169) under TopOil
  const oiled = floor?.oil && (m.layer === "clt_floor" || m.layer === "clt_loft");   // pigmented hardwax oil, top face only
  const oil = new THREE.Color(oiled ? floor.oil : "#000000");
  const regions = finishes.filter((f) => f.layers.includes(m.layer)).slice(0, MAX_REGIONS);
  const hasPanel = Array.isArray(m.pn);

  const mat = mesh.material.clone();
  const base = mat.color.clone();
  const u = {
    uHasPanel: { value: hasPanel ? 1 : 0 },
    uPanelN: { value: new THREE.Vector3(...(m.pn ?? [0, 1, 0])).normalize() },
    uPanelO: { value: new THREE.Vector3(...(m.po ?? [0, 0, 0])) },
    uThick: { value: m.pt ?? 0.1 },
    uLayers: { value: m.pl ?? 3 },
    uRegionCount: { value: regions.length },
    uRMin: { value: Array.from({ length: MAX_REGIONS }, (_, i) => new THREE.Vector3(...(regions[i]?.min ?? [0, 0, 0]))) },
    uRMax: { value: Array.from({ length: MAX_REGIONS }, (_, i) => new THREE.Vector3(...(regions[i]?.max ?? [0, 0, 0]))) },
    uRType: { value: Array.from({ length: MAX_REGIONS }, (_, i) => FINISH[regions[i]?.type] ?? 0) },
    uBase: { value: new THREE.Vector3(base.r, base.g, base.b) },
    uPlankW: { value: boards ? (floor?.board ?? 95) / 1000 : 0.16 },
    uBoards: { value: boards ? 1 : 0 },
    uAlongX: { value: boards && (floor?.direction ?? "x") === "x" ? 1 : 0 },
    uFront: { value: front ? 1 : 0 },
    uWhite: { value: whitened ? 1 : 0 },
    uBlack: { value: blackened ? 1 : 0 },
    uOiled: { value: oiled ? 1 : 0 },
    uOil: { value: new THREE.Vector3(oil.r, oil.g, oil.b) },
  };
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, u);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vWPos;\nvarying vec3 vWNrm;")
      .replace("#include <worldpos_vertex>",
        "#include <worldpos_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvWNrm = normalize(mat3(modelMatrix) * objectNormal);");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>
        varying vec3 vWPos; varying vec3 vWNrm;
        uniform float uHasPanel; uniform vec3 uPanelN; uniform vec3 uPanelO; uniform float uThick; uniform float uLayers;
        uniform int uRegionCount; uniform vec3 uRMin[${MAX_REGIONS}]; uniform vec3 uRMax[${MAX_REGIONS}];
        uniform int uRType[${MAX_REGIONS}]; uniform vec3 uBase; uniform float uAlongX; uniform float uFront; uniform float uWhite; uniform float uBlack; uniform float uOiled; uniform vec3 uOil;
        ${GLSL_NOISE}`)
      .replace("#include <color_fragment>", `#include <color_fragment>
        vec3 N = normalize(cross(dFdx(vWPos), dFdy(vWPos)));   // flat face normal (GLB has no normals)
        vec3 col = diffuseColor.rgb;
        // face coordinates: u across the lamellas, v along them. Walls: lamellas
        // stand vertically; floors, ceilings and roof slopes: run across the length (x)
        bool vertical = abs(N.y) < 0.3;
        float uu = vertical ? (abs(N.x) > abs(N.z) ? vWPos.z : vWPos.x) : vWPos.x;
        float vv = vertical ? vWPos.y : dot(vWPos, normalize(cross(N, vec3(1.0, 0.0, 0.0))));
        if (uAlongX > 0.5 && !vertical) { uu = vWPos.z; vv = vWPos.x; }   // boards run along x
        vec3 wood = spruce(uu, vv);
        col = wood;                                      // untreated spruce everywhere by default
        if (uWhite > 0.5) col = mix(wood, vec3(0.96, 0.95, 0.92), 0.55);   // white wax, the grain shows through
        if (uBlack > 0.5) col = mix(wood, vec3(0.05, 0.05, 0.05), 0.82);   // black transparent wax, faint grain
        if (uOiled > 0.5 && N.y > 0.7) col = mix(wood, uOil, 0.65);         // pigmented floor oil (not the hems underside)
        if (uFront > 0.5) {                              // transparent coloured wax: the grain shows through
          float l = dot(wood, vec3(0.30, 0.59, 0.11));
          col = uBase * (0.45 + 0.85 * l);
        }
        // ── interior finish on wall faces turned into a region
        if (vertical) {
          for (int i = 0; i < ${MAX_REGIONS}; i++) {
            if (i >= uRegionCount) break;
            vec3 lo = uRMin[i] - 0.002, hi = uRMax[i] + 0.002;
            bool inside = all(greaterThanEqual(vWPos, lo)) && all(lessThanEqual(vWPos, hi));
            vec3 ctr = 0.5 * (uRMin[i] + uRMax[i]);
            if (inside && dot(N, ctr - vWPos) > 0.0) {
              if (uRType[i] == 1) col = mix(wood, vec3(0.97, 0.96, 0.93), 0.45);      // white wax, grain shows
              else col = wood * vec3(1.02, 0.99, 0.94);                                 // light oil
              break;
            }
          }
        }
        // ── lamination layers on the edges
        if (uHasPanel > 0.5 && abs(dot(N, uPanelN)) < 0.35) {
          float s = clamp(abs(dot(vWPos - uPanelO, uPanelN)) / uThick, 0.0, 0.9999);
          float li = floor(s * uLayers);
          float fr = fract(s * uLayers);
          float xl = mod(li, 2.0);                                   // cross layers show end grain
          vec3 edgeLight = uBase * 1.06, edgeDark = uBase * vec3(0.80, 0.72, 0.62);
          vec3 e = mix(edgeLight, edgeDark, xl);
          e *= 0.94 + 0.08 * wNoise(vec2(dot(vWPos, vec3(1.0, 0.0, 1.0)) * 40.0, li * 5.0));
          float glue = smoothstep(0.0, 0.05, fr) * smoothstep(1.0, 0.95, fr);
          col = mix(e * 0.7, e, glue);
        }
        diffuseColor.rgb = col;`);
  };
  mat.customProgramCacheKey = () => "wood-" + regions.map((r) => r.type).join(",") + (hasPanel ? "-p" : "") + (boards ? "-b" : "") + (front ? "-f" : "") + (whitened ? "-w" : "");
  mesh.material = mat;
}

// White metro tiles ("pariserfliser") in running bond with light grey grout.
// Tile size (m) from the data; grout width follows the screen so it never vanishes.
export function applyTiles(mesh, tile = [0.15, 0.075]) {
  const mat = mesh.material.clone();
  const u = { uTile: { value: new THREE.Vector2(tile[0], tile[1]) } };
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, u);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vTPos;")
      .replace("#include <worldpos_vertex>", "#include <worldpos_vertex>\nvTPos = (modelMatrix * vec4(transformed, 1.0)).xyz;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vTPos; uniform vec2 uTile;")
      .replace("#include <color_fragment>", `#include <color_fragment>
        vec3 N = normalize(cross(dFdx(vTPos), dFdy(vTPos)));
        float a = abs(N.y) < 0.3 ? (abs(N.x) > abs(N.z) ? vTPos.z : vTPos.x) : vTPos.x;
        float b = abs(N.y) < 0.3 ? vTPos.y : vTPos.z;
        float row = floor(b / uTile.y);
        float ua = a / uTile.x + 0.5 * mod(row, 2.0);
        float fa = fract(ua) * uTile.x, fb = fract(b / uTile.y) * uTile.y;
        float wa = max(fwidth(a), 0.0012), wb = max(fwidth(b), 0.0012);
        float ga = 1.0 - smoothstep(0.5 * wa, 1.5 * wa, min(fa, uTile.x - fa));
        float gb = 1.0 - smoothstep(0.5 * wb, 1.5 * wb, min(fb, uTile.y - fb));
        float grout = max(ga, gb);
        vec3 tileCol = vec3(0.96, 0.96, 0.94) * (0.97 + 0.04 * fract(sin(dot(vec2(floor(ua), row), vec2(12.9898, 78.233))) * 43758.5453));
        diffuseColor.rgb = mix(tileCol, vec3(0.78, 0.78, 0.76), grout);`);
  };
  mat.roughness = 0.25;
  mat.customProgramCacheKey = () => "tiles";
  mesh.material = mat;
}
