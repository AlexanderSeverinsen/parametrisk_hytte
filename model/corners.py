"""Covered outdoor rooms in corners of the cabin (e.g. south-east and north-west).

The square volume keeps its full roof. In a corner the exterior walls are opened from
the floor up to `height`: the CLT wall above stays as a band that works as a deep beam
and rests on a glulam column at the corner. Two inner CLT walls close the heated part
towards the outdoor room (their tops follow the roof). The outdoor floor is a thinner
CLT element on the same beams (lower than inside, for asphalt membrane + battens +
deck boards), with its own beam and piers under the inner edge.
"""

from __future__ import annotations

from build123d import Align, Cylinder, Pos

from .core import box, ext_t, wall_out, yz_prism
from .foundation import _deck_boards

CUT_LAYERS = {"clt_wall", "wall_membrane", "wall_battens", "cladding", "cladding_flashing", "clt_floor"}


def corner_rects(cfg):
    """Outdoor-room rectangles (x0, x1, y0, y1) from the outside of the CLT, per [[corner_rooms]]."""
    L, W = cfg["cabin"]["length"], cfg["cabin"]["width"]
    out = []
    for c in cfg.get("corner_rooms", []):
        a, b = c["size"]
        x0, x1 = (0, a) if c["corner"].startswith("x0") else (L - a, L)
        y0, y1 = (0, b) if c["corner"].endswith("y0") else (W - b, W)
        out.append((c, (x0, x1, y0, y1)))
    return out


