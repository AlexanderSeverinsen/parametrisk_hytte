"""Interior CLT walls, doors and furniture."""

from __future__ import annotations

from build123d import Pos, Rectangle, Solid, extrude

from .core import blocks, box, ext_t, opening_block
from .layout import interior_doors, interior_walls, rooms
from .roof import _gable_triangle
from .utilities import _wc
from .walls import _check_openings


FURNITURE_HEIGHT = {
    "bed": 500, "wardrobe": 2000, "sofa": 800, "table": 750, "coffee_table": 450,
    "counter": 900, "wc": 750, "shower": 60, "sink": 850, "stove": 1100, "shelf": 1800, "bench": 450,
}


FURNITURE_NAMES = {
    "bed": "Seng", "wardrobe": "Garderobe", "sofa": "Sofa", "table": "Bord", "coffee_table": "Salongbord",
    "counter": "Kjøkkenbenk", "bench": "Benk", "wc": "Toalett", "shower": "Dusj", "sink": "Servant", "stove": "Ovn", "shelf": "Hyller",
}


def _interior(m, z0, wall_h, walls, roof):
    cfg = m.cfg
    doors = interior_doors(cfg, walls)
    for d in doors:
        if d["wall"] is None:
            m.warnings.append(f"Innerdør '{d['name']}' i {d['at']} ligger ikke på noen innervegg")

    for w in walls:
        def place(du, dw, dv, u, ww, v, w=w) -> Solid:
            z = z0 + v
            n = w["c"] - w["t"] / 2 + ww
            if w["axis"] == "x":
                return box(du, dw, dv, w["a"] + u, n, z)
            return box(dw, du, dv, n, w["a"] + u, z)

        wlen = w["b"] - w["a"]
        ops = [dict(d, u0=d["u0"] - w["a"], u1=d["u1"] - w["a"], sill=0,
                    height=d.get("height", 2100), kind=d.get("kind", "door"))
               for d in doors if d["wall"] is w]
        ops = _check_openings(m, w["name"], wlen, wall_h, ops)

        solid = place(wlen, w["t"], wall_h, 0, 0, 0)
        for o in ops:
            solid = solid - place(o["u1"] - o["u0"], w["t"] + 2, o["height"], o["u0"], -1, 0)
            if o["kind"] == "door":
                sol = place(o["u1"] - o["u0"], 40, o["height"], o["u0"], (w["t"] - 40) / 2, 0)
                if o.get("style"):
                    m.door_cuts.append(sol)
                else:
                    m.add(o["name"], "door", sol)
        gross = wlen * wall_h / 1e6
        net = gross - sum((o["u1"] - o["u0"]) * o["height"] for o in ops) / 1e6
        m.panel(w["name"], "Innervegg", w["t"], wlen, wall_h, solid, "clt_interior", net_m2=net)

        # Bearing walls along y continue up to the ridge beam as a gable-shaped element
        if w["bearing"] and w["axis"] == "y":
            _gable_triangle(m, f"{w['name']} – trekant", w["c"] - w["t"] / 2, w["t"],
                            w["a"], w["b"], z0 + wall_h, roof, "clt_interior", "Innervegg")

    for f in cfg.get("furniture", []):
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        if f["kind"] == "wc" and f.get("detailed", True):
            _wc(m, f, z0)
            continue
        h = f.get("height", FURNITURE_HEIGHT.get(f["kind"], 600))
        m.add(f.get("name", FURNITURE_NAMES.get(f["kind"], f["kind"])), "furniture",
              box(x1 - x0, y1 - y0, h, x0, y0, z0), kind=f["kind"])

    m.rooms = rooms(cfg, walls)
    m.info["rooms_m2"] = sum(r["area"] for r in m.rooms)


# ── Floor boards on the CLT floor in selected rooms ──────────────────
def _floor_finish(m, z_floor):
    """Floor boards (e.g. Moelven heltregulv gran) on top of the CLT floor in the rooms
    listed in `[floor_finish]`, with the expansion gap to the walls. A non-combustible
    floor plate (cookstove) stays: the boards stop at it and the plate is raised flush."""
    ff = m.cfg.get("floor_finish")
    if not ff:
        return
    t, gap = ff["thickness"], ff.get("wall_gap", 10)
    walls = interior_walls(m.cfg)
    plates = [p for p in m.parts if p.layer == "floor_plate"]
    total = 0.0
    for r in m.rooms:
        if r["name"] not in ff["rooms"]:
            continue
        x0, y0, x1, y1 = r["bounds"]
        face = Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rectangle(x1 - x0 - 2 * gap, y1 - y0 - 2 * gap)
        for w in walls:
            length = w["b"] - w["a"]
            if w["axis"] == "x":
                face = face - Pos((w["a"] + w["b"]) / 2, w["c"]) * Rectangle(length + 2 * gap, w["t"] + 2 * gap)
            else:
                face = face - Pos(w["c"], (w["a"] + w["b"]) / 2) * Rectangle(w["t"] + 2 * gap, length + 2 * gap)
        solid = extrude(Pos(0, 0, z_floor) * face, t)
        for p in plates:
            b = p.solid.bounding_box()
            if b.max.X < x0 or b.min.X > x1 or b.max.Y < y0 or b.min.Y > y1:
                continue
            solid = solid - box(b.max.X - b.min.X, b.max.Y - b.min.Y, t + 2, b.min.X, b.min.Y, z_floor - 1)
            if b.max.Z < z_floor + t:                   # raise the plate flush with the boards
                p.solid = box(b.max.X - b.min.X, b.max.Y - b.min.Y, t + (b.max.Z - b.min.Z),
                              b.min.X, b.min.Y, b.min.Z)
        area = solid.volume / t / 1e6
        total += area
        m.add(f"Gulvbord {r['name'].lower()}", "floor_boards", solid, kind=ff["product"])
    m.info["floor_boards_m2"] = total


