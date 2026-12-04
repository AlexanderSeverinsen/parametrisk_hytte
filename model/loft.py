"""Hems, storage loft and CLT stair."""

from __future__ import annotations

import math
from build123d import Plane

from .core import _pipe, box, ext_t, poly_area, split_equal, xz_prism, yz_prism


# ── Loft (hems) and stair ────────────────────────────────────────────
def _loft(m, W, z_floor, zw, roof):
    """Hems on top of the walls, its free height (BRA check) and a CLT stair up to it.

    BRA (TEK17 § 5-4 / NS 3940): a hems area counts only where the free height is
    ≥ 1.9 m over a width of ≥ 0.6 m. We sample the free height across the hems.
    """
    lc = m.cfg.get("loft")
    if not lc:
        return
    cfg = m.cfg
    tan, zu = roof["tan"], roof["zu"]
    th = lc["clt"]
    hf = zw + th                                   # top of hems floor
    x0, x1 = sorted(lc["x"])
    length = x1 - x0

    # Stair geometry first: if it lands inside the hems, the floor needs an opening
    st = cfg.get("stair")
    geo = stair_geom(st, z_floor, hf) if st else None
    hole = None
    neg = st and st.get("direction", "+x") == "-x"
    mx = (lambda x: 2 * geo["xe"] - x) if neg else (lambda x: x)
    if geo and x0 - 1 <= min(mx(geo["x_foot"]), geo["xe"]) and max(mx(geo["x_foot"]), geo["xe"]) <= x1 + 1:
        a, b = sorted((mx(geo["xs"] - 20), geo["xe"]))
        lim0, lim1 = x0 + lc.get("ledger", [48, 198])[0] + 10, x1 - lc.get("ledger", [48, 198])[0] - 10
        hole = (max(a, lim0), min(b, lim1), geo["y0"], geo["y1"])

    # Floor elements span along x (between the ledgers / walls), side by side along y,
    # stopping where they would meet the sloping roof
    edge = max(ext_t(cfg), (th + 20) / tan)
    ya, yb = edge, W - edge
    for i, (y, w) in enumerate(split_equal(yb - ya, cfg["transport"]["max_width"])):
        solid = box(length, w, th, x0, ya + y, zw)
        net = length * w / 1e6
        if hole:
            hx0, hx1, hy0, hy1 = hole
            cy0, cy1 = max(hy0, ya + y), min(hy1, ya + y + w)
            if cy1 > cy0:
                solid = solid - box(hx1 - hx0, cy1 - cy0, th + 2, hx0, cy0, zw - 1)
                net -= (hx1 - hx0) * (cy1 - cy0) / 1e6
        m.panel(f"Hemsgulv {i+1}", "Hemsgulv", th, length, w, solid, "clt_loft", net_m2=net)
    lb = lc.get("ledger", [48, 198])
    for side in lc.get("ledgers", ["x1"]):
        lx = x1 - lb[0] if side == "x1" else x0
        m.board("Hems", "Bjelke for hemsgulv", lb, yb - ya, box(lb[0], yb - ya, lb[1], lx, ya, zw - lb[1]), "clt_loft")
    m.area("Hemsgulv", length * (yb - ya) / 1e6)

    # Free height across the hems: roof underside, or the ridge beam where it hangs down
    def free(y):
        top = roof["beam_bottom"] if roof["beam_y0"] <= y <= roof["beam_y1"] else zu(y)
        return top - hf

    step = 10
    samples = [(ya + k * step, free(ya + k * step)) for k in range(int((yb - ya) / step) + 1)]
    max_h = max(h for _, h in samples)
    usable_w = sum(step for _, h in samples if h >= lc.get("usable_height", 1000))
    # Bands with ≥ 1.9 m; each band counts in BRA only if it is ≥ 0.6 m wide
    bands, run = [], 0
    for _, h in samples:
        if h >= 1900:
            run += step
        elif run:
            bands.append(run); run = 0
    if run:
        bands.append(run)
    bra_w = sum(b for b in bands if b >= 600)
    m.info.update(loft_floor_m2=length * (yb - ya) / 1e6, loft_max_h=max_h,
                  loft_beam_h=roof["beam_bottom"] - hf, loft_usable_m2=length * usable_w / 1e6,
                  loft_bra_m2=length * bra_w / 1e6, loft_level=hf)
    if bra_w:
        m.warnings.append(f"Hemsen har {length * bra_w / 1e6:.1f} m² med fri høyde ≥ 1,9 m og bredde ≥ 0,6 m "
                          "– det arealet teller i BRA")
    # Free-height contours for the loft plan: where the free height reaches h (from each eave)
    contours = {}
    for h in (1000, 1500, 1900):
        ys = [y for y, fh in samples if fh >= h]
        if ys:
            contours[h] = (min(ys), max(ys))
    m.loft = dict(x0=x0, x1=x1, ya=ya, yb=yb, hole=hole, contours=contours, level=hf,
                  beam=(roof["beam_y0"], roof["beam_y1"], roof["beam_bottom"] - hf),
                  railing=(lc.get("railing", 60), lc.get("railing_height", 1000)))

    rh, rt = lc.get("railing_height", 1000), lc.get("railing", 60)

    # Railing along an open edge (if the hems is open towards a room), following the roof
    if lc.get("open_edge") in ("x0", "x1"):
        ex = x0 if lc["open_edge"] == "x0" else x1 - rt
        gaps = [(geo["y0"], geo["y1"])] if geo and not hole else []
        segs, a = [], ya
        for g0, g1 in sorted(gaps):
            segs.append((a, g0)); a = g1
        segs.append((a, yb))
        y_cap = (hf + rh - zw) / tan               # where the roof comes down to railing height
        for i, (a, b) in enumerate(s for s in segs if s[1] - s[0] > 50):
            breaks = sorted({a, b, *(y for y in (y_cap, W - y_cap, W / 2) if a < y < b)})
            top = [(y, min(hf + rh, zu(y) - 10)) for y in breaks]
            pts = [(a, hf), (b, hf)] + top[::-1]
            m.panel(f"Rekkverk hems {i+1}", "Innredning", rt, b - a, rh, yz_prism(pts, ex, rt), "clt_loft",
                    net_m2=poly_area(pts) / 1e6)

    # Railing around the stair opening – open on the arrival side
    if hole:
        hx0, hx1, hy0, hy1 = hole
        ex = (st or {}).get("side_exit")                 # opening in the gang-side rail at the top end
        if ex:
            ga, gb = (hx0, hx0 + ex) if neg else (hx1 - ex, hx1)
            segs_g = [(a, b) for a, b in ((hx0, ga), (gb, hx1)) if b - a > 50]
        else:
            segs_g = [(hx0, hx1)]
        for a, b in segs_g:
            m.panel("Rekkverk trappeåpning langs gang", "Innredning", rt, b - a, rh,
                    box(b - a, rt, rh, a, hy0 - rt, hf), "clt_loft")
        parts = [
                 ("langs vegg", box(hx1 - hx0, rt, rh, hx0, hy1, hf), hx1 - hx0),
                 ("ende", box(rt, hy1 - hy0 + 2 * rt, rh, (hx1 if neg else hx0 - rt), hy0 - rt, hf),
                  hy1 - hy0 + 2 * rt)]
        for name, solid, ln in parts:
            m.panel(f"Rekkverk trappeåpning {name}", "Innredning", rt, ln, rh, solid, "clt_loft")
        m.info["loft_hole_m2"] = (hx1 - hx0) * (hy1 - hy0) / 1e6

    if st:
        _stair(m, st, z_floor, hf)


