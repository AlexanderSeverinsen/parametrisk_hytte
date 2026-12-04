"""Water/toilet fixtures, macerator toilet, off-grid shower and diesel air heater."""

from __future__ import annotations

import math
from build123d import Align, Axis, Box, Cylinder, Ellipse, Pos, Rot, fillet, loft

from .core import _pipe, blocks, box, ext_t, opening_block, wall_out, yz_prism


# ── Generic fixtures (water tank, pump, biomottak, pipes …) ──────────
CUT_LAYERS = {"clt_roof", "clt_wall", "clt_interior", "clt_loft", "clt_floor", "clt_kitchen"}


def _cut_clt(m, cutter):
    """Mill/drill a fixture's path or box into the CLT elements it passes through (factory CNC:
    cable grooves, drilled channels, recesses for boxes), so it shows on the elements."""
    cb = cutter.bounding_box()
    for p in m.parts:
        if p.layer not in CUT_LAYERS:
            continue
        bb = p.solid.bounding_box()
        if bb.max.X < cb.min.X or bb.min.X > cb.max.X or bb.max.Y < cb.min.Y or bb.min.Y > cb.max.Y \
                or bb.max.Z < cb.min.Z or bb.min.Z > cb.max.Z:
            continue
        cut = p.solid - cutter
        if abs(cut.volume - p.solid.volume) > 1:
            p.solid = cut
            m.info["clt_cuts"] = m.info.get("clt_cuts", 0) + 1


def _cut_segment(a, b, w):
    """Cutter for one straight piece of a groove/drill: square section w × w. Horizontal runs
    along x are boxes, runs along y (also on the roof slope) are prisms in the y-z plane,
    vertical ones are drilled holes; anything else falls back to a round pipe. Plain shapes
    keep the milled CLT easy to mesh."""
    (x0, y0, z0), (x1, y1, z1) = a, b
    h = w / 2
    if abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6:
        return Pos(x0, y0, min(z0, z1)) * Cylinder(h, abs(z1 - z0), align=(Align.CENTER, Align.CENTER, Align.MIN))
    if abs(y1 - y0) < 1e-6 and abs(z1 - z0) < 1e-6:
        return box(abs(x1 - x0) + w, w, w, min(x0, x1) - h, y0 - h, z0 - h)
    if abs(x1 - x0) < 1e-6:
        if y1 < y0:
            (y0, z0), (y1, z1) = (y1, z1), (y0, z0)
        k = (z1 - z0) / (y1 - y0)
        ya, yb = y0 - h, y1 + h
        za, zb = z0 - h * k, z1 + h * k
        return yz_prism([(ya, za - h), (yb, zb - h), (yb, zb + h), (ya, za + h)], x0 - h, w)
    return _pipe(tuple(a), tuple(b), h)


