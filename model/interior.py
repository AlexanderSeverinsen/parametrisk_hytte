"""Interior CLT walls, doors and furniture."""

from __future__ import annotations

from build123d import Align, Box, Pos, Rectangle, Rot, Solid, extrude

from .core import blocks, box, ext_t, opening_block, yz_prism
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

        h_w = wall_h
        if w.get("to_roof"):            # full height: from the floor up to the roof underside
            zu = roof["zu"]
            W_ = cfg["cabin"]["width"]
            if w["axis"] == "x":
                yf = w["c"] + w["t"] / 2 if w["c"] > W_ / 2 else w["c"] - w["t"] / 2   # eave side (lower)
                h_w = zu(yf) - z0
                solid = place(wlen, w["t"], h_w, 0, 0, 0)
            else:
                pts = [(w["a"], z0), (w["b"], z0), (w["b"], zu(w["b"]))]
                if w["a"] < W_ / 2 < w["b"]:
                    pts.append((W_ / 2, zu(W_ / 2)))
                pts.append((w["a"], zu(w["a"])))
                solid = yz_prism(pts, w["c"] - w["t"] / 2, w["t"])
                h_w = max(p_[1] for p_ in pts) - z0
        else:
            solid = place(wlen, w["t"], wall_h, 0, 0, 0)
        for o in ops:
            solid = solid - place(o["u1"] - o["u0"], w["t"] + 2, o["height"], o["u0"], -1, 0)
            if o["kind"] == "door":
                sol = place(o["u1"] - o["u0"], 40, o["height"], o["u0"], (w["t"] - 40) / 2, 0)
                if o.get("style"):
                    m.door_cuts.append(sol)
                else:
                    m.add(o["name"], "door", sol)
        mw = cfg["transport"]["max_width"]
        if min(wlen, h_w) > mw:          # too big to transport: vertical elements ≤ max width
            n = int(-(-wlen // mw))
            cuts = [k * wlen / n for k in range(n + 1)]
            for k in range(1, n):                   # element joints must not run through an opening
                for o in ops:
                    if o["u0"] - 50 < cuts[k] < o["u1"] + 50:
                        cuts[k] = o["u0"] - 50 if cuts[k] - o["u0"] < o["u1"] - cuts[k] else o["u1"] + 50
            for k, (ca, cb) in enumerate(zip(cuts, cuts[1:])):
                ua, step = w["a"] + ca, cb - ca
                cut = (box(step, w["t"] + 2, h_w + 10, ua, w["c"] - w["t"] / 2 - 1, z0 - 5) if w["axis"] == "x"
                       else box(w["t"] + 2, step, h_w + 10, w["c"] - w["t"] / 2 - 1, ua, z0 - 5))
                piece = solid & cut
                m.panel(f"{w['name']} {k + 1}", "Innervegg", w["t"], step, h_w, piece, "clt_interior",
                        net_m2=piece.volume / w["t"] / 1e6)
                if step > mw:
                    m.warnings.append(f"{w['name']} {k + 1}: {step:.0f} mm bredt etter tilpasning til døråpning")
        else:
            net = solid.volume / w["t"] / 1e6
            m.panel(w["name"], "Innervegg", w["t"], wlen, h_w, solid, "clt_interior", net_m2=net)

        # Bearing walls along y continue up to the ridge beam as a gable-shaped element
        if w["bearing"] and w["axis"] == "y":
            _gable_triangle(m, f"{w['name']} – trekant", w["c"] - w["t"] / 2, w["t"],
                            w["a"], w["b"], z0 + wall_h, roof, "clt_interior", "Innervegg")

    for f in cfg.get("furniture", []):
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        if f["kind"] == "wc" and f.get("detailed", True):
            _wc(m, f, z0)
            continue
        if f.get("plan_only"):                            # drawn in detail elsewhere (e.g. [[fixtures]]), plan symbol only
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
            if wall == "plane_y":              # interior wall face at y = face, tiles on its -y side
                return box(a1 - a0, n1 - n0, z1_ - z0_, a0, tl["face"] - n1, z0_)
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


# ── Free-standing CLT ceilings (e.g. over small bedrooms and the bathroom) ──
def _ceilings(m, z_floor):
    """[[ceilings]]: CLT slabs on top of the interior walls at wall height (or `z` above the
    floor). They close small rooms under the high roof – and can carry a low loft later."""
    import math
    W = m.cfg["cabin"]["width"]
    tan = math.tan(math.radians(m.cfg["roof"]["pitch"]))
    wall_h = m.cfg["cabin"]["wall_height"]
    zu = lambda y: wall_h + min(y, W - y) * tan              # roof underside above the floor
    loft_area, loft_max, loft_usable, loft_top = 0.0, 0.0, 0.0, None
    for c in m.cfg.get("ceilings", []):
        (x0, x1), (y0, y1) = sorted(c["x"]), sorted(c["y"])
        th = c.get("clt", 80)
        zr = c.get("z", wall_h)
        z = z_floor + zr
        is_loft = c.get("loft", False)
        cuts = [(sorted(k[:2]), sorted(k[2:])) for k in c.get("cutouts", [])]   # CNC-milled openings
        solid = box(x1 - x0, y1 - y0, th, x0, y0, z)
        for (cx0, cx1), (cy0, cy1) in cuts:
            solid = solid - box(cx1 - cx0, cy1 - cy0, th + 2, cx0, cy0, z - 1)
        width_at = lambda y: (x1 - x0) - sum(cx1 - cx0 for (cx0, cx1), (cy0, cy1) in cuts if cy0 <= y < cy1)
        m.panel(c["name"], "Hemsgulv" if is_loft else "Himling", th, x1 - x0, y1 - y0, solid,
                "clt_loft" if is_loft else "clt_interior", net_m2=solid.volume / th / 1e6)
        if is_loft:
            # BRA: hems area with free height ≥ 1,9 m (over ≥ 0,6 m width) counts – and is heated
            ys = [y0 + k * 10 for k in range(int((y1 - y0) / 10) + 1)]
            free = [zu(y) - (zr + th) for y in ys]
            loft_max = max(loft_max, max(free))
            loft_area += solid.volume / th / 1e6
            loft_usable += sum(10 * width_at(y) for y, f in zip(ys, free) if f >= 1000) / 1e6
            loft_top = z + th
            m.loft_slabs.append(dict(x0=x0, x1=x1, y0=y0, y1=y1, top=zr + th))
            tall = sum(10 for f in free if f >= 1900)
            if tall >= 600:
                m.info["loft_bra_m2"] = m.info.get("loft_bra_m2", 0) + (x1 - x0) * tall / 1e6
                m.warnings.append(f"{c['name']}: fri høyde opptil {max(free) / 1000:.2f} m – "
                                  f"{(x1 - x0) * tall / 1e6:.1f} m² teller i BRA (oppvarmet)")
    if loft_area:
        m.info.setdefault("loft_bra_m2", 0.0)
        m.info.update(loft_floor_m2=m.info.get("loft_floor_m2", 0) + loft_area, loft_max_h=loft_max,
                      loft_usable_m2=loft_usable, loft_level=loft_top)
        if m.purlins:
            m.info["loft_purlin_h"] = min(p["bottom"] for p in m.purlins) - loft_top


# ── Diagonal (skrå) CLT walls ────────────────────────────────────────
def _diagonal_walls(m, z_floor):
    """[[diagonal_walls]]: straight CLT walls between two plan points at any angle, e.g. a
    45° wall cutting a corner so the rooms behind it can each get a door."""
    import math
    for w in m.cfg.get("diagonal_walls", []):
        (xa, ya), (xb, yb) = w["from"], w["to"]
        t = w.get("t", m.cfg.get("interior", {}).get("clt", 80))
        h = w.get("height", m.cfg["cabin"]["wall_height"])
        length = math.hypot(xb - xa, yb - ya)
        ang = math.degrees(math.atan2(yb - ya, xb - xa))
        sol = Pos((xa + xb) / 2, (ya + yb) / 2, z_floor) * Rot(0, 0, ang) * \
            Box(length + t, t, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        m.panel(w.get("name", "Skrå vegg"), "Innervegg", t, length + t, h, sol, "clt_interior")
        m.diagonal_walls.append(dict(name=w.get("name", "Skrå vegg"), a=(xa, ya), b=(xb, yb), t=t, length=length))


# ── Knee walls (knevegg): from the hems floor up to the roof, carrying the roof ──
def _knee_walls(m, z_floor):
    """[[knee_walls]]: CLT wall along x at centreline y, from `z` above the floor up to the
    roof underside (top level with the roof on its eave side). Replaces a purlin on that
    roof side; where nothing stands below it spans as a deep beam between supports."""
    import math
    W = m.cfg["cabin"]["width"]
    tan = math.tan(math.radians(m.cfg["roof"]["pitch"]))
    wall_h = m.cfg["cabin"]["wall_height"]
    for k in m.cfg.get("knee_walls", []):
        (x0, x1), t = sorted(k["x"]), k.get("t", 100)
        y0, y1 = k["y"] - t / 2, k["y"] + t / 2
        dist = min(y0, W - y1) if k["y"] < W / 2 else W - y1        # eave side of the wall
        if k["y"] < W / 2:
            dist = y0
        top = wall_h + dist * tan
        zb = k.get("z", wall_h + 100)
        m.panel(k.get("name", "Knevegg"), "Knevegg", t, x1 - x0, top - zb,
                box(x1 - x0, t, top - zb, x0, y0, z_floor + zb), "clt_interior")
        m.info["knee_wall_h"] = top - zb


# ── Glulam beams under a hems floor ──────────────────────────────────
def _loft_beams(m, z_floor):
    """[[loft_beams]]: glulam beam along x at centreline y, top at `top` above the floor
    (usually under the hems floor), carried by walls at its ends."""
    for b in m.cfg.get("loft_beams", []):
        (x0, x1), (bw, bh) = sorted(b["x"]), b["section"]
        zt = z_floor + b.get("top", m.cfg["cabin"]["wall_height"])
        m.board("Hems", b.get("name", "Bjelke under hems"), (bw, bh), x1 - x0,
                box(x1 - x0, bw, bh, x0, b["y"] - bw / 2, zt - bh))


# ── Walls standing on the hems floor, up to the roof (e.g. a small room on the hems) ──
def _loft_walls(m, z_floor):
    """[[loft_walls]]: CLT wall along y at centreline x, from `z` above the floor (the hems
    floor top) up to the roof underside, gable-shaped past the ridge. Optional door opening.
    A purlin passing through the wall rests in it (pocket)."""
    import math
    from .core import yz_prism
    W = m.cfg["cabin"]["width"]
    tan = math.tan(math.radians(m.cfg["roof"]["pitch"]))
    wall_h = m.cfg["cabin"]["wall_height"]
    zu = lambda y: z_floor + wall_h + min(y, W - y) * tan
    for w in m.cfg.get("loft_walls", []):
        (ya, yb), t = sorted(w["y"]), w.get("t", 100)
        zb = z_floor + w["z"]
        pts = [(ya, zb), (yb, zb), (yb, zu(yb))]
        if ya < W / 2 < yb:
            pts.append((W / 2, zu(W / 2)))
        pts.append((ya, zu(ya)))
        x0 = w["x"] - t / 2
        solid = yz_prism(pts, x0, t)
        d = w.get("door")
        if d:
            solid = solid - box(t + 2, d["width"], d["height"], x0 - 1, d["center"] - d["width"] / 2, zb)
        for pr in m.purlins:                                        # purlin rests in the wall
            if pr["x0"] < x0 + t and pr["x1"] > x0:
                solid = solid - box(t + 2, m.cfg["roof"]["purlin"][0], pr["top"] - pr["bottom"] + 400,
                                    x0 - 1, pr["y"] - m.cfg["roof"]["purlin"][0] / 2, pr["bottom"])
        h = max(z for _, z in pts) - zb
        m.panel(w.get("name", "Vegg på hems"), "Innervegg", t, yb - ya, h, solid, "clt_interior",
                net_m2=solid.volume / t / 1e6)


# ── Sloping glulam rafters (sperrer) under the roof ──────────────────
def _rafters(m, z_floor):
    """[[rafters]]: glulam rafter along y at centreline x, from y0 to y1 on the front roof
    side, top following the roof underside. Carries the roof elements where a cross wall
    stops (e.g. over an open kitchen)."""
    import math
    W = m.cfg["cabin"]["width"]
    a = math.radians(m.cfg["roof"]["pitch"])
    tan, cos = math.tan(a), math.cos(a)
    wall_h = m.cfg["cabin"]["wall_height"]
    zu = lambda y: z_floor + wall_h + min(y, W - y) * tan
    for r in m.cfg.get("rafters", []):
        (ya, yb), (bw, bh) = sorted(r["y"]), r["section"]
        pts = [(ya, zu(ya)), (yb, zu(yb)), (yb, zu(yb) - bh / cos), (ya, zu(ya) - bh / cos)]
        span = (yb - ya) / cos
        m.board("Tak", r.get("name", "Sperre"), (bw, bh), round(span), yz_prism(pts, r["x"] - bw / 2, bw))
        m.rafters.append(dict(name=r.get("name", "Sperre"), span=span, h=bh))
