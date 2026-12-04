"""Export the model for the website: web/model/cabin.glb + web/model/cabin.json.

The GLB has one node per part. Each node carries `extras` (layer, group,
section, length) which three.js exposes as `object.userData`.
Coordinates are converted from mm / Z-up (build123d) to metres / Y-up (glTF).
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np

from model import web_layers

def _srgb_to_linear(hex_color: str) -> list[float]:
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out


def to_scene(x, y, z):
    """Model mm (z up) → scene metres (y up)."""
    return [x / 1000, z / 1000, -y / 1000]


def panel_info(part, model) -> dict:
    """Thickness direction and a point on the main face of a CLT element, for drawing
    its lamination layers on the edges. Largest planar face = main face."""
    th = part.meta.get("clt")
    if not th:
        return {}
    try:
        f = max(part.solid.faces(), key=lambda f: f.area)
        n, c = f.normal_at(), f.center()
    except Exception:
        return {}
    layers = 3 if th <= 100 else (5 if th <= 160 else 7)
    nn = to_scene(n.X, n.Y, n.Z)
    return {"pn": [round(v, 5) for v in [nn[0] * 1000, nn[1] * 1000, nn[2] * 1000]],
            "po": [round(v, 4) for v in to_scene(c.X, c.Y, c.Z)], "pt": th / 1000, "pl": layers}


def site_data(model):
    """Position, orientation and (calibrated) horizon for the sun controls."""
    from zoneinfo import ZoneInfo
    from model.sun import calibrate
    st = model.cfg.get("site")
    if not st:
        return None
    hz, _ = calibrate(st["horizon"], st.get("observations", []), st["lat"], st["lon"],
                      ZoneInfo(st.get("timezone", "Europe/Oslo")))
    return dict(name=st.get("name", ""), lat=st["lat"], lon=st["lon"], year=st.get("year", 2026),
                front_azimuth=st["front_azimuth"], horizon=[list(p) for p in hz])


def finishes(model) -> list[dict]:
    out = []
    for f in model.cfg.get("interior_finish", []):
        (x0, x1), (y0, y1), (z0, z1) = sorted(f["x"]), sorted(f["y"]), sorted(f["z"])
        a, b = to_scene(x0, y1, z0), to_scene(x1, y0, z1)
        out.append(dict(name=f["name"], product=f.get("product", ""), type=f["finish"],
                        min=a, max=b, layers=f.get("layers", ["clt_wall", "clt_interior"])))
    return out


def write_glb(model, path: Path, tolerance=2.0):
    colors = model.cfg["colors"]
    layers = list(dict.fromkeys(p.layer for p in model.parts))
    materials = []
    for layer in layers:
        mat = {
            "name": layer,
            "pbrMetallicRoughness": {
                "baseColorFactor": _srgb_to_linear(colors.get(layer, "#cccccc")) + [1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.85,
            },
        }
        if layer.startswith("glass"):
            mat["pbrMetallicRoughness"]["baseColorFactor"][3] = 0.45 if layer == "glass" else 0.7
            mat["pbrMetallicRoughness"]["roughnessFactor"] = 0.1
            mat["alphaMode"] = "BLEND"
            mat["doubleSided"] = True
        materials.append(mat)

    blob = bytearray()
    views, accessors, meshes, nodes = [], [], [], []

    def add_view(data: bytes, target: int) -> int:
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob.extend(data)
        return len(views) - 1

    for p in model.parts:
        verts, tris = p.solid.tessellate(tolerance, 0.3)
        if not tris:
            continue
        # mm Z-up → m Y-up
        pos = np.array([(v.X, v.Z, -v.Y) for v in verts], dtype=np.float32) / 1000.0
        idx = np.array(tris, dtype=np.uint32).ravel()

        pv = add_view(pos.tobytes(), 34962)
        accessors.append({"bufferView": pv, "componentType": 5126, "count": len(pos), "type": "VEC3",
                          "min": pos.min(axis=0).tolist(), "max": pos.max(axis=0).tolist()})
        iv = add_view(idx.tobytes(), 34963)
        accessors.append({"bufferView": iv, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
        meshes.append({"name": p.name, "primitives": [{
            "attributes": {"POSITION": len(accessors) - 2},
            "indices": len(accessors) - 1,
            "material": layers.index(p.layer),
        }]})
        extras = {"layer": p.layer, **p.meta}
        if p.layer.startswith("clt"):
            extras.update(panel_info(p, model))
        nodes.append({"name": p.name, "mesh": len(meshes) - 1, "extras": extras})

    gltf = {
        "asset": {"version": "2.0", "generator": "thecabin build.py"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))

    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def dimensions(model) -> list[dict]:
    """Key dimensions for the website: a, b = end points on the building (mm, z up),
    ext = offset from the building to the dimension line."""
    from model import blocks
    c, i = model.cfg["cabin"], model.info
    L, W = c["length"], c["width"]
    front = -(model.cfg.get("open_deck", {}).get("depth", 0) + i.get("deck_stair_run", 0) + 1200)
    dims = [
        dict(a=[0, 0, 0], b=[L, 0, 0], ext=[0, front, 0], label=f"{L:,.0f}".replace(",", " ")),
        dict(a=[L, 0, 0], b=[L, W, 0], ext=[1800, 0, 0], label=f"{W:,.0f}".replace(",", " ")),
    ]
    edges = sorted({x for b in blocks(model.cfg) for x in (b["x0"], b["x1"])})
    for a, b in zip(edges, edges[1:]):
        dims.append(dict(a=[a, W, 0], b=[b, W, 0], ext=[0, 1500, 0], label=f"{b - a:,.0f}".replace(",", " ")))
    zf, zw, zr = i["floor_level"], i["wall_top"], i["ridge_height"]
    dims += [
        dict(a=[0, W, 0], b=[0, W, zf], ext=[-1500, 0, 0], label=f"gulv {zf:,.0f}".replace(",", " ")),
        dict(a=[0, W, zf], b=[0, W, zw], ext=[-1500, 0, 0], label=f"vegg {zw - zf:,.0f}".replace(",", " ")),
        dict(a=[0, W / 2, 0], b=[0, W / 2, zr], ext=[-2600, 0, 0], label=f"møne {zr:,.0f}".replace(",", " ")),
    ]
    if model.loft_slabs:            # hems as CLT slabs: height under the ridge and the 1,9 m lines
        import math
        sl = model.loft_slabs
        x0, x1 = min(s_["x0"] for s_ in sl), max(s_["x1"] for s_ in sl)
        y0, y1 = min(s_["y0"] for s_ in sl), max(s_["y1"] for s_ in sl)
        top = max(s_["top"] for s_ in sl)                       # above the floor
        tan = math.tan(math.radians(model.cfg["roof"]["pitch"]))
        wall_h = c["wall_height"]
        zl = zf + top
        ridge_free = wall_h + W / 2 * tan - top
        xm = (x0 + x1) / 2
        dims.append(dict(a=[xm, W / 2, zl], b=[xm, W / 2, zl + ridge_free], ext=[0, 0, 0], inside=True,
                         label=f"hems under mønet {ridge_free:,.0f}".replace(",", " ")))
        dims.append(dict(a=[xm, y0 + 300, zf], b=[xm, y0 + 300, zf + top - 100], ext=[0, 0, 0], inside=True,
                         label=f"under hems {top - 100:,.0f}".replace(",", " ")))
        d19 = (1900 + top - wall_h) / tan                     # distance from the eave where free height = 1,9 m
        band = W - 2 * d19
        for yy in (d19, W - d19):
            if y0 < yy < y1:
                dims.append(dict(a=[x0, yy, zl], b=[x1, yy, zl], ext=[0, 0, 0], inside=True,
                                 label="1,9 m fri høyde"))
                dims.append(dict(a=[x1 - 300, yy, zl], b=[x1 - 300, yy, zl + 1900], ext=[0, 0, 0], inside=True,
                                 label="1 900"))
        if band > 0:
            dims.append(dict(a=[x0 + 400, d19, zl], b=[x0 + 400, W - d19, zl], ext=[0, 0, 0], inside=True,
                             label="≥ 1,9 m: " + f"{band:,.0f}".replace(",", " ") + " mm bred"
                                   + (" (< 600 – teller ikke)" if band < 600 else "")))
    if model.loft:
        lf = model.loft
        x = (lf["x0"] + lf["x1"]) / 2
        z_hems = i["loft_level"]
        dims.append(dict(a=[x, W / 2 + 300, z_hems], b=[x, W / 2 + 300, z_hems + i["loft_max_h"]],
                         ext=[0, 0, 0], label=f"hems fri høyde {i['loft_max_h']:,.0f}".replace(",", " "), inside=True))
        dims.append(dict(a=[x, W / 2 + 300, zf], b=[x, W / 2 + 300, zw], ext=[0, 0, 0],
                         label=f"under hems {zw - zf:,.0f}".replace(",", " "), inside=True))
    return dims


def write_json(model, cut_rows, timber, path: Path, layer_labels, products=()):
    c = model.cfg["cabin"]
    data = {
        "name": c["name"],
        "size_mm": [c["length"], c["width"]],
        "info": {k: round(v, 2) for k, v in model.info.items() if isinstance(v, (int, float))},
        "areas_m2": {k: round(v, 1) for k, v in model.areas.items()},
        "timber_m": timber,
        "cutlist": cut_rows,
        "warnings": model.warnings,
        "layers": {k: v for k, v in layer_labels.items() if any(p.layer == k for p in model.parts)},
        **web_layers(),
        "floor": {**{k: model.cfg.get("floor_finish", {}).get(k) for k in ("board", "direction")},
                  "oil": model.cfg.get("floor", {}).get("oil_color")},
        "tile": (model.cfg.get("wall_tiles") or [{}])[0].get("tile", [150, 75]),
        "has_loft_plan": bool(model.loft),
        "site": site_data(model),
        "rooms": [dict(name=r["name"], area=round(r["area"], 1)) for r in model.rooms],
        "products": list(products),
        "covering": {k: round(v, 1) for k, v in (model.covering or {}).items()},
        "dims": dimensions(model),
        "finishes": finishes(model),
        "clt": [dict(name=e.name, kind=e.kind, thickness=e.thickness, length=e.length, width=e.width,
                     gross_m2=round(e.gross_m2, 2), net_m2=round(e.net_m2, 2)) for e in model.clt],
        "colors": model.cfg["colors"],
    }
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False))


def export(model, cut_rows, timber, out: Path, layer_labels, products=()):
    """Write the GLB and JSON for one design into `out` (e.g. web/model or web/model/<design>)."""
    out.mkdir(parents=True, exist_ok=True)
    write_glb(model, out / "cabin.glb")
    write_json(model, cut_rows, timber, out / "cabin.json", layer_labels, products)
    return out