def _storage_loft(m, W, z_floor, zw, roof):
    """Storage-only loft (bodhems) on top of the walls, open towards a room with a
    vertical wall ladder. Its underside is the ceiling of the rooms below."""
    sc = m.cfg.get("storage_loft")
    if not sc:
        return
    th = sc["clt"]
    x0, x1 = sorted(sc["x"])
    y0, y1 = sorted(sc["y"])
    zt = zw + th
    for i, (y, w) in enumerate(split_equal(y1 - y0, m.cfg["transport"]["max_width"])):
        m.panel(f"Bodhems gulv {i+1}", "Hemsgulv", th, x1 - x0, w, box(x1 - x0, w, th, x0, y0 + y, zw), "clt_loft")
    zu = roof["zu"]
    def free(y):
        top = roof["beam_bottom"] if roof["beam_y0"] <= y <= roof["beam_y1"] else zu(y)
        return top - zt
    samples = [free(y0 + k * 10) for k in range(int((y1 - y0) / 10) + 1)]
    max_h = max(samples)
    usable = sum(10 for h in samples if h >= 1000) * (x1 - x0) / 1e6
    m.info.update(storage_loft_m2=(x1 - x0) * (y1 - y0) / 1e6, storage_loft_max_h=max_h,
                  storage_loft_usable_m2=usable, storage_loft_edge_h=free(y0))
    if max_h >= 1900:
        m.warnings.append(f"Bodhemsen har fri høyde {max_h:.0f} mm – over 1,9 m kan teller i BRA")
    m.storage_loft = dict(x0=x0, x1=x1, y0=y0, y1=y1)

    # Vertical ladder fixed to the wall, up past the loft edge
    ld = sc.get("ladder")
    if ld:
        lx0, lx1 = sorted(ld["x"])
        face = ld["wall_face_y"]                         # wall face the ladder is fixed to
        off, sw, sd = ld.get("offset", 150), ld.get("stile", [45, 70])[0], ld.get("stile", [45, 70])[1]
        top = zw + ld.get("above_loft", 900)
        sgn = -1 if ld.get("side", "-y") == "-y" else 1   # ladder stands on this side of the wall face
        yl0 = face + sgn * off if sgn > 0 else face - off - sd
        for x in (lx0, lx1 - sw):
            m.add("Stige (vange)", "clt_joinery", box(sw, sd, top - z_floor, x, yl0, z_floor))
        z = z_floor + 280
        n = 0
        while z < top - 100:
            m.add("Stige (trinn)", "clt_joinery", _pipe((lx0 + sw, yl0 + sd / 2, z), (lx1 - sw, yl0 + sd / 2, z), 15))
            z += ld.get("rung_spacing", 280); n += 1
        for zb in (z_floor + 400, (z_floor + top) / 2, top - 140):     # brackets to the wall
            for x in (lx0, lx1 - sw):
                ya, yb = sorted((face, yl0 + (sd if sgn > 0 else 0)))
                m.add("Stige (feste)", "clt_joinery", box(sw, yb - ya, 40, x, ya, zb))
        m.info["storage_ladder_rungs"] = n