def _fixtures(m, z_floor):
    for f in m.cfg.get("fixtures", []):
        z0 = (0 if f.get("ground") else z_floor) + f.get("z", 0)
        if "path" in f:                                   # pipe along a polyline (absolute z)
            pts = f["path"]
            sol = None
            for a, b in zip(pts, pts[1:]):
                seg = _pipe(tuple(a), tuple(b), f["diameter"] / 2)
                sol = seg if sol is None else sol + seg
            if f.get("cut"):                              # groove / drilled channel, `cut` = its width
                for a, b in zip(pts, pts[1:]):
                    _cut_clt(m, _cut_segment(a, b, f["cut"]))
            m.add(f["name"], f["layer"], sol)
            continue
        if "outline" in f:                                # flat slab over a polygon (e.g. a floor covering)
            from build123d import Polygon, extrude
            sol = extrude(Pos(0, 0, z0) * Polygon(*[tuple(q) for q in f["outline"]], align=None), f["height"])
            m.add(f["name"], f["layer"], sol, kind=f.get("kind", ""))
            continue
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        if f.get("shape") == "cylinder":
            sol = Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * Cylinder((x1 - x0) / 2, f["height"],
                                                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
        else:
            sol = box(x1 - x0, y1 - y0, f["height"], x0, y0, z0)
        if f.get("cut"):                                  # recess milled for the box (e.g. switch box)
            _cut_clt(m, sol)
        m.add(f["name"], f["layer"], sol, kind=f.get("kind", ""))


# ── Off-grid shower (hand-pumped, gravity) ───────────────────────────
def _shower(m, z_floor):
    """Mökkisuihku-type shower: wall panel with hand pump, overhead basin with a
    round rain nozzle, suction hose to a bucket of pre-mixed warm water."""
    sc = m.cfg.get("shower")
    if not sc:
        return
    fx, cy = sc["wall_face_x"], sc["center_y"]      # inner face of the wall (panel faces +x)
    pw, ph, pd = sc["panel"]
    bw, bh, bd = sc["basin"]
    nd, nh = sc["nozzle"]
    z_basin_top = z_floor + sc["nozzle_height"] + sc["nozzle_drop"]
    z_panel_top = z_basin_top - bh
    z_panel_bot = z_panel_top - ph
    m.add(sc["model"], "shower", box(pd, pw, ph, fx, cy - pw / 2, z_panel_bot), kind="Dusj")
    m.add("Dusjbasseng", "shower", box(bd, bw, bh, fx, cy - bw / 2, z_basin_top - bh))
    nx = fx + sc.get("nozzle_from_wall", 420)
    m.add("Dusjdyse", "shower", _pipe((nx, cy, z_basin_top - bh), (nx, cy, z_basin_top - bh - 70), 15) +
          _pipe((nx, cy, z_basin_top - sc["nozzle_drop"] - 10), (nx, cy, z_basin_top - sc["nozzle_drop"]), nd / 2))
    zh = z_panel_bot + ph * 0.45                     # pump handle
    m.add("Pumpehåndtak", "shower_detail", _pipe((fx + pd, cy, zh), (fx + pd + 60, cy + 40, zh + 380), 12))
    bx, by = sc["bucket_at"]
    bdia, bhgt = sc["bucket"]
    m.add(f"Vannbøtte {sc['bucket_litres']} l", "shower_detail",
          _pipe((bx, by, z_floor), (bx, by, z_floor + bhgt), bdia / 2))
    m.add("Sugeslange", "shower_detail", _pipe((fx + pd / 2, cy, z_panel_bot), (bx, by, z_floor + bhgt - 30), 16))
    m.info.update(shower_nozzle=sc["nozzle_height"], shower_litres=sc.get("basin_litres", 0))


# ── Diesel air heater in an outdoor box ("ring hytta varm") ──────────
def _heater(m, W, z_floor):
    """Outdoor box on an exterior wall (back or right gable) with recirculating hot
    air through two wall sleeves, exhaust pointing down and out, fuel tank lower
    than the heater. Servitek: exhaust never under decks/tight spaces or through
    wood; tank below heater (pump pushes upwards); box drained and mouse-proofed."""
    hc = m.cfg.get("heater")
    if not hc:
        return
    L = m.cfg["cabin"]["length"]
    t, wo = ext_t(m.cfg), wall_out(m.cfg)
    wall = hc.get("wall", "back")                    # back | right | front
    nf = {"back": W + wo, "right": L + wo, "front": -wo}[wall]     # outside face of the cladding

    def P(a, n, z):                                  # a along the wall, n out from the cladding
        if wall == "front":
            return (a, nf - n, z)
        return (a, nf + n, z) if wall == "back" else (nf + n, a, z)

    def B(a0, a1, n0, n1, z0, z1):
        if wall == "front":
            return box(a1 - a0, n1 - n0, z1 - z0, a0, nf - n1, z0)
        if wall == "back":
            return box(a1 - a0, n1 - n0, z1 - z0, a0, nf + n0, z0)
        return box(n1 - n0, a1 - a0, z1 - z0, nf + n0, a0, z0)

    bw, bd, bh = hc["box"]                           # along wall, out from wall, height
    a0, zb = hc["at"], hc["box_bottom"]
    m.add("Varmerkasse (aluminium)", "heater", B(a0, a0 + bw, 0, bd, zb, zb + bh), kind="Dieselvarmer")
    hw, hd, hh = hc["unit"]
    m.add("Autoterm Air 4D", "heater_unit",
          B(a0 + (bw - hw) / 2, a0 + (bw + hw) / 2, 40, 40 + hh, zb + (bh - hd) / 2, zb + (bh + hd) / 2))
    for name, da, d in (("Varmluft inn til hytta", hc["hot_x"], 125), ("Returluft fra hytta", hc["return_x"], 100)):
        cz = zb + hc["sleeve_height"]
        m.add(name, "heater_vent", _pipe(P(a0 + da, -(wo + t + 15), cz), P(a0 + da, 5, cz), d / 2))
    ea, ez1 = a0 + hc["exhaust_x"], hc["exhaust_end_height"]
    m.add("Eksos", "heater", _pipe(P(ea, bd * 0.6, zb), P(ea, bd * 0.6, ez1), hc["exhaust_d"] / 2))
    m.add("Forbrenningsluft", "heater", _pipe(P(ea + 120, bd * 0.4, zb), P(ea + 120, bd * 0.4, zb - 250), 13))
    tw, td, th = hc["tank_box"]
    ta = hc["tank_at"]
    m.add(f"Dieseltank {hc['tank_litres']} l (i skjermet kasse)", "heater_tank",
          B(ta, ta + tw, 20, 20 + td, hc.get("tank_base", 150), hc.get("tank_base", 150) + th))
    for e in hc.get("inside", []):
        ex0, ex1 = sorted(e["x"]); ey0, ey1 = sorted(e["y"])
        m.add(e["name"], "heater_inside", box(ex1 - ex0, ey1 - ey0, e["height"], ex0, ey0, z_floor + e["z"]))

    # Checks
    if hc.get("tank_base", 150) + th > zb:
        m.warnings.append("Dieseltanken står høyere enn varmeren – pumpen skal pumpe oppover (Servitek)")
    if zb < hc.get("min_box_height", 600):
        m.warnings.append(f"Varmerkassen står {zb} mm over bakken – risiko for snø over kassen/eksos")
    if abs(ta + tw / 2 - (a0 + bw / 2)) > hc.get("max_pump_distance", 5000):
        m.warnings.append("Dieselpumpe/tank mer enn 5 m fra varmeren")
    blk = blocks(m.cfg)[-1] if wall == "right" else None
    near = []
    for o in m.cfg.get("openings", []):
        if o["wall"] != wall or o.get("level") == "gable":
            continue
        if wall == "right" and opening_block(m.cfg, o)["name"] != blk["name"]:
            continue
        oa0, oa1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
        dx = max(oa0 - ea, ea - oa1, 0)
        dz = max(z_floor + o["sill"] - ez1, 0)
        near.append((math.hypot(dx, dz), o["name"]))
    dmin, oname = min(near) if near else (1e9, "–")
    if dmin < hc.get("min_exhaust_to_opening", 1000):
        m.warnings.append(f"Eksos {dmin:.0f} mm fra {oname} – hold god avstand til vinduer/dører")
    m.heater = dict(model=hc["model"], wall={"back": "bakvegg", "right": "høyre gavl (stua)", "front": "front (sjøsiden)"}[wall],
                    exhaust_to_opening=dmin, nearest_opening=oname, box_bottom=zb, tank=hc["tank_litres"])


# ── Macerator toilet (Seaflo-type: one-piece porcelain, grinder + pump in the base) ──
def _wc(m, f, z0):
    """Realistic-ish macerator toilet in the footprint f["x"] × f["y"], back towards
    f["head"]. Shape is drawn for 360 × 475 × 440 mm (W × D × H) and scaled to the
    footprint: pedestal, oval bowl with cavity, rear housing for grinder and pump
    (no cistern – pressurised water), seat, closed lid and a flush button on the wall."""
    (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
    head = f.get("head", "-y")
    along_y = head in ("-y", "+y")
    W, D = (x1 - x0, y1 - y0) if along_y else (y1 - y0, x1 - x0)
    H = f.get("height", 440)
    sx, sy, sz = W / 360, D / 475, H / 440

    def ell(cy, z, rx, ry):
        return Pos(0, cy * sy, z * sz) * Ellipse(rx * sx, ry * sy)

    def rbox(w, d, h, y, z, r):
        b = Pos(0, y * sy, z * sz) * Box(w * sx, d * sy, h * sz, align=(Align.CENTER, Align.MIN, Align.MIN))
        return fillet(b.edges().filter_by(Axis.Z), r * min(sx, sy))

    pedestal = loft([ell(250, 0, 105, 150), ell(245, 120, 115, 160), ell(260, 200, 135, 175)])
    bowl = loft([ell(260, 195, 135, 175), ell(272, 300, 170, 192), ell(275, 390, 180, 200)])
    cavity = loft([ell(305, 250, 60, 80), ell(292, 340, 125, 140), ell(288, 392, 140, 155)])
    housing = rbox(300, 135, 390, 0, 0, 45)
    body = pedestal + bowl + housing - cavity
    seat = loft([ell(275, 390, 178, 198), ell(275, 404, 176, 196)]) - \
        loft([ell(290, 389, 118, 135), ell(290, 405, 118, 135)])
    lid = loft([ell(272, 405, 172, 192), ell(272, 424, 168, 188)])
    cover = rbox(300, 120, 50, 0, 390, 40)            # hinge cover over the housing

    if head == "-y":
        place = lambda s_: Pos((x0 + x1) / 2, y0, z0) * s_
    elif head == "+y":
        place = lambda s_: Pos((x0 + x1) / 2, y1, z0) * Rot(0, 0, 180) * s_
    elif head == "-x":
        place = lambda s_: Pos(x0, (y0 + y1) / 2, z0) * Rot(0, 0, -90) * s_
    else:
        place = lambda s_: Pos(x1, (y0 + y1) / 2, z0) * Rot(0, 0, 90) * s_
    name = f.get("name", "Toalett")
    m.add(name, "toilet", place(body), kind="wc")
    m.add(f"{name} (sete)", "toilet", place(seat))
    m.add(f"{name} (lokk)", "toilet", place(lid + cover))
    # Flush button panel on the wall behind (the macerator runs only while it is pressed)
    bz = f.get("button_height", 900)
    m.add(f"{name} (spyleknapp)", "door_hardware",
          place(Pos(0, 0, bz) * Box(80, 14, 120, align=(Align.CENTER, Align.MIN, Align.CENTER))))


def _wall_place(W, wall, b, n0, n1, a0, a1, za, zb):
    """Box on an exterior wall. n = distance out from the CLT outer face (negative = into
    the wall), a = along the wall (absolute x for front/back, y for gables)."""
    if wall == "front":
        return box(a1 - a0, n1 - n0, zb - za, a0, -n1, za)
    if wall == "back":
        return box(a1 - a0, n1 - n0, zb - za, a0, W + n0, za)
    if wall == "left":
        return box(n1 - n0, a1 - a0, zb - za, b["x0"] - n1, a0, za)
    return box(n1 - n0, a1 - a0, zb - za, b["x1"] + n0, a0, za)


# ── Solar air heater / ventilator on a wall (Sunwind AirPlus-type) ───
def _air_heaters(m, W, z_floor):
    """Solar air panel with a built-in PV fan on the outside of the cladding, a duct
    through the wall near the top of the panel, and a grille on the inside face.
    Keeps an unheated cabin dry while nobody is there."""
    t, wo = ext_t(m.cfg), wall_out(m.cfg)
    for ah in m.cfg.get("air_heaters", []):
        b = next(bl for bl in blocks(m.cfg) if bl["name"] == ah["block"])
        wall = ah["wall"]
        pw, ph, pd = ah["size"]                       # width, height, depth as mounted

        def place(n0, n1, a0, a1, za, zb, wall=wall, b=b):
            return _wall_place(W, wall, b, n0, n1, a0, a1, za, zb)

        c = ah["center"]
        a0, a1 = c - pw / 2, c + pw / 2
        z0 = z_floor + ah["bottom"]
        z1 = z0 + ph
        n0 = wo + ah.get("standoff", 10)
        fr = ah.get("frame", 30)
        m.add(ah["name"], "air_heater", place(n0, n0 + pd, a0, a1, z0, z1) -
              place(n0 + pd - 6, n0 + pd + 1, a0 + fr, a1 - fr, z0 + fr, z1 - fr), kind=ah.get("kind", "Solventilator"))
        m.add(f"{ah['name']} (solfanger/solcelle)", "air_heater_glass",
              place(n0 + pd - 8, n0 + pd - 4, a0 + fr, a1 - fr, z0 + fr, z1 - fr))
        # Two ducts through cladding + CLT (manual): rør 1 at the top blows warm air in,
        # rør 2 at the bottom returns room air in heating mode. Inside valves + thermostat.
        d = ah.get("duct", 110)
        g = ah.get("grille", 160)
        zc = z1 - ah.get("duct_from_top", 150)
        zr = z0 + ah.get("return_from_bottom", 150)
        for label, zz in (("rør 1, varmluft inn", zc), ("rør 2, retur i varmemodus", zr)):
            m.add(f"{ah['name']} ({label})", "air_vent", place(-t, n0, c - d / 2, c + d / 2, zz - d / 2, zz + d / 2))
            m.add(f"{ah['name']} (innerventil {label.split(',')[0]})", "air_vent",
                  place(-t - 12, -t, c - g / 2, c + g / 2, zz - g / 2, zz + g / 2))
        tw = ah.get("thermostat", [80, 80, 25])
        side = 1 if ah.get("thermostat_side", "+") == "+" else -1
        ta = c + side * (g / 2 + 60)
        m.add(f"{ah['name']} (termostat)", "air_vent",
              place(-t - tw[2], -t, min(ta, ta + side * tw[0]), max(ta, ta + side * tw[0]),
                    zc - tw[1] / 2, zc + tw[1] / 2))
        # Clearance to openings in the same wall
        for o in m.cfg.get("openings", []):
            if o["wall"] != wall or (opening_block(m.cfg, o) or {}).get("name") != b["name"] or o.get("level") == "gable":
                continue
            u0, u1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
            if a1 + 50 > u0 and a0 - 50 < u1:
                zo0, zo1 = z_floor + o["sill"], z_floor + o["sill"] + o["height"]
                if z1 > zo0 and z0 < zo1:
                    m.warnings.append(f"{ah['name']}: kolliderer med {o['name'].lower()}")
        m.info.setdefault("air_heaters", []).append(dict(name=ah["name"], wall=wall, center=c,
                                                         duct_height=zc - z_floor, return_height=zr - z_floor))


# ── Passive vents through an exterior wall (e.g. exhaust high on the opposite side) ──
def _vents(m, W, z_floor):
    """Adjustable disc valve inside, duct through the CLT and cladding, and an outside
    wall grille with rain hood and insect net. `height` is the centre above the floor
    (can be up in the gable triangle)."""
    t, wo = ext_t(m.cfg), wall_out(m.cfg)
    for v in m.cfg.get("vents", []):
        b = next(bl for bl in blocks(m.cfg) if bl["name"] == v["block"])
        c, zc, d = v["center"], z_floor + v["height"], v.get("duct", 100)
        pl = lambda n0, n1, a0, a1, za, zb: _wall_place(W, v["wall"], b, n0, n1, a0, a1, za, zb)
        m.add(f"{v['name']} (kanal Ø{d})", "air_vent", pl(-t, wo, c - d / 2, c + d / 2, zc - d / 2, zc + d / 2))
        gi = v.get("inside", 150)
        m.add(f"{v['name']} (tallerkenventil)", "air_vent", pl(-t - 20, -t, c - gi / 2, c + gi / 2, zc - gi / 2, zc + gi / 2),
              kind=v.get("kind", "Ventil"))
        go = v.get("outside", 180)
        m.add(f"{v['name']} (veggrist m/ regnhette)", "air_heater",
              pl(wo, wo + 45, c - go / 2, c + go / 2, zc - go / 2, zc + go / 2))
        m.info.setdefault("vents", []).append(dict(name=v["name"], wall=v["wall"], center=c, height=v["height"]))
