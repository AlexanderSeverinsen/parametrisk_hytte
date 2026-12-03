"""Gable triangles, CLT roof, ridge beam, roof covering and gutters."""

from __future__ import annotations

import math
from build123d import Plane, Pos, Rectangle, extrude

from .core import _pipe, blocks, box, ext_t, opening_block, poly_area, spaced, split_equal, wall_label, wall_out, yz_prism
from .openings import _window_unit


# ── Roof ─────────────────────────────────────────────────────────────
def _gable_triangle(m, name, x0, thick, ya, yb, z_base, roof, layer, kind):
    """Element from z_base up to the roof underside between ya..yb, stopping under the ridge beam."""
    zu, z_beam_bottom, yb1, yb2 = roof["zu"], roof["beam_bottom"], roof["beam_y0"], roof["beam_y1"]
    # Where the roof underside reaches the bottom of the ridge beam
    tan = roof["tan"]
    y_hit0 = (z_beam_bottom - roof["zw"]) / tan
    y_hit1 = roof["W"] - y_hit0
    pts = [(ya, z_base), (yb, z_base), (yb, zu(yb))]
    if y_hit1 < yb:
        pts.append((y_hit1, z_beam_bottom))
    if y_hit0 > ya:
        pts.append((y_hit0, z_beam_bottom))
    pts.append((ya, zu(ya)))
    if z_beam_bottom - z_base < 1:
        return
    height = max(p[1] for p in pts) - z_base
    m.panel(name, kind, thick, yb - ya, height, yz_prism(pts, x0, thick), layer,
            net_m2=poly_area([(y, z) for y, z in pts]) / 1e6)


