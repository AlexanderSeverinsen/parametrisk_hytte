"""Built-in furniture in 60 mm CLT: kitchen island, bookshelf, beds, nightstands,
wardrobe under the stair – plus bought bar stools. Everything is simple boxes of CLT
that a carpenter can cut from Splitkon offcuts and screw together; the layered edges
are left visible.

Each item also leaves plan symbols in `m.joinery_plan` (level "floor" or "loft"),
which plan.py draws on the floor plan and the loft plan.
"""

from __future__ import annotations

import math
import random

from build123d import Align, Cylinder, Plane, Polygon, Pos, extrude

from .core import _pipe, box


def _joinery(m, z_floor):
    items = m.cfg.get("joinery", [])
    if not items:
        return
    t = m.cfg.get("kitchen", {}).get("clt", 60)
    m.joinery_plan = []
    m.joinery = []
    for it in items:
        level = it.get("level", "floor")
        base = {"loft": m.loft["level"] if m.loft else z_floor,
                "deck": z_floor - m.info.get("deck_step", 0)}.get(level, z_floor)
        z0 = base + it.get("z", 0)
        fn = {"island": _island, "bookshelf": _bookshelf, "bed": _bed, "nightstand": _nightstand,
              "stools": _stools, "rail": _rail, "shelf": _shelf, "hooks": _hooks,
              "woodstore": _woodstore, "dining_table": _dining_table}[it["kind"]]
        fn(m, it, z0, t, level)
        m.joinery.append(dict(name=it["name"], kind=it["kind"], level=level))


def _plan(m, level, shape, *coords, **style):
    m.joinery_plan.append(dict(level=level, shape=shape, coords=coords, **style))


def _clt(m, name, kind, t, solid, a, b):
    """CLT board: listed as a Splitkon element (a × b = its face)."""
    m.panel(name, kind, t, a, b, solid, "clt_furniture")


# ── Kitchen island with open shelves on the kitchen side, knee space on the other ──
def _island(m, it, z0, t, level):
    """Long side along y (shelves "-x"/"+x") or along x (shelves "-y"/"+y")."""
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    h = it.get("height", 900)
    cd = it.get("carcass_depth", 400)                 # open shelf block on the `shelves` side
    side = it.get("shelves", "-x")
    ztop = z0 + h
    name = it["name"]
    along_x = side in ("-y", "+y")
    # local frame: u along the island, v across (depth), mapped back to x/y
    (u0, u1), (v0, v1) = ((x0, x1), (y0, y1)) if along_x else ((y0, y1), (x0, x1))
    def B(ua, ub, va, vb, za, zb):
        return box(ub - ua, vb - va, zb - za, ua, va, za) if along_x else box(vb - va, ub - ua, zb - za, va, ua, za)
    neg = side in ("-x", "-y")
    cv0, cv1 = (v0, v0 + cd) if neg else (v1 - cd, v1)
    _clt(m, f"{name} – benkeplate", "Innredning", t, B(u0, u1, v0, v1, ztop - t, ztop), v1 - v0, u1 - u0)
    for i, uu in enumerate((u0, u1 - t)):            # end panels carry the top and the shelves
        _clt(m, f"{name} – endevegg {i+1}", "Innredning", t, B(uu, uu + t, cv0, cv1, z0, ztop - t), cv1 - cv0, h - t)
    bv = cv1 - t if neg else cv0                     # back panel = knee wall for the stools
    _clt(m, f"{name} – rygg mot krakkene", "Innredning", t, B(u0 + t, u1 - t, bv, bv + t, z0, ztop - t),
         u1 - u0 - 2 * t, h - t)
    sv0, sv1 = (cv0, cv1 - t) if neg else (cv0 + t, cv1)
    n = it.get("shelf_count", 2)
    for k in range(n):                               # bottom shelf 100 above floor, then evenly up
        zs = z0 + 100 + k * (h - t - 100) / n
        _clt(m, f"{name} – hylle {k+1}", "Innredning", t, B(u0 + t, u1 - t, sv0, sv1, zs, zs + t),
             sv1 - sv0, u1 - u0 - 2 * t)
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#efe6d6", label=it.get("label", name))
    if along_x:
        _plan(m, level, "rect", x0, cv0, x1, cv1, dash=True)
    else:
        _plan(m, level, "rect", cv0, y0, cv1, y1, dash=True)
    m.info["island"] = dict(length=u1 - u0, depth=v1 - v0, height=h)


