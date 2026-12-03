"""Exterior CLT walls with openings."""

from __future__ import annotations

import math

from build123d import Solid

from .core import blocks, box, ext_t, opening_block, split_equal, wall_label, yz_prism
from .openings import _window_unit


# ── Exterior walls ───────────────────────────────────────────────────
def _vertical_gable(m, b, wall, label, W, t, z0, wall_h, wlen, ops, place):
    """Gable as vertical CLT elements from the floor up to the roof underside (tops cut
    to the roof pitch in the factory): no horizontal joint at the wall top and no separate
    gable triangle. Elements ≤ walls.gable_panel_width wide, split evenly."""
    tan = math.tan(math.radians(m.cfg["roof"]["pitch"]))
    zw = z0 + wall_h
    half = W / 2
    zu = lambda y: zw + min(y, W - y) * tan                  # roof underside (same as roof.py)
    x_at = b["x0"] if wall == "left" else b["x1"] - t
    pw = min(m.cfg["walls"].get("gable_panel_width", 2400), m.cfg["transport"]["max_width"])
    # Joints at the edges of corner outdoor rooms on this gable, the rest split evenly
    cuts = [0.0, wlen]
    for c in m.cfg.get("corner_rooms", []):
        on_this = c["corner"].startswith("x0") == (wall == "left")
        if on_this:
            edge = c["size"][1] - t if c["corner"].endswith("y0") else W - c["size"][1] - t
            if 0 < edge < wlen:
                cuts.append(edge)
    cuts = sorted(set(cuts))
    pieces = []
    for a, c in zip(cuts, cuts[1:]):
        pieces += [(a + u, seg) for u, seg in split_equal(c - a, pw)]
    for i, (u, seg) in enumerate(pieces):
        ya, yb = t + u, t + u + seg
        pts = [(ya, z0), (yb, z0), (yb, zu(yb))]
        if ya < half < yb:
            pts.append((half, zu(half)))
        pts.append((ya, zu(ya)))
        solid = yz_prism(pts, x_at, t)
        area = sum((p0[0] * p1[1] - p1[0] * p0[1]) for p0, p1 in zip(pts, pts[1:] + pts[:1])) / 2 / 1e6
        for o in ops:
            a, c = max(o["u0"], u), min(o["u1"], u + seg)
            if c <= a:
                continue
            if a > o["u0"] or c < o["u1"]:
                m.warnings.append(f"{o['name']}: elementskjøt går gjennom åpningen")
            solid = solid - place(wall, c - a, t + 2, o["height"], a, -1, o["sill"])
            area -= (c - a) * o["height"] / 1e6
        top = max(zu(ya), zu(yb), zu(half) if ya < half < yb else 0)
        m.panel(f"Yttervegg {label.lower()} {i+1}", "Yttervegg", t, seg, top - z0, solid, "clt_wall",
                net_m2=abs(area))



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
            vertical = not long_wall and m.cfg["walls"].get("gable") == "vertical"
            ops = [dict(o, u0=o["center"] - offset - o["width"] / 2, u1=o["center"] - offset + o["width"] / 2,
                        sill=o["sill"] + (wall_h if o.get("level") == "gable" else 0))
                   for o in m.cfg.get("openings", [])
                   if o["wall"] == wall and (o.get("level") != "gable" or vertical)
                   and (opening_block(m.cfg, o) or {}).get("name") == b["name"]]
            if not vertical:
                ops = _check_openings(m, label, wlen, wall_h, ops)

            if vertical:
                _vertical_gable(m, b, wall, label, W, t, z0, wall_h, wlen, ops, place)
            bevel = long_wall and m.cfg["walls"].get("bevel_top", False)
            tan_r = math.tan(math.radians(m.cfg["roof"]["pitch"]))
            for i, (u, seg) in enumerate([] if vertical else split_equal(wlen, max_len)):
                solid = place(wall, seg, t, wall_h, u, 0, 0)
                if bevel:
                    # Top edge milled to the roof pitch at the factory: the roof element bears on
                    # the full wall thickness (outer edge at wall height, inner edge t·tan higher)
                    zw_ = z0 + wall_h
                    yo, yi = (0, t) if wall == "front" else (W, W - t)
                    solid = solid + yz_prism([(yo, zw_), (yi, zw_), (yi, zw_ + t * tan_r)], x0 + u, seg)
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
