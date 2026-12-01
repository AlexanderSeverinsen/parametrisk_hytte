"""Exterior CLT walls with openings."""

from __future__ import annotations

from build123d import Solid

from .core import blocks, box, ext_t, opening_block, split_equal, wall_label
from .openings import _window_unit


# ── Exterior walls ───────────────────────────────────────────────────
def _check_openings(m, wall_name, wlen, wall_h, ops):
    edge = m.cfg["walls"].get("min_edge_distance", 100)
    lintel = m.cfg["walls"].get("min_lintel", 200)
    ops = sorted(ops, key=lambda o: o["u0"])
    for o in ops:
        if o["u0"] < edge or o["u1"] > wlen - edge:
            m.warnings.append(f"{o['name']}: for nær kanten av {wall_name.lower()} (min {edge} mm)")
        if wall_h - (o["sill"] + o["height"]) < lintel:
            m.warnings.append(f"{o['name']}: for lite massivtre over åpningen (min {lintel} mm)")
    for a, b in zip(ops, ops[1:]):
        if b["u0"] - a["u1"] < edge:
            m.warnings.append(f"{a['name']} og {b['name']} ligger for tett i {wall_name.lower()}")
    return ops


def _exterior_walls(m, W, z0, wall_h):
    t = ext_t(m.cfg)
    max_len = m.cfg["transport"]["max_length"]

    for b in blocks(m.cfg):
        x0, x1 = b["x0"], b["x1"]

        def place(wall, du, dw, dv, u, w, v, x0=x0, x1=x1) -> Solid:
            """u along wall, w inwards from outer face, v up from floor."""
            z = z0 + v
            if wall == "front":
                return box(du, dw, dv, x0 + u, w, z)
            if wall == "back":
                return box(du, dw, dv, x0 + u, W - w - dw, z)
            if wall == "left":
                return box(dw, du, dv, x0 + w, t + u, z)
            return box(dw, du, dv, x1 - w - dw, t + u, z)

        # Front/back run the full length of the volume; gables fit between them.
        for wall in ("front", "back", "left", "right"):
            long_wall = wall in ("front", "back")
            wlen = x1 - x0 if long_wall else W - 2 * t
            offset = x0 if long_wall else t      # opening centres are absolute (x or y)
            label = wall_label(m.cfg, b, wall)
            ops = [dict(o, u0=o["center"] - offset - o["width"] / 2, u1=o["center"] - offset + o["width"] / 2)
                   for o in m.cfg.get("openings", [])
                   if o["wall"] == wall and o.get("level") != "gable"
                   and (opening_block(m.cfg, o) or {}).get("name") == b["name"]]
            ops = _check_openings(m, label, wlen, wall_h, ops)

            for i, (u, seg) in enumerate(split_equal(wlen, max_len)):
                solid = place(wall, seg, t, wall_h, u, 0, 0)
                open_area = 0.0
                for o in ops:
                    a, c = max(o["u0"], u), min(o["u1"], u + seg)
                    if c <= a:
                        continue
                    if a > o["u0"] or c < o["u1"]:
                        m.warnings.append(f"{o['name']}: elementskjøt går gjennom åpningen")
                    solid = solid - place(wall, c - a, t + 2, o["height"], a, -1, o["sill"])
                    open_area += (c - a) * o["height"] / 1e6
                n = f" {i+1}" if wlen > max_len else ""
                m.panel(f"Yttervegg {label.lower()}{n}", "Yttervegg", t, seg, wall_h,
                        solid, "clt_wall", net_m2=seg * wall_h / 1e6 - open_area)

            for o in ops:
                if o["kind"] == "window" and m.cfg.get("window"):
                    _window_unit(m, o["name"], lambda du, dw, dv, u, w, v, wall=wall: place(wall, du, dw, dv, u, w, v),
                                 o["u0"], o["u1"], o["sill"], o["sill"] + o["height"])
                    m.door_cuts.append(place(wall, o["u1"] - o["u0"], 10, o["height"], o["u0"], (t - 10) / 2, o["sill"]))
                    continue
                leaf = "glass" if o["kind"] == "window" else "door"
                thick = 10 if leaf == "glass" else 40
                sol = place(wall, o["u1"] - o["u0"], thick, o["height"], o["u0"], (t - thick) / 2, o["sill"])
                if o.get("style"):
                    m.door_cuts.append(sol)
                else:
                    m.add(o["name"], leaf, sol)
            m.area("Yttervegg (utvendig)", (wlen + (0 if long_wall else 2 * t)) * wall_h / 1e6
                   - sum((o["u1"] - o["u0"]) * o["height"] for o in ops) / 1e6)