def _roof(m, L, W, zw, walls):
    rf = m.cfg["roof"]
    t = ext_t(m.cfg)
    p = math.radians(rf["pitch"])
    tan, cos = math.tan(p), math.cos(p)
    rt = rf["clt"]
    dv = rt / cos                       # vertical thickness of the roof element
    half = W / 2
    y0 = -rf["eave_overhang"]
    gx = rf["gable_overhang"]

    def zu(y):
        """Underside of the roof elements; they rest on the outer top edge of the long walls."""
        yy = y if y <= half else W - y
        return zw + yy * tan

    bl = blocks(m.cfg)
    bx0, bx1 = bl[0]["x0"] + t, bl[-1]["x1"] - t
    purlins = rf.get("support") == "purlins"
    if purlins:
        # Two purlins (mellomåser), one on each roof side, set into pockets in the gables;
        # the roof elements rest on the eave walls and the purlins and meet at the ridge.
        pb, ph = rf["purlin"]
        off = rf["purlin_offset"]                  # horizontal, outer face of the long wall → purlin centre
        bearing = rf.get("purlin_bearing", 120)    # how far the purlin ends go into the gables
        m.purlins = []
        sides = rf.get("purlin_sides", ["front", "bak"])
        for side, yc in [(sd, y_) for sd, y_ in (("front", off), ("bak", W - off)) if sd in sides]:
            top = zu(yc - pb / 2) if yc < half else zu(yc + pb / 2)   # under the lower edge of the slope
            # `purlin_x` = [start, end]: the purlin may start/stop on an interior wall instead of a gable
            px0, px1 = rf.get("purlin_x", [bx0 - bearing, bx1 + bearing])
            sol = box(px1 - px0, pb, ph, px0, yc - pb / 2, top - ph)
            m.board("Tak", f"Mellomås {side}", (pb, ph), px1 - px0, sol)
            m.purlins.append(dict(side=side, y=yc, bottom=top - ph, top=top, x0=px0, x1=px1))
        roof = dict(zu=zu, tan=tan, zw=zw, W=W, beam_bottom=zu(half), beam_y0=half, beam_y1=half)
        # Intermediate supports under the purlin (e.g. an interior wall carried up to it)
        px0, px1 = rf.get("purlin_x", [bx0 - bearing, bx1 + bearing])
        sup = sorted([max(bx0, px0 + bearing), min(bx1, px1 - bearing)] + [p_["x"] for p_ in rf.get("purlin_posts", [])])
        roof_span = max((off - t / 2) / cos, (half - off) / cos)
        kw = m.cfg.get("knee_walls", [])
        if "bak" not in sides and kw:          # back side carried by a knee wall instead of a purlin
            kd = min(W - k["y"] for k in kw)
            roof_span = max(roof_span, (kd - t / 2) / cos)
        m.info.update(purlin_span=max(b_ - a_ for a_, b_ in zip(sup, sup[1:])), purlin_offset=off,
                      ridge_cantilever=(half - off) / cos)
        # Posts carrying the purlin on top of interior walls
        for pp in rf.get("purlin_posts", []):
            pr = m.purlins[0]
            pw, pt_ = pp.get("width", 300), pp.get("t", 100)
            z0 = m.info["floor_level"] + pp.get("z", m.cfg["cabin"]["wall_height"])   # e.g. on top of the hems floor
            m.panel(pp.get("name", "Stolpe under ås"), "Innervegg", pt_, pw, pr["bottom"] - z0,
                    box(pt_, pw, pr["bottom"] - z0, pp["x"] - pt_ / 2, pr["y"] - pw / 2, z0), "clt_interior")
    elif rf.get("support") == "crosswalls":
        # Roof elements laid lengthwise (parallel to the ridge), continuous over transverse
        # walls (gables + interior walls carried up to the roof): no purlin, no ridge beam,
        # no outward thrust on the eave walls.
        m.purlins = []
        roof = dict(zu=zu, tan=tan, zw=zw, W=W, beam_bottom=zu(half), beam_y0=half, beam_y1=half)
        lines = sorted([bx0 - t / 2, bx1 + t / 2] + list(rf.get("crosswalls_x", [])))
        roof_span = max(b_ - a_ for a_, b_ in zip(lines, lines[1:]))
        m.info.update(crosswall_spans=[b_ - a_ for a_, b_ in zip(lines, lines[1:])])
    else:
        # Ridge beam (glulam), between the gables, touching the roof underside at its edges
        bb, bh = rf["ridge_beam"]
        beam_top = zu(half - bb / 2)
        beam_bottom = beam_top - bh
        roof = dict(zu=zu, tan=tan, zw=zw, W=W, beam_bottom=beam_bottom,
                    beam_y0=half - bb / 2, beam_y1=half + bb / 2)
        m.board("Tak", "Mønebjelke", (bb, bh), bx1 - bx0, box(bx1 - bx0, bb, bh, bx0, half - bb / 2, beam_bottom))
        roof_span = (half - t) / cos

    # Gable triangles on top of every gable wall (full width, under the roof).
    # They carry the ridge beam – also on both sides of a passage.
    for b in ([] if m.cfg["walls"].get("gable") == "vertical" else bl):    # vertical gables include the triangle
        for wall, x in (("left", b["x0"]), ("right", b["x1"] - t)):
            pts = [(0, zw), (W, zw), (half, zu(half))]
            label = wall_label(m.cfg, b, wall).replace("gavl", "").replace("Gavl", "").strip(" –")
            tri, net = yz_prism(pts, x, t), poly_area(pts) / 1e6
            for o in m.cfg.get("openings", []):
                if o.get("level") != "gable" or o["wall"] != wall or opening_block(m.cfg, o)["name"] != b["name"]:
                    continue
                za = zw + o["sill"]                    # sill measured from the top of the wall
                ya, yb = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
                tri = tri - box(t + 2, yb - ya, o["height"], x - 1, ya, za)
                net -= (yb - ya) * o["height"] / 1e6
                if m.cfg.get("window"):
                    def pl(du, dw, dv, u, w, v, x=x, wall=wall):
                        return box(dw, du, dv, x + w if wall == "left" else x + t - w - dw, u, v)
                    _window_unit(m, o["name"], pl, ya, yb, za, za + o["height"])
                else:
                    m.add(o["name"], "glass", box(10, yb - ya, o["height"], x + (t - 10) / 2, ya, za))
                if za + o["height"] > beam_bottom - 30 and ya < half + bb / 2 and yb > half - bb / 2:
                    m.warnings.append(f"{o['name']}: kolliderer med mønebjelken")
            th_ = zu(half) - zw
            mw = m.cfg["transport"]["max_width"]
            if th_ <= mw:
                m.panel(f"Gavltrekant {label.lower()}", "Gavltrekant", t, W, th_, tri, "clt_wall", net_m2=net)
            else:            # too tall to transport: a lower band (≤ max width high) and a small top triangle
                zc = zw + mw - 100
                lower = tri - box(t + 2, W + 2, th_, x - 1, -1, zc)
                upper = tri - box(t + 2, W + 2, zc - zw + 1, x - 1, -1, zw - 1)
                yc = (zc - zw) / tan
                m.panel(f"Gavltrekant {label.lower()} – nedre", "Gavltrekant", t, W, zc - zw, lower, "clt_wall",
                        net_m2=(W + (W - 2 * yc)) / 2 * (zc - zw) / 1e6)
                m.panel(f"Gavltrekant {label.lower()} – topp", "Gavltrekant", t, W - 2 * yc, zu(half) - zc, upper,
                        "clt_wall", net_m2=(W - 2 * yc) * (zu(half) - zc) / 2 / 1e6)

    # Slots milled in the gable elements, open from the top, so the purlins drop in from
    # above before the roof goes on. Blind from the inside (bearing depth), the outer layer
    # stays whole: tight facade, purlin end grain protected behind the cladding.
    if purlins:
        brg, (pb, ph) = rf.get("purlin_bearing", 120), rf["purlin"]
        joints_hit = []
        for pr in m.purlins:
            for p_ in m.parts:
                if p_.layer == "clt_wall" and "gavl" in p_.name.lower():
                    bb_ = p_.solid.bounding_box()
                    if bb_.min.Y - 1 < pr["y"] < bb_.max.Y + 1:
                        if pr["y"] - pb / 2 < bb_.min.Y + 50 or pr["y"] + pb / 2 > bb_.max.Y - 50:
                            joints_hit.append(f"{pr['side']} ({p_.name})")
                        z_top = zu(pr["y"]) + 300                     # above the element's top edge
                        for xa in [x_ for x_ in (pr["x0"], pr["x1"] - brg) if bb_.min.X - brg - 10 < x_ < bb_.max.X + 10]:
                            p_.solid = p_.solid - box(brg + 5, pb + 10, z_top - (pr["bottom"] - 5),
                                                      xa - (5 if xa == pr["x0"] else 0),
                                                      pr["y"] - pb / 2 - 5, pr["bottom"] - 5)
        for j in joints_hit:
            m.warnings.append(f"Mellomås {j}: sporet ligger for nær en elementskjøt i gavlen – flytt åsen eller skjøten")

    # Roof elements: from eave to ridge, side by side along x – or lengthwise strips
    # (gable to gable) stacked up the slope when the roof spans between cross walls
    slope = (half - y0) / cos
    total = L + 2 * gx
    along = rf.get("element_direction") == "along"
    mw, ml = m.cfg["transport"]["max_width"], m.cfg["transport"].get("max_length", 12000)
    for side, ya, yb in (("front", y0, half), ("bak", half, W - y0)):
        if along:
            for i, (s0, sw) in enumerate(split_equal(slope, mw)):
                # strip from s0 to s0 + sw measured along the slope from the eave
                a = ya + s0 * cos if side == "front" else yb - (s0 + sw) * cos
                b = a + sw * cos
                pts = [(a, zu(a)), (b, zu(b)), (b, zu(b) + dv), (a, zu(a) + dv)]
                if side == "front" and b > half - 1:
                    pts = [(a, zu(a)), (half, zu(half)), (half, zu(half) + dv), (a, zu(a) + dv)]
                m.panel(f"Takelement {side} {i+1} (på langs)", "Tak", rt, total, sw, yz_prism(pts, -gx, total), "clt_roof")
            if total > ml:
                m.warnings.append(f"Takelement på langs: {total:.0f} mm er lengre enn transportgrensen {ml} mm")
        else:
            pts = [(ya, zu(ya)), (yb, zu(yb)), (yb, zu(yb) + dv), (ya, zu(ya) + dv)]
            for i, (x, w) in enumerate(split_equal(total, mw)):
                m.panel(f"Takelement {side} {i+1}", "Tak", rt, slope, w, yz_prism(pts, x - gx, w), "clt_roof")
        m.area("Takflate", slope * total / 1e6)

    ztop = lambda y: zu(y) + dv                     # top of the CLT roof
    top_n = _roof_covering(m, m.cfg.get("roof_covering", {}), ztop, zu, cos, gx, total, y0, half, W, slope)
    roof.update(dv=dv, cos=cos, half=half, cover_n=(m.covering or {}).get("buildup", 0))
    _gutters(m, m.cfg.get("gutters"), zu, dv, tan, gx, y0, W, L)

    m.info.update(
        ridge_height=ztop(half) + top_n / cos,
        eave_height=zu(y0),
        roof_footprint_m2=total * (W - 2 * y0) / 1e6,
        roof_span=roof_span,
    )
    return roof