# ── Dining table in CLT: top on an end cabinet with inset fronts (like the kitchen) ──
def _dining_table(m, it, z0, t, level):
    """Table along x. Each short end is either a small cabinet (`cabinet_ends`, "vest"/"øst") –
    long-side panels, inner knee panel, bottom, shelf, middle divider, recessed plinth and two
    inset doors on the outer end face framed by the CLT edges, as in the kitchen – or a plain
    CLT end panel (leg). Smaller chairs on both long sides, pushed `tuck` mm in under the top."""
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    h = it.get("height", 750)
    ed = it.get("end_depth", 350)                    # cabinet depth along the table
    plinth, setback = it.get("plinth", 100), it.get("plinth_setback", 50)
    kc = m.cfg.get("kitchen", {})
    ft, gap = kc.get("front", 19), kc.get("front_gap", 3)
    name = it["name"]
    zt = z0 + h
    cab = set(it.get("cabinet_ends", ["vest", "øst"]))
    m.panel(f"{name} – bordplate", "Innredning", t, x1 - x0, y1 - y0, box(x1 - x0, y1 - y0, t, x0, y0, zt - t),
            it.get("top_layer", "clt_furniture"))
    zb, zc = z0 + plinth, zt - t                       # carcass from the plinth to under the top
    ym = (y0 + y1) / 2
    knee = [x0, x1]
    for end, (ca, cb) in (("vest", (x0, x0 + ed)), ("øst", (x1 - ed, x1))):
        outer_at_low = end == "vest"                   # the outer face looks away from the table
        if end not in cab:                             # plain end panel (leg), set in a little from the end
            xl = x0 + 40 if outer_at_low else x1 - 40 - t
            _clt(m, f"{name} – endevange {end}", "Innredning", t, box(t, y1 - y0 - 80, zc - z0, xl, y0 + 40, z0),
                 y1 - y0 - 80, zc - z0)
            knee[0 if outer_at_low else 1] = xl + t if outer_at_low else xl
            continue
        xi = cb - t if outer_at_low else ca            # inner (knee-side) panel
        knee[0 if outer_at_low else 1] = cb if outer_at_low else ca
        _clt(m, f"{name} – skap {end} innervange", "Innredning", t, box(t, y1 - y0, zc - zb, xi, y0, zb), y1 - y0, zc - zb)
        for ya in (y0, y1 - t):                        # long-side panels
            _clt(m, f"{name} – skap {end} side", "Innredning", t, box(cb - ca, t, zc - zb, ca, ya, zb), cb - ca, zc - zb)
        xa, xb = (ca, cb - t) if outer_at_low else (ca + t, cb)     # inside the cabinet
        _clt(m, f"{name} – skap {end} midtvange", "Innredning", t, box(xb - xa, t, zc - zb, xa, ym - t / 2, zb), xb - xa, zc - zb)
        _clt(m, f"{name} – skap {end} bunn", "Innredning", t, box(xb - xa, y1 - y0 - 2 * t, t, xa, y0 + t, zb), xb - xa, y1 - y0)
        zs = zb + t + (zc - zb - t) / 2
        sa, sb = (xa + ft + gap, xb) if outer_at_low else (xa, xb - ft - gap)   # shelf stands behind the doors
        _clt(m, f"{name} – skap {end} hylle", "Innredning", t, box(sb - sa, y1 - y0 - 2 * t, t, sa, y0 + t, zs - t / 2), sb - sa, y1 - y0)
        xp = ca + setback if outer_at_low else cb - setback - ft
        m.add(f"{name} – sokkel {end}", "kitchen_front", box(ft, y1 - y0 - 2 * setback, plinth, xp, y0 + setback, z0))
        xf = ca if outer_at_low else cb - ft
        for da, db in ((y0 + t, ym - t / 2), (ym + t / 2, y1 - t)):
            m.add(f"{name} – front {end}", "kitchen_front", box(ft, db - da - 2 * gap, zc - zb - t - 2 * gap, xf, da + gap, zb + t + gap))
        _plan(m, level, "rect", ca, y0, cb, y1, dash=True)
    # Chairs (bought, slim): on both long sides between the ends, pushed in under the top
    n = it.get("chairs_per_side", 3)
    cs = it.get("chair", 400)                        # seat width/depth
    tuck = it.get("tuck", 150)                       # how far the seat sits in under the top
    k0, k1 = knee
    for side, ys in (("nord", y1), ("sør", y0)):
        for i in range(n):
            cx = k0 + (i + 0.5) * (k1 - k0) / n
            sy = ys - tuck if side == "nord" else ys + tuck - cs
            seat = box(cs, cs, 30, cx - cs / 2, sy, z0 + 440)
            by = sy + cs - 25 if side == "nord" else sy
            back = box(cs, 25, 360, cx - cs / 2, by, z0 + 470)
            legs = None
            for lx in (cx - cs / 2 + 15, cx + cs / 2 - 33):
                for ly in (sy + 15, sy + cs - 33):
                    leg = box(18, 18, 440, lx, ly, z0)
                    legs = leg if legs is None else legs + leg
            m.add(f"Stol {side} {i+1}", "furniture", seat + back + legs, kind="chair")
            _plan(m, level, "rect", cx - cs / 2, sy, cx + cs / 2, sy + cs)
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#efe6d6", label=it.get("label", name))
    m.info["dining_table"] = dict(length=x1 - x0, depth=y1 - y0, knee=k1 - k0, seats=2 * n)