def _corner_rooms(m, L, W, z_pier, z_beam, z_floor, roof):
    rooms = corner_rects(m.cfg)
    if not rooms:
        return
    t, wo = ext_t(m.cfg), wall_out(m.cfg)
    fl = m.cfg["floor"]
    zu = roof["zu"]
    fd = m.cfg["foundation"]
    m.corner_rooms = []
    for c, (x0, x1, y0, y1) in rooms:
        cx0, cy0 = c["corner"][:2] == "x0", c["corner"][2:] == "y0"
        h = c.get("height", 2100)
        # 1. Open the corner: cut walls, cladding and the indoor floor element up to the band
        far = wo + 200
        cut = box((x1 - x0) + far, (y1 - y0) + far, z_floor + h - (z_pier - 400),
                  x0 - (far if cx0 else 0), y0 - (far if cy0 else 0), z_pier - 400)
        cut_floor = box(x1 - x0, y1 - y0, fl["clt"] + 2, x0, y0, z_beam - 1)
        removed = {}
        for p in m.parts:
            if p.layer not in CUT_LAYERS:
                continue
            bb = p.solid.bounding_box()
            if bb.max.X <= x0 - far or bb.min.X >= x1 + far or bb.max.Y <= y0 - far or bb.min.Y >= y1 + far:
                continue
            v0 = p.solid.volume
            p.solid = p.solid - (cut_floor if p.layer == "clt_floor" else cut)
            if p.layer == "clt_wall":
                removed[p.name] = removed.get(p.name, 0) + (v0 - p.solid.volume)
        # Net area of the cut wall elements (removed volume / thickness)
        for e in m.clt:
            if e.name in removed:
                e.net_m2 -= removed[e.name] / e.thickness / 1e6
        # 2. Inner walls towards the outdoor room (exterior walls of the heated part)
        name = c["name"]
        if cy0:      # wall parallel to the eave at y = y1 (inside the heated part: y1 … y1 + t)
            yb0, yb1 = y1, y1 + t
        else:
            yb0, yb1 = y0 - t, y0
        xa0, xa1 = (t, x1) if cx0 else (x0, L - t)
        zb_top = zu(yb0 if cy0 else yb1)              # roof underside on the outdoor-room side
        m.panel(f"{name} – vegg langs x", "Yttervegg", t, xa1 - xa0, zb_top - z_floor,
                box(xa1 - xa0, t, zb_top - z_floor, xa0, yb0, z_floor), "clt_wall")
        if cx0:      # wall perpendicular to the eave at x = x1 (x1 … x1 + t), sloping top
            xw = x1
        else:
            xw = x0 - t
        ya, yb_ = (t, y1 + t) if cy0 else (y0 - t, W - t)
        pts = [(ya, z_floor), (yb_, z_floor), (yb_, zu(yb_)), (ya, zu(ya))]
        m.panel(f"{name} – vegg langs y", "Yttervegg", t, yb_ - ya, max(zu(ya), zu(yb_)) - z_floor,
                yz_prism(pts, xw, t), "clt_wall")
        # Doors in the inner walls ("x": the wall along x, centre = x; "y": along y, centre = y)
        walls_ = {"x": (yb0, yb1), "y": (xw, xw + t)}
        inner = [p for p in m.parts[-2:] if p.layer == "clt_wall"]     # the two inner walls just added
        for d in c.get("doors", []):
            u0, u1 = d["center"] - d["width"] / 2, d["center"] + d["width"] / 2
            dh = d.get("height", 2100)
            if d["wall"] == "x":
                hole = box(u1 - u0, t + 2, dh, u0, yb0 - 1, z_floor)
                leaf = box(u1 - u0 - 20, 40, dh - 10, u0 + 10, (yb0 + yb1) / 2 - 20, z_floor)
            else:
                hole = box(t + 2, u1 - u0, dh, xw - 1, u0, z_floor)
                leaf = box(40, u1 - u0 - 20, dh - 10, xw + t / 2 - 20, u0 + 10, z_floor)
            for p in inner:
                p.solid = p.solid - hole
            if not d.get("style"):                     # detailed doors (door_styles) are drawn by _doors
                m.add(d.get("name", "Dør"), "door", leaf, kind=d.get("kind", "Dør"))
            m.corner_doors.append(dict(room=name, wall=d["wall"], u0=u0, u1=u1, n0=walls_[d["wall"]][0],
                                       n1=walls_[d["wall"]][1], name=d.get("name", "Dør"), out_side=_outside(c, d["wall"]),
                                       style=d.get("style"), hinge=d.get("hinge", "start"), height=dh))
        # Unheated storage next to the outdoor room: closed with a CLT ceiling at wall height
        st = c.get("store")
        if st:
            # one or more rectangles (wall centrelines) – e.g. an L-shaped bod around a wardrobe niche
            rects = st.get("rects") or [[*st["x"], *st["y"]]]
            ct = st.get("ceiling_clt", 80)
            zc = z_floor + m.cfg["cabin"]["wall_height"]
            area = sum(abs(r[1] - r[0]) * abs(r[3] - r[2]) for r in rects) / 1e6
            # Ceiling: one element over everything (e.g. bod + wardrobe niche) if given, else one per rectangle
            ceilings = ([] if st.get("ceiling") is False                 # open to the roof (walls go to the roof)
                        else [st["ceiling"]] if st.get("ceiling") else rects)
            for k, (sx0, sx1, sy0, sy1) in enumerate(ceilings):
                (sx0, sx1), (sy0, sy1) = sorted((sx0, sx1)), sorted((sy0, sy1))
                name_ = f"{st.get('name', 'Bod')} – himling" + (f" {k + 1}" if len(ceilings) > 1 else "")
                m.panel(name_, "Himling", ct, sx1 - sx0, sy1 - sy0,
                        box(sx1 - sx0, sy1 - sy0, ct, sx0, sy0, zc), "clt_interior")
            m.unheated.append(dict(name=st.get("name", "Bod"), rects=rects, area=area))
        # 3. Glulam column on the outer corner, under the bands
        cw, cd = c.get("column", [140, 140])
        colx = x0 if cx0 else x1 - cw
        coly = y0 if cy0 else y1 - cd
        z_col0 = z_beam + c.get("floor_clt", 80)
        m.board("Uterom", "Limtrestolpe", (cw, cd), z_floor + h - z_col0,
                box(cw, cd, z_floor + h - z_col0, colx, coly, z_col0))
        # 4. Outdoor floor: thinner CLT on the beams, own beam + piers under the inner edge
        ft = c.get("floor_clt", 80)
        m.panel(f"{name} – gulv (ute)", "Gulv", ft, x1 - x0, y1 - y0,
                box(x1 - x0, y1 - y0, ft, x0, y0, z_beam), "clt_floor")
        bw, bh = c.get("beam", fl["beam"])
        yb = y1 if cy0 else y0                         # under the joint inside/outside
        m.board("Uterom", "Drager under uterom", (bw, bh), x1 - x0, box(x1 - x0, bw, bh, x0, yb - bw / 2, z_pier))
        d = fd["pier_diameter"]
        for px in (x0 + fd.get("pier_inset", 200), x1 - fd.get("pier_inset", 200)):
            m.add(f"Pilar {name.lower()}", "foundation",
                  Pos(px, yb, 0) * Cylinder(d / 2, fd["pier_height"], align=(Align.CENTER, Align.CENTER, Align.MIN)))
            m.info["piers"] = m.info.get("piers", 0) + 1
        # Finish on top: asphalt membrane + battens (`finish` mm) and deck boards
        if c.get("finish"):
            _deck_boards(m, f"Terrassebord {name.lower()}", x0, x1, y0, y1, z_beam + ft + c["finish"])
        drop = fl["clt"] - ft
        m.corner_rooms.append(dict(name=name, rect=(x0, x1, y0, y1), area=(x1 - x0) * (y1 - y0) / 1e6,
                                   lost_inner=(x1 - x0) * (y1 - y0), height=h, drop=drop))
    m.info["outdoor_rooms_m2"] = sum(r["area"] for r in m.corner_rooms)


def _outside(c, wall):
    """Which way (+1/-1 along the wall's normal) the outdoor room lies from an inner wall."""
    if wall == "x":
        return -1 if c["corner"].endswith("y0") else 1
    return -1 if c["corner"].startswith("x0") else 1