def _roof_covering(m, cov, ztop, zu, cos, gx, total, y0, half, W, slope):
    """Ventilated roof on top of the CLT, built as the supplier describes it:
    (insulation) → underlay → counter battens along the slope (air gap) →
    battens across → roof boards along the slope. Returns the total build-up
    height (perpendicular to the roof) including the ridge cap.
    """
    if not cov:
        return 0
    L = m.cfg["cabin"]["length"]
    sides = (("front", y0, half, 1), ("bak", half, W - y0, -1))

    def strip(ya, yb, n0, n1):
        """Cross-section of a layer between n0..n1 mm above the CLT (perpendicular)."""
        return [(ya, ztop(ya) + n0 / cos), (yb, ztop(yb) + n0 / cos),
                (yb, ztop(yb) + n1 / cos), (ya, ztop(ya) + n1 / cos)]

    n = 0
    if cov.get("insulation", 0):
        for side, ya, yb, _ in sides:
            m.add(f"Takisolasjon {side}", "roof_insulation", yz_prism(strip(ya, yb, 0, cov["insulation"]), -gx, total))
        n += cov["insulation"]

    ul = cov.get("underlay_thickness", 3)
    for side, ya, yb, _ in sides:
        m.add(f"Undertak {side}", "roof_underlay", yz_prism(strip(ya, yb, n, n + ul), -gx, total))
    n += ul

    # Counter battens (sløyfer) along the slope: they form the ventilation gap
    cw, ch = cov["counter_batten"]
    n_counter = 0
    for side, ya, yb, _ in sides:
        for x in spaced(-gx, L + gx, cov.get("counter_batten_spacing", 600), cw):
            m.board("Taktekking", "Sløyfe", (cw, ch), slope, yz_prism(strip(ya, yb, n, n + ch), x, cw), "roof_battens")
            n_counter += 1
    n += ch
    air_gap = ch

    # Battens (lekter) across the slope
    bw, bh = cov["batten"]                            # [width along the slope, height]
    rows = spaced(0, slope - 30, cov.get("batten_spacing", 600), bw)
    for side, ya, yb, sgn in sides:
        for s in rows:
            a = ya + s * cos if sgn > 0 else yb - (s + bw) * cos
            m.board("Taktekking", "Lekt", (bh, bw), total, yz_prism(strip(a, a + bw * cos, n, n + bh), -gx, total),
                    "roof_battens")
    n += bh

    # Roof boards along the slope, with the joint gap showing
    bt, bwid = cov["board"]
    cover = cov.get("board_cover", bwid)
    count = math.ceil(total / cover)
    for side, ya, yb, _ in sides:
        for i in range(count):
            x = -gx + i * cover
            w = min(cover, total - i * cover) - cov.get("board_gap", 5)
            m.add(f"Takbord {side} {i+1}", "roof_boards", yz_prism(strip(ya, yb, n, n + bt), x, w),
                  kind="Takbord", size=f"{bt}x{bwid}", length=round(slope))
    n += bt

    # Ventilated ridge: cap boards on spacers, an air gap under them
    cap_gap, cap_w = cov.get("ridge_gap", 25), cov.get("ridge_cap_width", 200)
    for side, ya, yb, sgn in sides:
        a, b = (half - cap_w * cos, half) if sgn > 0 else (half, half + cap_w * cos)
        m.add(f"Mønebord {side}", "roof_trim", yz_prism(strip(a, b, n + cap_gap, n + cap_gap + bt), -gx, total))
    top = n + cap_gap + bt

    # Verge boards (vindskier) covering the build-up at the gables
    vt = cov.get("verge", bt)
    pts = [(y0, zu(y0) - 20), (half, zu(half) - 20), (W - y0, zu(W - y0) - 20),
           (W - y0, ztop(W - y0) + n / cos + 20), (half, ztop(half) + top / cos + 10), (y0, ztop(y0) + n / cos + 20)]
    for name, x in (("venstre", -gx - vt), ("høyre", L + gx)):
        m.add(f"Vindski {name}", "roof_trim", yz_prism(pts, x, vt), kind="Vindski")

    board_len = cov.get("board_length", 1e9)
    if slope > board_len:
        m.warnings.append(f"Takbordene må skjøtes: {slope:.0f} mm fra raft til møne, lagerlengde {board_len} mm")
    if air_gap < cov.get("min_air_gap", 48):
        m.warnings.append(f"Luftespalten er {air_gap} mm – under {cov['min_air_gap']} mm")
    m.covering = dict(
        boards=2 * count, board_len=slope, cover_m2=2 * slope * total / 1e6,
        counter_m=n_counter * slope / 1000, battens_m=2 * len(rows) * total / 1000,
        batten_rows=len(rows), screws=2 * count * len(rows) * cov.get("screws_per_crossing", 2),
        air_gap=air_gap, buildup=n, verge_m=4 * slope / 1000, ridge_m=2 * total / 1000,
    )
    return top