def _stools(m, it, z0, t, level):
    """Bought bar stools: round seat, four legs, foot ring."""
    sh, r = it.get("seat_height", 650), it.get("seat", 360) / 2
    for i, (cx, cy) in enumerate(it["at"]):
        seat = Pos(cx, cy, z0 + sh - 40) * Cylinder(r, 40, align=(Align.CENTER, Align.CENTER, Align.MIN))
        legs = None
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            leg = _pipe((cx + dx * r * 0.55, cy + dy * r * 0.55, z0 + sh - 40), (cx + dx * r * 0.8, cy + dy * r * 0.8, z0), 13)
            legs = leg if legs is None else legs + leg
        ring = None
        zr = z0 + it.get("foot_ring", 300)
        pts = [(cx + r * 0.72, cy), (cx, cy + r * 0.72), (cx - r * 0.72, cy), (cx, cy - r * 0.72), (cx + r * 0.72, cy)]
        for a, b in zip(pts, pts[1:]):
            seg = _pipe((*a, zr), (*b, zr), 8)
            ring = seg if ring is None else ring + seg
        m.add(f"{it['name']} {i+1}", "furniture", seat + legs + ring, kind="stool")
        _plan(m, level, "circle", cx, cy, r)


# ── Bookshelf against a wall: bays of CLT sides, fixed shelves, open back ──
def _bookshelf(m, it, z0, t, level):
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    h = it.get("height", 2100)
    along_y = (y1 - y0) > (x1 - x0)
    length = (y1 - y0) if along_y else (x1 - x0)
    depth = (x1 - x0) if along_y else (y1 - y0)
    bays = it.get("bays", 3)
    name = it["name"]

    def B(a0, a1, d0, d1, za, zb):                   # a = along the run, d = depth
        return box(d1 - d0, a1 - a0, zb - za, x0 + d0, a0, za) if along_y else \
            box(a1 - a0, d1 - d0, zb - za, a0, y0 + d0, za)
    a_start = y0 if along_y else x0
    edges = [a_start + k * (length - t) / bays for k in range(bays + 1)]
    for k, a in enumerate(edges):
        _clt(m, f"{name} – side {k+1}", "Innredning", t, B(a, a + t, 0, depth, z0, z0 + h), depth, h)
    shelves = it.get("shelves", 5)                   # incl. bottom and top
    for k in range(shelves):
        zs = z0 + it.get("plinth", 0) + k * (h - t - it.get("plinth", 0)) / max(shelves - 1, 1)
        for a, b in zip(edges, edges[1:]):
            _clt(m, f"{name} – hylle", "Innredning", t, B(a + t, b, 0, depth, zs, zs + t), b - a - t, depth)
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#efe6d6", label=it.get("label", name))
    for a in edges[1:-1]:
        _plan(m, level, "line", *((x0, a + t / 2, x1, a + t / 2) if along_y else (a + t / 2, y0, a + t / 2, y1)))