# ── Wall tiles (e.g. white metro tiles behind the sink) ─────────────
def _wall_tiles(m, W, z_floor):
    """Tile slab on the inside face of an exterior wall over [u0, u1] × [z0, z1] above the
    floor. Openings are cut out; a window whose bottom lies in the band also gets its
    bottom reveal tiled (from the wall face to the window frame)."""
    t = ext_t(m.cfg)
    win = m.cfg.get("window", {})
    karm_in = win.get("frame_depth", 105) - win.get("projection", 0)   # karm's inner face, from the outer CLT face
    for tl in m.cfg.get("wall_tiles", []):
        wall = tl["wall"]
        (u0, u1), (za, zb) = sorted(tl["u"]), sorted(tl["z"])
        th = tl.get("thickness", 10)
        b = next(bl for bl in blocks(m.cfg) if bl["name"] == tl.get("block", blocks(m.cfg)[-1]["name"]))

        def P(n0, n1, a0, a1, z0_, z1_):
            """n = distance in from the inner wall face (negative = into the wall)."""
            if wall == "back":
                return box(a1 - a0, n1 - n0, z1_ - z0_, a0, W - t - n1, z0_)
            if wall == "front":
                return box(a1 - a0, n1 - n0, z1_ - z0_, a0, t + n0, z0_)
            if wall == "left":
                return box(n1 - n0, a1 - a0, z1_ - z0_, b["x0"] + t + n0, a0, z0_)
            return box(n1 - n0, a1 - a0, z1_ - z0_, b["x1"] - t - n1, a0, z0_)
        slab = P(0, th, u0, u1, z_floor + za, z_floor + zb)
        area = (u1 - u0) * (zb - za)
        for o in m.cfg.get("openings", []):
            if o["wall"] != wall or o.get("level") == "gable" or (opening_block(m.cfg, o) or {}).get("name") != b["name"]:
                continue
            oa, ob = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
            os_, ot = o["sill"], o["sill"] + o["height"]
            if ob <= u0 or oa >= u1 or ot <= za or os_ >= zb:
                continue
            slab = slab - P(-1, th + 1, oa, ob, z_floor + os_, z_floor + ot)
            ca, cb = max(oa, u0), min(ob, u1)
            area -= (cb - ca) * (min(ot, zb) - max(os_, za))
            if o["kind"] == "window" and za <= os_ < zb:      # tile the bottom reveal up to the frame
                depth = t - karm_in
                slab = slab + P(-depth, 0, oa, ob, z_floor + os_, z_floor + os_ + th)
                area += (ob - oa) * depth
        m.add(tl["name"], "tiles", slab, kind=tl.get("product", "Fliser"), tile=tl.get("tile", [150, 75]))
        m.info["tiles_m2"] = m.info.get("tiles_m2", 0) + area / 1e6


# ── Tiles on fire walls (the faces turned to the room, and the top) ──
def _firewall_tiles(m, z_floor):
    """Tile cladding on cookstove fire walls: the listed faces ("-x", "+x", "-y", "+y",
    "top"). Where kitchen cabinets/worktop stand against a face, the tiles are cut
    around them, so only the visible part is tiled."""
    fws = {f["name"]: f for f in m.cfg.get("cookstove", {}).get("firewalls", [])}
    kitchen = [p.solid for p in m.parts if p.layer in ("clt_kitchen", "kitchen_front")]
    for tc in m.cfg.get("tile_cladding", []):
        th = tc.get("thickness", 10)
        for fname in tc["firewalls"]:
            f = fws[fname]
            (x0, x1), (y0, y1), h = sorted(f["x"]), sorted(f["y"]), f["height"]
            z0, z1 = z_floor, z_floor + h
            faces = {"-x": box(th, y1 - y0, h, x0 - th, y0, z0), "+x": box(th, y1 - y0, h, x1, y0, z0),
                     "-y": box(x1 - x0, th, h, x0, y0 - th, z0), "+y": box(x1 - x0, th, h, x0, y1, z0),
                     "top": box(x1 - x0, y1 - y0, th, x0, y0, z1)}
            for face in tc.get("faces", {}).get(fname, []):
                slab = faces[face]
                if face == "top":                       # cover the side tiles' edges too
                    sides = tc.get("faces", {}).get(fname, [])
                    xa = x0 - (th if "-x" in sides else 0)
                    xb = x1 + (th if "+x" in sides else 0)
                    slab = box(xb - xa, y1 - y0, th, xa, y0, z1)
                bb = slab.bounding_box()
                for k in kitchen:
                    kb = k.bounding_box()
                    if kb.max.X > bb.min.X and kb.min.X < bb.max.X and kb.max.Y > bb.min.Y and kb.min.Y < bb.max.Y \
                            and kb.max.Z > bb.min.Z and kb.min.Z < bb.max.Z:
                        zc = z_floor - 1 if kb.min.Z < z_floor + 200 else kb.min.Z - 1   # cabinets: down to the floor
                        slab = slab - box(kb.max.X - kb.min.X + 2, kb.max.Y - kb.min.Y + 2, kb.max.Z - zc + 1,
                                          kb.min.X - 1, kb.min.Y - 1, zc)
                if slab.volume < 1:
                    continue
                m.add(f"{tc['name']} – {fname.lower()} ({face})", "tiles", slab, kind=tc.get("product", "Fliser"),
                      tile=tc.get("tile", [150, 75]))
                m.info["tiles_m2"] = m.info.get("tiles_m2", 0) + slab.volume / th / 1e6