def _round_corners(pts, radii, n=10):
    """Polygon (list of 2D points) with the corners at the given indices rounded (radius in mm)."""
    out = []
    m_ = len(pts)
    for i, b in enumerate(pts):
        r_ = radii.get(i)
        if not r_:
            out.append(b)
            continue
        a, c = pts[i - 1], pts[(i + 1) % m_]
        u1 = (a[0] - b[0], a[1] - b[1]); l1 = math.hypot(*u1); u1 = (u1[0] / l1, u1[1] / l1)
        u2 = (c[0] - b[0], c[1] - b[1]); l2 = math.hypot(*u2); u2 = (u2[0] / l2, u2[1] / l2)
        ang = math.acos(max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1])))
        t = min(r_ / math.tan(ang / 2), 0.45 * min(l1, l2))
        r_ = t * math.tan(ang / 2)
        p1 = (b[0] + u1[0] * t, b[1] + u1[1] * t)
        p2 = (b[0] + u2[0] * t, b[1] + u2[1] * t)
        bis = (u1[0] + u2[0], u1[1] + u2[1]); lb = math.hypot(*bis); bis = (bis[0] / lb, bis[1] / lb)
        d = r_ / math.sin(ang / 2)
        cx, cy = b[0] + bis[0] * d, b[1] + bis[1] * d
        a1, a2 = math.atan2(p1[1] - cy, p1[0] - cx), math.atan2(p2[1] - cy, p2[0] - cx)
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi            # shortest way round
        out += [(cx + r_ * math.cos(a1 + da * j / n), cy + r_ * math.sin(a1 + da * j / n)) for j in range(n + 1)]
    return out


def stair_geom(st, z0, z1):
    """Steep stair rising towards +x, top tread edge at top_x."""
    y0, y1 = sorted(st["y"])
    xe = st["top_x"]
    n = math.ceil((z1 - z0) / st.get("max_rise", 230))
    r = (z1 - z0) / n
    g, td = st.get("going", 160), st.get("tread_depth", 220)
    k = r / g
    land = st.get("landing", 0)                     # deeper top tread (one riser below the hems, step off sideways)
    xs = xe - (n - 1) * g if not land else xe - land - (n - 2) * g   # front of the first tread
    x_foot = xs + td - (r + 40) / k                 # where the stringer meets the floor
    return dict(y0=y0, y1=y1, xe=xe, n=n, r=r, g=g, td=td, k=k, xs=xs, x_foot=x_foot, land=land)


def _free_stair(m, z_floor):
    """Stair to a hems built from [[ceilings]] (no [loft] section), e.g. the compact cabin:
    rises from the floor to `top` (hems floor level) along x or along y (`direction` "+y"/"-y")."""
    st = m.cfg.get("stair")
    if not st or m.cfg.get("loft"):
        return
    z1 = z_floor + st["top"]
    if st.get("direction", "+x") in ("+y", "-y"):
        # Build it as a stair along x in a swapped frame (x ↔ y), then mirror it about the plane x = y
        swap = {"x0": "y0", "x1": "y1"}
        st2 = dict(st, y=st["x"], top_x=st["top_y"], direction="+x" if st["direction"] == "+y" else "-x",
                   closed_side=swap.get(st.get("closed_side")))
        if st.get("guard"):
            st2["guard"] = dict(st["guard"], side=swap.get(st["guard"]["side"], st["guard"]["side"]))
        n_before = len(m.parts)
        _stair(m, st2, z_floor, z1)
        plane = Plane(origin=(0, 0, 0), z_dir=(1, -1, 0))
        for p in m.parts[n_before:]:
            p.solid = p.solid.mirror(plane)
        m.stair["swap"] = True
    else:
        _stair(m, st, z_floor, z1)