# ── Bed: CLT deck on three cross fins (open long sides = storage), headboard, mattress ──
def _bed(m, it, z0, t, level):
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    head = it.get("head", "-x")
    hd = it.get("deck_height", 400)                  # top of the deck
    hb = it.get("headboard", 0)                      # headboard height above floor (0 = none)
    mt = it.get("mattress", [1500, 2000, 200])
    name = it["name"]
    along_x = head in ("-x", "+x")                   # bed length runs along x
    # Headboard at the head end, deck beyond it
    if hb:
        if head == "-x":
            hbs, (dx0, dx1) = box(t, y1 - y0, hb, x0, y0, z0), (x0 + t, x1)
        elif head == "+x":
            hbs, (dx0, dx1) = box(t, y1 - y0, hb, x1 - t, y0, z0), (x0, x1 - t)
        elif head == "-y":
            hbs = box(x1 - x0, t, hb, x0, y0, z0)
        else:
            hbs = box(x1 - x0, t, hb, x0, y1 - t, z0)
        _clt(m, f"{name} – hodegavl", "Innredning", t, hbs, (y1 - y0) if along_x else (x1 - x0), hb)
    else:
        dx0, dx1 = x0, x1
    if not along_x:
        dx0, dx1 = x0, x1
    dy0, dy1 = (y0, y1) if along_x else ((y0 + t, y1) if head == "-y" and hb else (y0, y1 - t) if hb else (y0, y1))
    _clt(m, f"{name} – sengebunn", "Innredning", t, box(dx1 - dx0, dy1 - dy0, t, dx0, dy0, z0 + hd - t),
         dx1 - dx0, dy1 - dy0)
    # Three fins across the bed, set in 100 mm from the long sides (feet don't stub on them)
    fin_h = hd - t
    L = (dx1 - dx0) if along_x else (dy1 - dy0)
    for k, f in enumerate((0.0, 0.5, 1.0)):
        if along_x:
            fx = dx0 + 80 + f * (L - 160 - t)
            sol = box(t, dy1 - dy0 - 200, fin_h, fx, dy0 + 100, z0)
        else:
            fy = dy0 + 80 + f * (L - 160 - t)
            sol = box(dx1 - dx0 - 200, t, fin_h, dx0 + 100, fy, z0)
        _clt(m, f"{name} – tverrvange {k+1}", "Innredning", t, sol, (dy1 - dy0 - 200) if along_x else (dx1 - dx0 - 200), fin_h)
    # Mattress centred on the deck
    mw, ml, mh = mt
    mx, my = (ml, mw) if along_x else (mw, ml)
    cx, cy = (dx0 + dx1) / 2, (dy0 + dy1) / 2
    m.add(f"{name} – madrass {mw // 10}×{ml // 10}", "textile", box(mx, my, mh, cx - mx / 2, cy - my / 2, z0 + hd),
          kind="Madrass")
    # Pillows at the head end
    n = 2 if mw >= 1200 else 1
    for k in range(n):
        if along_x:
            px = dx0 + 40 if head == "-x" else dx1 - 40 - 450
            w = (my - 80) / n
            py = cy - my / 2 + 40 + k * w
            m.add(f"{name} – pute", "textile", box(450, w - 40, 110, px, py + 20, z0 + hd + mh))
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#efe6d6")
    _plan(m, level, "rect", cx - mx / 2, cy - my / 2, cx + mx / 2, cy + my / 2, label=it.get("label", f"seng {mw // 10}×{ml // 10}"))
    if along_x:
        pxl = dx0 + 520 if head == "-x" else dx1 - 520
        _plan(m, level, "line", pxl, cy - my / 2, pxl, cy + my / 2)


