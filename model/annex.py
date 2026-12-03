"""Open deck along a gable (beyond x = L) and small outbuildings on it (sauna, generator
house) with mono-pitch roofs.

The deck continues the cabin's beam rows: a glulam beam per row on its own piers, joists
hung between the beams (top flush), deck boards along x on top. Its top is level with the
finished floor in the corner outdoor rooms (CLT + membrane/battens + deck boards).

Outbuildings: framed walls (48×98 + cladding, drawn as one solid shell), a mono-pitch roof
at the cabin's pitch falling `-y` or `+y` like the half of the cabin roof it sits next to.
"""

from __future__ import annotations

import math

from build123d import Align, Cylinder, Pos

from .core import box, spaced, wall_out, yz_prism
from .foundation import _deck_boards, deck_thickness, railing_run


def side_deck_top(cfg, z_beam):
    """Top of the side deck: the finished corner-room floor, minus an optional step down."""
    sd = cfg["side_deck"]
    c = next(iter(cfg.get("corner_rooms", [])), {})
    top = z_beam + sd.get("top_above_beam", c.get("floor_clt", 80) + c.get("finish", 28) + deck_thickness(cfg))
    return top - sd.get("step_down", 0)


def _side_deck(m, z_pier, z_beam, ys):
    sd = m.cfg.get("side_deck")
    if not sd:
        return
    L, W = m.cfg["cabin"]["length"], m.cfg["cabin"]["width"]
    wo, fl, fd = wall_out(m.cfg), m.cfg["floor"], m.cfg["foundation"]
    bb, bh = sd.get("beam", fl["beam"])
    jb, jh = sd.get("joist", [48, 198])
    deck = deck_thickness(m.cfg)
    z_top = side_deck_top(m.cfg, z_beam)
    zb_top = z_top - deck                              # top of beams and joists
    z_p = zb_top - bh                                  # top of the new piers
    xa, xb = L + wo + 10, L + sd["depth"]
    ins = sd.get("pier_inset", 200)
    span = m.cfg["checks"].get("max_beam_span", 2400)
    d = fd["pier_diameter"]
    # Deck areas: the terrace itself plus extensions (e.g. the floor under an outbuilding that
    # stands partly beyond the deck edge) – same structure and level
    rects = [(xa, xb, 0, W)] + [(*sorted(e["x"]), *sorted(e["y"])) for e in sd.get("extensions", [])]
    # Support lines along x: the cabin's beam rows (as far out as the deck reaches at that y)
    # plus extra bearers, each a glulam beam on its own piers
    lines = [(y, xa, max(r[1] for r in rects if r[2] <= y <= r[3])) for y in ys]
    lines += [(b["y"], *sorted(b["x"])) for b in sd.get("bearers", [])]
    npier = 0
    for j, (y, x0, x1) in enumerate(lines):
        m.board("Terrasse nord", f"Drager {j+1}", (bb, bh), x1 - x0, box(x1 - x0, bb, bh, x0, y - bb / 2, z_p))
        n = max(2, math.ceil((x1 - x0 - 2 * ins) / span) + 1)
        for i in range(n):
            x = x0 + ins + i * (x1 - x0 - 2 * ins) / (n - 1)
            m.add(f"Pilar terrasse {j+1}-{i+1}", "foundation",
                  Pos(x, y, 0) * Cylinder(d / 2, z_p, align=(Align.CENTER, Align.CENTER, Align.MIN)))
            npier += 1
    m.info["piers"] += npier
    # Joists along y, hung between consecutive support lines that both reach this x
    x_max = max(r[1] for r in rects)
    jx = [x + jb / 2 for x in spaced(xa, x_max, sd.get("joist_spacing", 600), jb)]
    inside = lambda x, y: any(r[0] <= x <= r[1] and r[2] <= y <= r[3] for r in rects)
    for x in jx:
        sup = sorted(y for y, x0, x1 in lines if x0 <= x <= x1)
        for y0, y1 in zip(sup, sup[1:]):
            if inside(x, (y0 + y1) / 2):
                y0, y1 = y0 + bb / 2, y1 - bb / 2
                m.board("Terrasse nord", "Terrassebjelke", (jb, jh), y1 - y0, box(jb, y1 - y0, jh, x - jb / 2, y0, zb_top - jh))
    for r in rects:
        _deck_boards(m, "Terrassebord terrasse nord", *r, zb_top, [x for x in jx if r[0] <= x <= r[1]])
    # In front of a corner outdoor room there is no cladding: boards up to the CLT edge
    for c in m.cfg.get("corner_rooms", []):
        if c["corner"].startswith("x1"):
            ya, yb = (0, c["size"][1]) if c["corner"].endswith("y0") else (W - c["size"][1], W)
            _deck_boards(m, "Terrassebord terrasse nord", L + 10, xa, ya, yb, zb_top)
    area = (xb - L - wo) * W / 1e6
    raise_ = sd.get("terrain_raise", 0)
    height = z_top - raise_
    if raise_:
        # Planned (levelled) gravel under and around the deck – not under the cabin
        reach = sd.get("terrain_reach", 1000)
        x_end = max(r[1] for r in rects) + reach
        m.add("Planert terreng (grus/pukk)", "terrain", box(x_end - L - wo, W + 2 * reach, raise_, L + wo, -reach, 0))
    m.info.update(side_deck_m2=area, side_deck_height=height, side_deck_piers=npier, side_deck_top=z_top,
                  side_deck_terrain=raise_, side_deck_clearance=z_p - raise_)
    m.side_deck = dict(x0=L + wo, x1=xb, y0=0, y1=W, z=z_top)
    # Railing (same slatted style as the main cabin's deck): segments [x0, x1, y0, y1] along the
    # deck edge, between the outbuildings; posts on the inside of the edge
    rc = sd.get("railing")
    if rc:
        stats = dict(posts=0, slats=0, rail_m=0.0)
        pw = rc.get("post", 98)
        segs = []
        for sg in rc["segments"]:
            (x0, x1), (y0, y1) = sorted(sg["x"]), sorted(sg["y"])
            along_x = (x1 - x0) >= (y1 - y0)
            if along_x:
                fixed = y0 if y0 <= 0 else y1 - pw            # front edge: posts at y 0…pw; else inside
                railing_run(m, rc, x0, x1, True, fixed, z_top, stats)
            else:
                fixed = x1 - pw
                railing_run(m, rc, y0, y1, False, fixed, z_top, stats)
            segs.append((x0, x1, y0, y1, along_x, fixed))
        m.side_deck["railing"] = dict(stats, post=pw, segments=segs, height=rc.get("height", 1000))
    if height > 500 and not rc:
        m.warnings.append(f"Terrassen mot nord ligger {height:.0f} mm over terreng – over 0,5 m kreves rekkverk "
                          "(eller planert terreng) og den teller i BYA")