def _stair(m, st, z0, z1):
    """Steep CLT stair (vangetrapp): two stringers with treads between, rising towards +x to top_x."""
    n_before = len(m.parts)
    th = st["clt"]
    gm = stair_geom(st, z0, z1)
    y0, y1, xe, n, r, g, td, k, xs = (gm[key] for key in ("y0", "y1", "xe", "n", "r", "g", "td", "k", "xs"))

    # Stringer: upper edge 40 mm above the back of each tread, deep enough to hold the treads.
    # Housed treads (`housing`): the stringer must cover the whole tread, so its upper edge is
    # raised by td·k (≥ 40 mm above the tread nosing) – a deep, solid stringer – and the foot is
    # cut plumb just in front of the first tread.
    hs = st.get("housing", 0)
    lift = td * k if hs else 0
    dv = td * k + th + 80
    lower = lambda x: z0 + r + 40 + (x - xs - td) * k - dv
    upper = lambda x: z0 + r + 40 + lift + (x - xs - td) * k
    dv += lift
    x_uf = gm["x_foot"]                             # upper edge (without housing) meets the floor
    x_lf = x_uf + (dv - lift) / k                   # lower edge meets the floor
    x_uh = xs + td + (z1 - z0 - r - 40 - lift) / k  # upper edge reaches hems floor level
    if hs:
        # Only as deep as the housings need: `cover` mm of wood above the nosing and below the back
        # of each tread (vertical depth td·k + th + 2·cover, ≈ 260 mm across the slope here)
        cv = st.get("cover", 40)
        dv = td * k + th + 2 * cv
        upper = lambda x: z0 + r + cv + lift + (x - xs - td) * k
        lower = lambda x: upper(x) - dv
        x_lf = xs + td + (dv - r - cv - lift) / k   # lower edge meets the floor
        x_uh = xs + td + (z1 - z0 - r - cv - lift) / k
        x_cut = xs - 30                             # plumb cut at the foot
        land = gm["land"]
        if land:
            # under the deep top tread the lower edge runs level (`cover` below the tread)
            xl = xs + (n - 2) * g + td
            zl = z0 + (n - 1) * r - th - cv
            pts = [(x_cut, z0), (x_lf, z0), (xl, min(lower(xl), zl)), (xe, zl)]
        else:
            pts = [(x_cut, z0), (x_lf, z0), (xe, max(z0, lower(xe)))]
        pts += [(xe, z1), (x_uh, z1)] if x_uh < xe else [(xe, upper(xe))]
        pts += [(x_cut, upper(x_cut))]
        x_uf = x_cut
        # High stringers to hold on to (`grip` mm above the nosing line, vertically): the upper
        # edge follows the nosings; optionally one side carries on as the guard along the stair
        # opening on the hems (`guard`: side, from = where the opening starts, height over the hems floor)
        gp = st.get("grip")
        if gp:
            top = lambda x: z0 + r + (x - xs) * k + gp
            gd = st.get("guard") or {}
            side_pts = {}
            rr = st.get("round", 0)
            if not gd:
                # Identical stringers: grip edge from the foot up to the hems floor, ending flush with it;
                # the bends at the foot and where the edge meets the hems floor are rounded (`round` mm)
                x_top = xs + (z1 - z0 - r - gp) / k            # grip edge reaches hems floor level
                xf = st.get("flush_from")                      # hems edge: from here the stringer is flush with the hems floor
                if gm["land"]:
                    # deep top tread: lower edge levels under it, grip edge runs into hems-floor level
                    xl = xs + (n - 2) * g + td
                    zl = z0 + (n - 1) * r - th - cv
                    q = [(x_cut, z0), (x_lf, z0), (xl, min(lower(xl), zl)), (xe, zl), (xe, z1), (x_top, z1),
                         (x_cut, top(x_cut))]
                    corners = {1: rr, 2: rr, 5: rr, 6: rr}
                elif xf and xf < x_top:
                    # step up to hems-floor level exactly at the hems edge – closes the gap between
                    # stringer and hems floor, and lines up with the edge/railing above
                    q = [(x_cut, z0), (x_lf, z0), (xe, max(z0, lower(xe))), (xe, z1), (xf, z1), (xf, top(xf)),
                         (x_cut, top(x_cut))]
                    corners = {1: rr, 2: rr, 4: rr, 5: rr, 6: rr}
                else:
                    q = [(x_cut, z0), (x_lf, z0), (xe, max(z0, lower(xe))), (xe, z1), (x_top, z1), (x_cut, top(x_cut))]
                    corners = {1: rr, 2: rr, 4: rr, 5: rr}
                if rr:                                         # round the bends on both edges, top and bottom
                    q = _round_corners(q, corners)
                side_pts = {"y0": q, "y1": q}
            for side in ("y0", "y1") if gd else ():
                q = [(x_cut, z0), (x_lf, z0), (xe, max(z0, lower(xe)))]
                if gd.get("side") == side:
                    xg = gd["from"]
                    zg = z1 + gd.get("height", 1000)
                    q += [(xe, zg), (xg, zg)]
                    if gd.get("ramp", "full") != "full":       # edge leaves the nosing line `ramp` mm before
                        xa = xg - gd["ramp"]
                        q += [(xa, top(xa))]
                    # "full": one straight edge from the foot to the guard – the stringer grows
                    # from grip height at the bottom to rail height at the top
                else:
                    q += [(xe, top(xe))]
                q += [(x_cut, top(x_cut))]
                side_pts[side] = q
    else:
        pts = [(x_uf, z0), (x_lf, z0), (xe, max(z0, upper(xe) - dv))]
        pts += [(xe, z1), (x_uh, z1)] if x_uh < xe else [(xe, upper(xe))]
    s_len = math.hypot(xe - x_uf, z1 - z0)
    s_depth = dv / math.sqrt(1 + k * k)
    closed = st.get("closed_side")                    # "y0" / "y1": that stringer becomes a full wall to the floor
    for side, name, y in (("y0", "venstre", y0), ("y1", "høyre", y1 - th)):
        if side == closed:
            wall = [(x_uf, z0), (xe, z0), (xe, z1), (x_uh, z1)] if x_uh < xe else [(x_uf, z0), (xe, z0), (xe, upper(xe))]
            m.panel("Trappevegg (vange) mot gang", "Trapp", th, xe - x_uf, z1 - z0, xz_prism(wall, y, th),
                    "clt_joinery", net_m2=poly_area(wall) / 1e6)
            continue
        q = side_pts[side] if hs and st.get("grip") else pts
        m.panel(f"Trappevange {name}", "Trapp", th, s_len, s_depth, xz_prism(q, y, th), "clt_joinery",
                net_m2=poly_area(q) / 1e6)
    # Treads; with `housing` they sit in CNC-milled grooves (innfelte trinn) in both stringers
    stringers = [p for p in m.parts[n_before:] if p.name.startswith(("Trappevange", "Trappevegg"))]
    for i in range(1, n):
        fx = xs + (i - 1) * g
        d = min(td, xe - fx) if not (gm["land"] and i == n - 1) else xe - fx
        tread = box(d, y1 - y0 - 2 * th + 2 * hs, th, fx, y0 + th - hs, z0 + i * r - th)
        if hs:
            for p in stringers:
                p.solid = p.solid - tread
        m.panel(f"Trappetrinn {i}", "Trapp", th, y1 - y0 - 2 * th + 2 * hs, d, tread, "clt_joinery")
    m.info.update(stair_steps=n, stair_rise=r, stair_going=g, stair_angle=math.degrees(math.atan(k)),
                  stair_x0=x_uf)
    m.stair = dict(xs=xs, xe=xe, y0=y0, y1=y1, n=n, g=g, x_foot=x_uf, direction=st.get("direction", "+x"))
    if st.get("direction", "+x") == "-x":                # rises towards -x: mirror about the top edge
        plane = Plane.YZ.offset(xe)
        for p in m.parts[n_before:]:
            p.solid = p.solid.mirror(plane)
    # Opening in the closed stair wall (e.g. into a wardrobe under the stair), real coordinates
    ops = st.get("wall_openings") or ([st["wall_opening"]] if st.get("wall_opening") else [])
    for op in ops if closed else []:
        (oa, ob), oh = sorted(op["x"]), op["height"]
        yw = y0 if closed == "y0" else y1 - th
        for p in m.parts[n_before:]:
            if p.name.startswith("Trappevegg"):
                p.solid = p.solid - box(ob - oa, th + 2, oh, oa, yw - 1, z0 + op.get("bottom", 0))