def _nightstand(m, it, z0, t, level):
    """Open CLT cube: top, bottom, two sides, open towards the bed."""
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    h = it.get("height", 450)
    open_ = it.get("open", "+y")
    name = it["name"]
    _clt(m, f"{name} – topp", "Innredning", t, box(x1 - x0, y1 - y0, t, x0, y0, z0 + h - t), x1 - x0, y1 - y0)
    _clt(m, f"{name} – bunn", "Innredning", t, box(x1 - x0, y1 - y0, t, x0, y0, z0), x1 - x0, y1 - y0)
    if open_ in ("+y", "-y"):
        for xx in (x0, x1 - t):
            _clt(m, f"{name} – side", "Innredning", t, box(t, y1 - y0, h - 2 * t, xx, y0, z0 + t), y1 - y0, h - 2 * t)
    else:
        for yy in (y0, y1 - t):
            _clt(m, f"{name} – side", "Innredning", t, box(x1 - x0, t, h - 2 * t, x0, yy, z0 + t), x1 - x0, h - 2 * t)
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#efe6d6")


# ── Wardrobe pieces: clothes rail, plain shelves, hook rail ──────────
def _rail(m, it, z0, t, level):
    (xa, ya), (xb, yb) = it["from"], it["to"]
    z = z0 + it["height"]
    m.add(it["name"], "door_hardware", _pipe((xa, ya, z), (xb, yb, z), it.get("diameter", 25) / 2), kind="Klesstang")
    _plan(m, level, "line", xa, ya, xb, yb, dash=True, label=it.get("label"))


def _shelf(m, it, z0, t, level):
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    for k, zz in enumerate(it["heights"]):
        _clt(m, f"{it['name']} {k+1}", "Innredning", t, box(x1 - x0, y1 - y0, t, x0, y0, z0 + zz), x1 - x0, y1 - y0)
    _plan(m, level, "rect", x0, y0, x1, y1, dash=True, label=it.get("label"))


def _hooks(m, it, z0, t, level):
    """Hook rail: a board on the wall with round wooden pegs."""
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    z = z0 + it["height"]
    bh = it.get("board", 95)
    out = it.get("out", "+y")
    m.add(it["name"], "clt_furniture", box(x1 - x0, y1 - y0, bh, x0, y0, z - bh / 2), kind="Knaggrekke")
    n = it.get("pegs", 5)
    for k in range(n):
        if out in ("+y", "-y"):
            px = x0 + (k + 0.5) * (x1 - x0) / n
            ya_ = y1 if out == "+y" else y0
            yb_ = ya_ + (80 if out == "+y" else -80)
            m.add(f"{it['name']} knagg", "clt_furniture", _pipe((px, ya_, z), (px, yb_, z + 25), 12))
        else:
            py = y0 + (k + 0.5) * (y1 - y0) / n
            xa_ = x1 if out == "+x" else x0
            xb_ = xa_ + (80 if out == "+x" else -80)
            m.add(f"{it['name']} knagg", "clt_furniture", _pipe((xa_, py, z), (xb_, py, z + 25), 12))
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#bfb5a3", label=it.get("label"))