def _annexes(m, z_beam):
    if not m.cfg.get("annexes"):
        return
    z0 = side_deck_top(m.cfg, z_beam) if m.cfg.get("side_deck") else z_beam
    tan = math.tan(math.radians(m.cfg["roof"]["pitch"]))
    m.annexes = []
    for a in m.cfg["annexes"]:
        x0, x1 = sorted(a["x"])
        y0, y1 = sorted(a["y"])
        t = a.get("wall", 130)
        low = a["low"]                                   # wall height at the low (eave) side, above the deck
        fall = a.get("fall", "-y")                       # roof falls towards -y (front) or +y (back)
        dz = (y1 - y0) * tan
        zl, zh = z0 + low, z0 + low + dz
        # roof underside / wall top: low at the side the roof falls towards
        ztop = (lambda y: zl + (y - y0) * tan) if fall == "-y" else (lambda y: zl + (y1 - y) * tan)
        name = a["name"]
        # Walls: shell with a sloping top (outer prism minus the inside)
        shell = yz_prism([(y0, z0), (y1, z0), (y1, ztop(y1)), (y0, ztop(y0))], x0, x1 - x0)
        shell = shell - box(x1 - x0 - 2 * t, y1 - y0 - 2 * t, zh - z0 + 10, x0 + t, y0 + t, z0 - 1)
        # Openings: wall = "-x" | "+x" | "-y" | "+y", center along the wall, sill above the deck
        for o in a.get("openings", []):
            w, h, s = o["width"], o["height"], o.get("sill", 0)
            u0 = o["center"] - w / 2
            if o["wall"] in ("-y", "+y"):
                yy = y0 - 1 if o["wall"] == "-y" else y1 - t - 1
                hole = box(w, t + 2, h, u0, yy, z0 + s)
                pane = box(w - 20, 20, h - 20, u0 + 10, yy + t / 2 - 10, z0 + s + 10)
            else:
                xx = x0 - 1 if o["wall"] == "-x" else x1 - t - 1
                hole = box(t + 2, w, h, xx, u0, z0 + s)
                pane = box(20, w - 20, h - 20, xx + t / 2 - 10, u0 + 10, z0 + s + 10)
            shell = shell - hole
            m.add(f"{name} – {o['name']}", "glass" if o["kind"] == "window" else o.get("layer", "door"), pane)
        m.add(f"{name} – vegger (bindingsverk + kledning)", "cladding", shell, kind="Royal grå")
        # Mono-pitch roof: rafters + boards as one slab, overhang all round
        ov, rt = a.get("overhang", 300), a.get("roof_thickness", 150)
        cosv = math.cos(math.atan(tan))
        ya, yb = y0 - ov, y1 + ov
        za, zb = ztop(ya), ztop(yb)
        dn = rt / cosv
        m.add(f"{name} – tak (pulttak)", "roof_boards",
              yz_prism([(ya, za), (yb, zb), (yb, zb + dn), (ya, za + dn)], x0 - ov, x1 - x0 + 2 * ov),
              kind="Takbord Royal svart")
        # Contents
        for c in a.get("contents", []):
            cx0, cx1 = sorted(c["x"])
            cy0, cy1 = sorted(c["y"])
            cz0 = z0 + c.get("z", 0)
            m.add(f"{name} – {c['name']}", c["layer"], box(cx1 - cx0, cy1 - cy0, c["height"], cx0, cy0, cz0))
        ch = a.get("chimney")
        if ch:
            r = ch.get("diameter", 150) / 2
            zr = max(ztop(ch["at"][1]), ztop(y0), ztop(y1)) + ch.get("above_roof", 800)
            zs = z0 + ch.get("from", 700)
            m.add(f"{name} – pipe", "chimney", Pos(ch["at"][0], ch["at"][1], zs) *
                  Cylinder(r, zr - zs, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        sd = m.side_deck
        beyond = (x1 - max(x0, sd["x1"])) * (y1 - y0) / 1e6 if sd and x1 > sd["x1"] else 0
        # Eave height (gesims) of the high wall: outside of the wall ∩ top of the roof, above planned terrain
        terrain = m.cfg.get("side_deck", {}).get("terrain_raise", 0)
        eave = max(ztop(y0), ztop(y1)) + dn - terrain
        if a.get("max_eave") and eave > a["max_eave"]:
            m.warnings.append(f"{name}: gesimshøyde {eave:.0f} mm over planert terreng (maks {a['max_eave']})")
        m.annexes.append(dict(name=name, eave=eave, rect=(x0, x1, y0, y1), area=(x1 - x0) * (y1 - y0) / 1e6, beyond_deck=beyond,
                              low=low, high=low + dz, wall=t, openings=a.get("openings", [])))
        # Distance to the cabin (fire / Honda: ≥ 1 m to buildings)
        gap = x0 - (m.cfg["cabin"]["length"] + wall_out(m.cfg))
        need = a.get("min_distance")
        if need and gap < need:
            m.warnings.append(f"{name}: {gap:.0f} mm til hytteveggen (krav {need:.0f})")
    m.info["annexes_m2"] = sum(x["area"] for x in m.annexes)
    m.info["annexes_beyond_deck_m2"] = sum(x["beyond_deck"] for x in m.annexes)
