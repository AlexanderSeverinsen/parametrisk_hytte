"""Water/toilet fixtures, off-grid shower and diesel air heater."""

from __future__ import annotations

import math
from build123d import Align, Cylinder, Pos

from .core import _pipe, blocks, box, ext_t, opening_block, wall_out


# ── Generic fixtures (water tank, pump, biomottak, pipes …) ──────────
def _fixtures(m, z_floor):
    for f in m.cfg.get("fixtures", []):
        z0 = (0 if f.get("ground") else z_floor) + f.get("z", 0)
        if "path" in f:                                   # pipe along a polyline (absolute z)
            pts = f["path"]
            sol = None
            for a, b in zip(pts, pts[1:]):
                seg = _pipe(tuple(a), tuple(b), f["diameter"] / 2)
                sol = seg if sol is None else sol + seg
            m.add(f["name"], f["layer"], sol)
            continue
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        if f.get("shape") == "cylinder":
            sol = Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * Cylinder((x1 - x0) / 2, f["height"],
                                                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
        else:
            sol = box(x1 - x0, y1 - y0, f["height"], x0, y0, z0)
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
    wall = hc.get("wall", "back")
    nf = (W if wall == "back" else L) + wo          # outside face of the cladding

    def P(a, n, z):                                  # a along the wall, n out from the cladding
        return (a, nf + n, z) if wall == "back" else (nf + n, a, z)

    def B(a0, a1, n0, n1, z0, z1):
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
    m.heater = dict(model=hc["model"], wall={"back": "bakvegg", "right": "høyre gavl (stua)"}[wall],
                    exhaust_to_opening=dmin, nearest_opening=oname, box_bottom=zb, tank=hc["tank_litres"])