# ── Firewood store against a wall (open front and back, on battens off the wall) ──
def _woodstore(m, it, z0, t, level):
    """Open CLT rack for split firewood: crosswise plinth strips under each side panel,
    bottom, top, a fixed shelf halfway, and dividers into bays. Stands 20 mm off the wall
    so the CLT behind can dry, with steel angles at the top against tipping. Filled with
    simulated split logs (deterministic)."""
    (x0, x1), (y0, y1) = sorted(it["x"]), sorted(it["y"])
    h = it.get("height", 2200)
    bays = it.get("bays", 3)
    name = it["name"]
    along_y = (y1 - y0) > (x1 - x0)
    L = (y1 - y0) if along_y else (x1 - x0)
    D = (x1 - x0) if along_y else (y1 - y0)
    a0 = y0 if along_y else x0

    def B(a, b, d0, d1, za, zb):
        return box(d1 - d0, b - a, zb - za, x0 + d0, a, za) if along_y else box(b - a, d1 - d0, zb - za, a, y0 + d0, za)
    plinth = it.get("plinth", 100)
    edges = [a0 + k * (L - t) / bays for k in range(bays + 1)]
    for k, a in enumerate(edges):                  # plinth strips crosswise, right under each side panel:
        _clt(m, f"{name} – sokkel {k+1}", "Innredning", t,  # full depth footprint, direct load path, air/water through
             B(a, a + t, 0, D, z0, z0 + plinth), D, plinth)
    zb = z0 + plinth
    for k, a in enumerate(edges):
        _clt(m, f"{name} – side {k+1}", "Innredning", t, B(a, a + t, 0, D, zb, z0 + h), D, z0 + h - zb)
    levels = [zb, zb + (z0 + h - t - zb) / 2, z0 + h - t]    # bottom, middle shelf, top
    for zz in levels:
        for a, b in zip(edges, edges[1:]):
            _clt(m, f"{name} – hylle", "Innredning", t, B(a + t, b, 0, D, zz, zz + t), b - a - t, D)
    # Tip-over restraint: small steel angles from the top of the outer sides to the wall
    wall_side = it.get("wall", "-x")
    zf = z0 + h - t - 45
    for a in (edges[0], edges[-1]):                # 22 mm into the wall gap + 40 mm onto the side panel
        if along_y:
            xa = x0 - 22 if wall_side == "-x" else x1 - 40
            m.add(f"{name} – veggfeste", "door_hardware", box(62, t, 40, xa, a, zf))
        else:
            ya_ = y0 - 22 if wall_side == "-y" else y1 - 40
            m.add(f"{name} – veggfeste", "door_hardware", box(t, 62, 40, a, ya_, zf))
    # Split logs: wedges (quarters/thirds of a round), stacked in rows per compartment
    rng = random.Random(it.get("seed", 7))
    fill = it.get("fill", [0.95, 0.75])            # lower / upper compartments
    log_len = it.get("log_length", 330)
    n_logs = 0
    for a, b in zip(edges, edges[1:]):
        for ci, (za, zt) in enumerate(((levels[0] + t, levels[1]), (levels[1] + t, levels[2]))):
            top = za + (zt - za) * fill[min(ci, len(fill) - 1)]
            z = za
            while z < top - 60:
                row_h = 0
                y = a + t + 8
                while y < b - 60:
                    r = rng.uniform(55, 80)
                    ang = rng.choice((90, 120, 120, 180))
                    w = 2 * r * (math.sin(math.radians(ang / 2)) if ang < 180 else 1)
                    if y + w > b - 8:
                        break
                    rot = rng.uniform(0, 360)
                    pts = [(0, 0)] + [(r * math.cos(math.radians(rot + ang * i / 6)),
                                       r * math.sin(math.radians(rot + ang * i / 6))) for i in range(7)]
                    xs_, ys_ = [p_[0] for p_ in pts], [p_[1] for p_ in pts]
                    pts = [(px - min(xs_), py - min(ys_)) for px, py in pts]
                    pw, ph = max(xs_) - min(xs_), max(ys_) - min(ys_)
                    d0 = (D - log_len) / 2 + rng.uniform(-15, 15)
                    if along_y:     # log runs along x (into the rack); section in the y-z plane
                        sec = Polygon(*[(y + px, z + py) for px, py in pts], align=None)
                        log = extrude(Plane.YZ.offset(x0 + d0) * sec, log_len)
                    else:
                        sec = Polygon(*[(y + px, z + py) for px, py in pts], align=None)
                        log = extrude(Plane.XZ.offset(-(y0 + d0)) * sec, -log_len)
                    m.add(f"{name} – ved", "firewood", log)
                    n_logs += 1
                    y += pw + rng.uniform(4, 14)
                    row_h = max(row_h, ph)
                z += row_h * 0.85 + 4
    vol = bays * 2 * (D / 1000) * ((L - (bays + 1) * t) / bays / 1000) * ((levels[1] - levels[0] - t) / 1000)
    m.info["woodstore"] = dict(volume_m3=vol, logs=n_logs)
    _plan(m, level, "rect", x0, y0, x1, y1, fill="#e6d3b3", label=it.get("label", name))