def _gutters(m, gc, zu, dv, tan, gx, y0, W, L):
    """Half-round gutters on a fascia board at both eaves, hooks c/c, and downpipes
    with a leaf/rainwater collector – after the supplier's installation guide."""
    if not gc:
        return
    from build123d import Circle

    R, sh = gc["diameter"] / 2, 1.5
    rd = gc["downpipe"] / 2
    fb_t, fb_h = gc.get("fascia", [28, 200])
    x_a, x_b = -gx, L + gx
    length = x_b - x_a
    z_rim = zu(y0) + min(fb_h, dv) - 15            # gutter rim just below the top of the fascia
    half_ring = lambda r_out, r_in: (Circle(r_out) - Circle(r_in)) & (Pos(0, -r_out / 2) * Rectangle(2 * r_out + 2, r_out))
    hooks = 0
    centres = {}
    for key, side, ye, out in (("front", "front", y0, -1), ("back", "bak", W - y0, 1)):
        # Fascia board (forkantbord) on the CLT end – the hooks are side-fixed to it
        fy = ye - fb_t if out < 0 else ye
        m.add(f"Forkantbord {side}", "roof_trim", box(length, fb_t, fb_h, x_a, fy, zu(ye)), kind="Forkantbord")
        face = ye + out * fb_t
        yc = face + out * (R + 15)
        centres[key] = (yc, face)
        prof = Plane.YZ.offset(x_a) * (Pos(yc, z_rim) * half_ring(R, R - sh))
        m.add(f"Takrenne {side}", "gutter", extrude(prof, amount=length), kind="Takrenne",
              size=gc.get("system", ""), length=round(length))
        for x in (x_a, x_b - 2):
            cap = Plane.YZ.offset(x) * (Pos(yc, z_rim) * (Circle(R) & (Pos(0, -R / 2) * Rectangle(2 * R + 2, R))))
            m.add(f"Endebunn {side}", "gutter", extrude(cap, amount=2))
        # Hooks (rennekroker) c/c, the first and last 100 mm in from the ends
        for x in spaced(x_a + 100, x_b - 100, gc.get("hook_spacing", 600), 25):
            ring = Plane.YZ.offset(x) * (Pos(yc, z_rim) * half_ring(R + 4, R))
            arm_y0, arm_y1 = sorted((face, yc + out * R))
            m.add("Rennekrok", "gutter", extrude(ring, amount=25) + box(25, arm_y1 - arm_y0, 4, x, arm_y0, z_rim))
            hooks += 1

    # Downpipes: outlet → bend back to the wall → down the wall, with a rainwater collector
    blocks_ = blocks(m.cfg)
    clamp_c, pipe_m = 0, 0.0
    for i, dp in enumerate(gc.get("downpipes", [])):
        key, x = dp["side"], dp["x"]
        yc, _ = centres[key]
        out = -1 if key == "front" else 1
        side = "front" if key == "front" else "bak"
        y_wall = (0 if out < 0 else W) + out * (wall_out(m.cfg) + rd + 30)
        if not any(b["x0"] <= x <= b["x1"] for b in blocks_):
            m.warnings.append(f"Nedløp {side} x={x}: står ikke inntil en vegg")
        z_out = z_rim - R
        z1 = z_out - 80
        z2 = z1 - abs(yc - y_wall)                  # 45° bend back to the wall
        z_end = gc.get("pipe_end_height", 300)
        parts = _pipe((x, yc, z_out + 10), (x, yc, z1), rd + 8)            # outlet (trakt)
        parts = parts + _pipe((x, yc, z1), (x, y_wall, z2), rd)            # bend
        parts = parts + _pipe((x, y_wall, z2), (x, y_wall, z_end), rd)     # downpipe
        parts = parts + _pipe((x, y_wall, z_end), (x, y_wall + out * 200, z_end - 150), rd)  # utkast
        m.add(f"Nedløp {side}", "gutter", parts, kind="Nedløp", size=f"Ø{gc['downpipe']}")
        if gc.get("collector"):
            zc = gc.get("collector_height", 1100)
            m.add(f"Løv-/vannsamler {side}", "gutter",
                  _pipe((x, y_wall, zc - 190), (x, y_wall, zc + 190), rd + 5), kind="Løv-/vannsamler")
        z = z2 - 200
        while z > z_end + 200:
            m.add("Rørklemme", "gutter", _pipe((x, y_wall, z), (x, y_wall, z + 15), rd + 4))
            clamp_c += 1
            z -= gc.get("clamp_spacing", 2000)
        pipe_m += (z2 - z_end + abs(yc - y_wall) * 1.41 + 250) / 1000

    catch = length * (W - 2 * y0) / 1e6               # horizontal catchment area
    # Longest stretch of gutter to its nearest downpipe (decides the height difference)
    longest_run = 0
    for key in ("front", "back"):
        xs_dp = [dp["x"] for dp in gc.get("downpipes", []) if dp["side"] == key]
        if xs_dp:
            longest_run = max(longest_run, max(min(abs(x - d) for d in xs_dp)
                                               for x in range(int(x_a), int(x_b) + 1, 50)))
    m.gutters = dict(
        system=gc.get("system", ""), gutter_m=2 * length / 1000, hooks=hooks, end_caps=4,
        outlets=len(gc.get("downpipes", [])), downpipe_m=pipe_m, bends=len(gc.get("downpipes", [])),
        clamps=clamp_c, collectors=len(gc.get("downpipes", [])) if gc.get("collector") else 0,
        flashing_m=2 * length / 1000, catchment_m2=catch, litres_per_mm=catch * gc.get("runoff", 0.8),
        fall_mm=gc.get("fall", 2.5) * longest_run / 1000,
    )
