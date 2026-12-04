"""2D floor plan (SVG), generated from the same config and model as the 3D cabin.

All geometry is in plan millimetres: x along the front wall, y towards the back.
The SVG viewBox is in mm too, so the drawing is true to scale.
"""

from __future__ import annotations

import math
from html import escape
from pathlib import Path

from model import blocks, ext_t, interior_doors, interior_walls, opening_block, passages

WALL = "#2f3133"
WALL_INT = "#5a5d60"
LINE = "#2f3133"
FURN = "#8b9196"
DIM = "#4d5257"
ROOM_FILL = "#faf8f4"
FONT = "Helvetica, Arial, sans-serif"


class Plan:
    def __init__(self, L, W, margin, extra_bottom, extra_right=0):
        self.L, self.W, self.m = L, W, margin
        self.ox, self.oy = margin, margin + W
        self.width = L + 2 * margin + extra_right
        self.height = W + 2 * margin + extra_bottom
        self.items: list[str] = []

    # plan coords → svg coords
    def P(self, x, y):
        return self.ox + x, self.oy - y

    def pts(self, points):
        return " ".join(f"{a:.1f},{b:.1f}" for a, b in (self.P(x, y) for x, y in points))

    def poly(self, points, fill="none", stroke=LINE, sw=10, extra=""):
        self.items.append(f'<polygon points="{self.pts(points)}" fill="{fill}" stroke="{stroke}" '
                          f'stroke-width="{sw}" {extra}/>')

    def polyline(self, points, stroke=LINE, sw=10, extra=""):
        self.items.append(f'<polyline points="{self.pts(points)}" fill="none" stroke="{stroke}" '
                          f'stroke-width="{sw}" {extra}/>')

    def line(self, a, b, stroke=LINE, sw=10, extra=""):
        self.polyline([a, b], stroke, sw, extra)

    def rect(self, x0, y0, x1, y1, **kw):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], **kw)

    def ellipse(self, cx, cy, rx, ry, stroke=FURN, sw=10, fill="none"):
        x, y = self.P(cx, cy)
        self.items.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
                          f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def text(self, x, y, s, size=170, weight=400, anchor="middle", rotate=0, color=LINE, halo=True):
        X, Y = self.P(x, y)
        tr = f' transform="rotate({rotate} {X:.1f} {Y:.1f})"' if rotate else ""
        h = ' stroke="#fff" stroke-width="60" paint-order="stroke" stroke-linejoin="round"' if halo else ""
        self.items.append(f'<text x="{X:.1f}" y="{Y:.1f}" font-size="{size}" font-weight="{weight}" '
                          f'text-anchor="{anchor}" dominant-baseline="middle" fill="{color}"{h}{tr}>'
                          f'{escape(s)}</text>')

    def svg(self, px_width=1600):
        body = "\n".join(self.items)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width:.0f} {self.height:.0f}" '
                f'width="{px_width}" height="{px_width * self.height / self.width:.0f}" '
                f'font-family="{FONT}" stroke-linecap="square">\n'
                f'<rect width="100%" height="100%" fill="#fff"/>\n{body}\n</svg>\n')


# ── Door / window symbols in a wall's local frame ────────────────────
#  local(u, n) → plan (x, y); u along the wall, n across it.

def door_symbol(p, local, u0, u1, face, into, hinge):
    """Leaf + swing arc. `face` = n of the wall face the door opens from, `into` = ±1."""
    w = u1 - u0
    uh, uo = (u0, u1) if hinge == "start" else (u1, u0)
    s = 1 if uo > uh else -1
    p.line(local(uh, face), local(uh, face + into * w), sw=14)
    arc = [local(uh + s * w * math.sin(a), face + into * w * math.cos(a))
           for a in (i * math.pi / 2 / 24 for i in range(25))]
    p.polyline(arc, sw=6, extra='stroke-dasharray="40 30"')


def gap(p, local, u0, u1, n0, n1):
    p.poly([local(u0, n0 - 4), local(u1, n0 - 4), local(u1, n1 + 4), local(u0, n1 + 4)],
           fill="#fff", stroke="none", sw=0)
    p.line(local(u0, n0), local(u0, n1), sw=8)
    p.line(local(u1, n0), local(u1, n1), sw=8)


def window_symbol(p, local, u0, u1, n0, n1):
    for n in (n0, n1):
        p.line(local(u0, n), local(u1, n), sw=6)
    mid = (n0 + n1) / 2
    p.line(local(u0, mid - 12), local(u1, mid - 12), sw=6)
    p.line(local(u0, mid + 12), local(u1, mid + 12), sw=6)


# ── Furniture ────────────────────────────────────────────────────────

def furniture_symbol(p, f):
    (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
    kind, head = f["kind"], f.get("head", "-y")
    p.rect(x0, y0, x1, y1, fill="#fff", stroke=FURN, sw=10)

    # Strip of `d` along the head side, and the depth/width relative to the head
    def strip(d, inset=0):
        if head == "-x": return (x0 + inset, y0 + inset, x0 + d, y1 - inset)
        if head == "+x": return (x1 - d, y0 + inset, x1 - inset, y1 - inset)
        if head == "-y": return (x0 + inset, y0 + inset, x1 - inset, y0 + d)
        return (x0 + inset, y1 - d, x1 - inset, y1 - inset)

    along_x = head in ("-y", "+y")          # head side runs along x
    depth = (y1 - y0) if along_x else (x1 - x0)
    span = (x1 - x0) if along_x else (y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def from_head(d):
        """Point on the centreline at distance d from the head side."""
        return {"-x": (x0 + d, cy), "+x": (x1 - d, cy), "-y": (cx, y0 + d), "+y": (cx, y1 - d)}[head]

    if kind == "bed":
        n = 2 if span >= 1200 else 1
        sx0, sy0, sx1, sy1 = strip(480, 80)
        for i in range(n):
            if along_x:
                w = (sx1 - sx0) / n
                p.rect(sx0 + i * w + 30, sy0, sx0 + (i + 1) * w - 30, sy1, stroke=FURN, sw=8)
            else:
                w = (sy1 - sy0) / n
                p.rect(sx0, sy0 + i * w + 30, sx1, sy0 + (i + 1) * w - 30, stroke=FURN, sw=8)
        if head == "-x": p.line((x0 + 650, y0), (x0 + 650, y1), stroke=FURN, sw=8)
        if head == "+x": p.line((x1 - 650, y0), (x1 - 650, y1), stroke=FURN, sw=8)
        if head == "-y": p.line((x0, y0 + 650), (x1, y0 + 650), stroke=FURN, sw=8)
        if head == "+y": p.line((x0, y1 - 650), (x1, y1 - 650), stroke=FURN, sw=8)
    elif kind == "sofa":
        p.rect(*strip(220), stroke=FURN, sw=8)
        if along_x:
            p.rect(x0, y0, x0 + 220, y1, stroke=FURN, sw=8)
            p.rect(x1 - 220, y0, x1, y1, stroke=FURN, sw=8)
        else:
            p.rect(x0, y0, x1, y0 + 220, stroke=FURN, sw=8)
            p.rect(x0, y1 - 220, x1, y1, stroke=FURN, sw=8)
    elif kind == "table":
        long_x = (x1 - x0) >= (y1 - y0)
        n = max(1, int(((x1 - x0) if long_x else (y1 - y0)) // 650))
        for i in range(n):
            if long_x:
                c = x0 + (i + 0.5) * (x1 - x0) / n
                p.rect(c - 220, y1 + 80, c + 220, y1 + 500, stroke=FURN, sw=8)
                p.rect(c - 220, y0 - 500, c + 220, y0 - 80, stroke=FURN, sw=8)
            else:
                c = y0 + (i + 0.5) * (y1 - y0) / n
                p.rect(x1 + 80, c - 220, x1 + 500, c + 220, stroke=FURN, sw=8)
                p.rect(x0 - 500, c - 220, x0 - 80, c + 220, stroke=FURN, sw=8)
    elif kind == "bench":
        for d in (depth * 0.5,):
            sx0, sy0, sx1, sy1 = strip(d)
            if head in ("-x", "+x"):
                xx = sx1 if head == "-x" else sx0
                p.line((xx, y0), (xx, y1), stroke=FURN, sw=5)
            else:
                yy = sy1 if head == "-y" else sy0
                p.line((x0, yy), (x1, yy), stroke=FURN, sw=5)
    elif kind in ("wardrobe",):
        p.line((x0, y0), (x1, y1), stroke=FURN, sw=6)
    elif kind == "shower":
        p.line((x0, y0), (x1, y1), stroke=FURN, sw=6)
        p.line((x0, y1), (x1, y0), stroke=FURN, sw=6)
    elif kind == "shelf":
        for d in (depth / 3, 2 * depth / 3):
            sx0, sy0, sx1, sy1 = strip(d)
            if head == "-x": p.line((sx1, y0), (sx1, y1), stroke=FURN, sw=6)
            if head == "+x": p.line((sx0, y0), (sx0, y1), stroke=FURN, sw=6)
            if head == "-y": p.line((x0, sy1), (x1, sy1), stroke=FURN, sw=6)
            if head == "+y": p.line((x0, sy0), (x1, sy0), stroke=FURN, sw=6)
    elif kind == "wc":
        p.rect(*strip(180), stroke=FURN, sw=8)
        bx, by = from_head(180 + (depth - 180) * 0.5)
        r_depth, r_span = (depth - 180) * 0.45, span * 0.4
        p.ellipse(bx, by, r_span if along_x else r_depth, r_depth if along_x else r_span)
    elif kind == "sink":
        bx, by = from_head(depth * 0.55)
        p.ellipse(bx, by, span * 0.35 if along_x else depth * 0.3, depth * 0.3 if along_x else span * 0.35)
    elif kind == "stove":
        p.ellipse(cx, cy, min(x1 - x0, y1 - y0) * 0.33, min(x1 - x0, y1 - y0) * 0.33)
    elif kind == "counter":
        fx = f.get("fixtures", [])
        for i, fix in enumerate(fx):
            t = (i + 0.5) / len(fx)
            px, py = (x0 + t * (x1 - x0), cy) if along_x else (cx, y0 + t * (y1 - y0))
            if fix == "hob":
                for dx in (-130, 130):
                    for dy in (-130, 130):
                        p.ellipse(px + dx, py + dy, 85, 85, sw=8)
            elif fix == "sink":
                p.ellipse(px, py, 230 if along_x else 170, 170 if along_x else 230, sw=8)


def draw_joinery(p, model, level):
    """Built-in CLT furniture (model.joinery_plan): rectangles, circles (stools), lines."""
    for j in getattr(model, "joinery_plan", []):
        if j["level"] != level:
            continue
        c = j["coords"]
        extra = 'stroke-dasharray="40 30"' if j.get("dash") else ""
        if j["shape"] == "rect":
            p.rect(*c, fill=j.get("fill", "none"), stroke=FURN, sw=8, extra=extra)
            if j.get("label"):
                tall = abs(c[3] - c[1]) > 2.5 * abs(c[2] - c[0])
                p.text((c[0] + c[2]) / 2, (c[1] + c[3]) / 2, j["label"], size=95, color=DIM,
                       rotate=-90 if tall else 0)
        elif j["shape"] == "circle":
            p.ellipse(c[0], c[1], c[2], c[2], stroke=FURN, sw=8, fill="#fff")
        elif j["shape"] == "line":
            p.line((c[0], c[1]), (c[2], c[3]), stroke=FURN, sw=6, extra=extra)
            if j.get("label"):
                p.text((c[0] + c[2]) / 2, (c[1] + c[3]) / 2 + 90, j["label"], size=85, color=DIM)


# ── Dimensions ───────────────────────────────────────────────────────

def hdim(p, xs, y, ref_y, size=150):
    """Chain dimension along x at height y; extension lines from ref_y."""
    xs = sorted(set(round(x) for x in xs))
    p.line((xs[0], y), (xs[-1], y), stroke=DIM, sw=6)
    up = 1 if y > ref_y else -1
    for x in xs:
        p.line((x, ref_y + up * 150), (x, y + up * 120), stroke=DIM, sw=5)
        p.line((x - 70, y - 70), (x + 70, y + 70), stroke=DIM, sw=12)
    for a, b in zip(xs, xs[1:]):
        p.text((a + b) / 2, y + 140, f"{b - a}", size=size if b - a > 450 else size * 0.75, color=DIM, halo=False)


def vdim(p, ys, x, ref_x, size=150):
    ys = sorted(set(round(y) for y in ys))
    p.line((x, ys[0]), (x, ys[-1]), stroke=DIM, sw=6)
    out = 1 if x > ref_x else -1
    for y in ys:
        p.line((ref_x + out * 150, y), (x + out * 120, y), stroke=DIM, sw=5)
        p.line((x - 70, y - 70), (x + 70, y + 70), stroke=DIM, sw=12)
    for a, b in zip(ys, ys[1:]):
        p.text(x - 140, (a + b) / 2, f"{b - a}", size=size if b - a > 450 else size * 0.75,
               rotate=-90, color=DIM, halo=False)


class _Swapped:
    """Plan proxy that swaps x and y – for drawing a stair that runs along y with code written for x."""
    def __init__(self, plan):
        self.plan = plan

    def rect(self, x0, y0, x1, y1, **kw):
        self.plan.rect(y0, x0, y1, x1, **kw)

    def line(self, a, b, **kw):
        self.plan.line(a[::-1], b[::-1], **kw)

    def poly(self, pts, **kw):
        self.plan.poly([q[::-1] for q in pts], **kw)

    def text(self, x, y, *a, **kw):
        self.plan.text(y, x, *a, **kw)


# ── Main ─────────────────────────────────────────────────────────────

def floor_plan(model, path: Path):
    cfg = model.cfg
    L, W = cfg["cabin"]["length"], cfg["cabin"]["width"]
    t, cl = ext_t(cfg), cfg["walls"].get("cladding", 0)
    front_ext = 0
    if model.open_deck:
        front_ext = -model.open_deck["y0"] + (model.info.get("deck_stair_run", 0))
    sd = model.side_deck
    right_ext = max([sd["x1"]] + [a["rect"][1] for a in model.annexes]) - L if sd else 0
    p = Plan(L, W, margin=1700, extra_bottom=2000 + front_ext + (900 if L < 10000 else 0), extra_right=right_ext)

    # Rooms (background)
    for r in model.rooms:
        x0, y0, x1, y1 = r["bounds"]
        p.rect(x0, y0, x1, y1, fill=ROOM_FILL, stroke="none", sw=0)

    for f in cfg.get("furniture", []):
        furniture_symbol(p, f)
    draw_joinery(p, model, "floor")

    # Interior walls
    walls = interior_walls(cfg)
    for w in walls:
        h = w["t"] / 2
        fill = WALL if w["bearing"] else WALL_INT
        if w["axis"] == "x":
            p.rect(w["a"], w["c"] - h, w["b"], w["c"] + h, fill=fill, stroke="none", sw=0)
        else:
            p.rect(w["c"] - h, w["a"], w["c"] + h, w["b"], fill=fill, stroke="none", sw=0)

    # Open deck along the sea side: boards, railing and stair
    od = model.open_deck
    if od:
        p.rect(od["x0"], od["y0"], od["x1"], 0, fill="#f3ece2", stroke=LINE, sw=8)
        for k in range(1, int((od["x1"] - od["x0"]) // 145)):
            x = od["x0"] + k * 145
            p.line((x, od["y0"]), (x, 0), stroke="#d9cfc2", sw=5)
    if model.deck_stair:
        ds = model.deck_stair
        y_end = ds["y_edge"] - ds["n"] * ds["g"] + ds["g"] * 0.4
        p.rect(ds["x0"], y_end, ds["x1"], ds["y_edge"], fill="#fff", stroke=LINE, sw=8)
        for i in range(1, ds["n"]):
            p.line((ds["x0"], ds["y_edge"] - i * ds["g"]), (ds["x1"], ds["y_edge"] - i * ds["g"]), stroke=LINE, sw=5)
        cxs = (ds["x0"] + ds["x1"]) / 2
        p.line((cxs, ds["y_edge"] - 60), (cxs, y_end + 120), stroke=LINE, sw=8)
        p.poly([(cxs, y_end + 60), (cxs - 70, y_end + 200), (cxs + 70, y_end + 200)], fill=LINE, stroke="none", sw=0)
        p.text(ds["x1"] + 120, (y_end + ds["y_edge"]) / 2, "NED", size=110, weight=600, anchor="start")
    if model.railing and od:
        rw = cfg["open_deck"]["railing"].get("post", 98)
        s_gap = (model.deck_stair["x0"], model.deck_stair["x1"]) if model.deck_stair else None
        segs = [(od["x0"], s_gap[0]), (s_gap[1], od["x1"])] if s_gap else [(od["x0"], od["x1"])]
        for a, b in segs:
            p.rect(a, od["y0"], b, od["y0"] + rw, fill="#9a988f", stroke="none", sw=0)
        for x in (od["x0"], od["x1"] - rw):
            p.rect(x, od["y0"], x + rw, od["y1"], fill="#9a988f", stroke="none", sw=0)
        p.text((od["x0"] + od["x1"]) / 2 + 2600, (od["y0"] + od["y1"]) / 2,
               f"Uteterrasse {od and model.info['open_deck_m2']:.1f} m² · rekkverk 1,0 m".replace(".", ","),
               size=140, color=DIM)

    # Open deck along the gable with outbuildings (sauna, generator house) – mono-pitch roofs
    if sd:
        p.rect(sd["x0"], sd["y0"], sd["x1"], sd["y1"], fill="#f3ece2", stroke=LINE, sw=8)
        for k in range(1, int((sd["y1"] - sd["y0"]) // 225)):
            p.line((sd["x0"], sd["y0"] + k * 225), (sd["x1"], sd["y0"] + k * 225), stroke="#d9cfc2", sw=5)
        p.text((sd["x0"] + sd["x1"]) / 2, W * 0.65 + 80, "Terrasse", size=170, weight=600)
        p.text((sd["x0"] + sd["x1"]) / 2, W * 0.65 - 150,
               f"{model.info['side_deck_m2']:.1f} m²".replace(".", ","), size=120, color=DIM)
    if sd and sd.get("railing"):
        pw = sd["railing"]["post"]
        for x0, x1, y0, y1, along_x, fixed in sd["railing"]["segments"]:
            if along_x:
                p.rect(x0, fixed, x1, fixed + pw, fill="#9a988f", stroke="none", sw=0)
            else:
                p.rect(fixed, y0, fixed + pw, y1, fill="#9a988f", stroke="none", sw=0)
    for a in model.annexes:
        x0, x1, y0, y1 = a["rect"]
        tw = a["wall"]
        p.rect(x0, y0, x1, y1, fill=WALL_INT, stroke="none", sw=0)
        p.rect(x0 + tw, y0 + tw, x1 - tw, y1 - tw, fill=ROOM_FILL, stroke="none", sw=0)
        for o in a["openings"]:
            u0, u1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
            if o["wall"] in ("-y", "+y"):
                yy = y0 if o["wall"] == "-y" else y1 - tw
                p.rect(u0, yy, u1, yy + tw, fill="#fff", stroke=LINE, sw=5)
            else:
                xx = x0 if o["wall"] == "-x" else x1 - tw
                p.rect(xx, u0, xx + tw, u1, fill="#fff", stroke=LINE, sw=5)
        big = (x1 - x0) > 1500
        p.text((x0 + x1) / 2, (y0 + y1) / 2 + (60 if big else 20), a["name"], size=150 if big else 95, weight=600)
        if big:
            p.text((x0 + x1) / 2, (y0 + y1) / 2 - 150, f"{a['area']:.1f} m² · pulttak".replace(".", ","),
                   size=100, color=DIM)

    # Roofed passage: deck boards, and the roof outline (dashed) over everything
    rf = cfg["roof"]
    for a, b in passages(cfg):
        for k in range(1, int(W // 150)):
            p.line((a, k * 150), (b, k * 150), stroke="#d9cfc2", sw=5)
    p.rect(-rf["gable_overhang"], -rf["eave_overhang"], L + rf["gable_overhang"], W + rf["eave_overhang"],
           stroke=DIM, sw=8, extra='stroke-dasharray="120 80"')

    # Exterior walls: one ring per volume
    for b in blocks(cfg):
        x0, x1 = b["x0"], b["x1"]
        outer = [(x0 - cl, -cl), (x1 + cl, -cl), (x1 + cl, W + cl), (x0 - cl, W + cl)]
        inner = [(x0 + t, t), (x1 - t, t), (x1 - t, W - t), (x0 + t, W - t)]
        p.items.append(f'<path d="M {p.pts(outer)} Z M {p.pts(inner)} Z" fill="{WALL}" fill-rule="evenodd"/>')
        # Element joints at the corners: front/back run through, gables sit between
        for g0, g1 in ((x0 - cl, x0 + t), (x1 - t, x1 + cl)):
            for y in (t, W - t):
                p.line((g0, y), (g1, y), stroke="#fff", sw=10)

    # Diagonal walls
    for dw in getattr(model, "diagonal_walls", []):
        (xa, ya), (xb, yb), tw = dw["a"], dw["b"], dw["t"]
        L_ = math.hypot(xb - xa, yb - ya)
        ux, uy = (xb - xa) / L_, (yb - ya) / L_
        nx, ny = -uy * tw / 2, ux * tw / 2
        ex, ey = ux * tw / 2, uy * tw / 2
        p.poly([(xa - ex + nx, ya - ey + ny), (xb + ex + nx, yb + ey + ny), (xb + ex - nx, yb + ey - ny),
                (xa - ex - nx, ya - ey - ny)], fill=WALL_INT, stroke="none", sw=0)

    # Covered outdoor rooms in corners: open floor with deck boards, inner walls, corner column,
    # the CLT band above the opening shown dashed
    for r in getattr(model, "corner_rooms", []):
        x0, x1, y0, y1 = r["rect"]
        cx0, cy0 = x0 == 0, y0 == 0
        ex0, ex1 = (x0 - cl - 5, x1) if cx0 else (x0, x1 + cl + 5)
        ey0, ey1 = (y0 - cl - 5, y1) if cy0 else (y0, y1 + cl + 5)
        p.rect(ex0, ey0, ex1, ey1, fill="#f3ece2", stroke="none", sw=0)
        for k in range(1, int((x1 - x0) // 225) + 1):
            xx = x0 + k * 225
            if xx < x1:
                p.line((xx, y0), (xx, y1), stroke="#d9cfc2", sw=5)
        # inner walls (heated side)
        if cy0:
            p.rect(t if cx0 else x0 - t, y1, x1 + t if cx0 else L - t, y1 + t, fill=WALL, stroke="none", sw=0)
        else:
            p.rect(t if cx0 else x0 - t, y0 - t, x1 + t if cx0 else L - t, y0, fill=WALL, stroke="none", sw=0)
        if cx0:
            p.rect(x1, t if cy0 else y0 - t, x1 + t, y1 + t if cy0 else W - t, fill=WALL, stroke="none", sw=0)
        else:
            p.rect(x0 - t, t if cy0 else y0 - t, x0, y1 + t if cy0 else W - t, fill=WALL, stroke="none", sw=0)
        # band above (dashed) along the two open edges, and the glulam column
        bx = (x0, x1)
        yb = 0 if cy0 else W
        xb = 0 if cx0 else L
        p.line((x0, yb), (x1, yb), stroke=LINE, sw=8, extra='stroke-dasharray="60 40"')
        p.line((xb, y0), (xb, y1), stroke=LINE, sw=8, extra='stroke-dasharray="60 40"')
        cw = 140
        px0 = x0 if cx0 else x1 - cw
        py0 = y0 if cy0 else y1 - cw
        p.rect(px0, py0, px0 + cw, py0 + cw, fill="#c4935a", stroke=LINE, sw=6)
        for d in getattr(model, "corner_doors", []):
            if d["room"] != r["name"]:
                continue
            local = (lambda u, n: (u, n)) if d["wall"] == "x" else (lambda u, n: (n, u))
            gap(p, local, d["u0"], d["u1"], d["n0"], d["n1"])
            out_face = d["n1"] if d["out_side"] > 0 else d["n0"]       # exterior doors open outwards
            door_symbol(p, local, d["u0"], d["u1"], out_face, d["out_side"], d.get("hinge", "start"))
        p.text((x0 + x1) / 2, (y0 + y1) / 2 + 110, r["name"].replace("Uterom ", "Uterom\u00a0"), size=150, weight=600)
        p.text((x0 + x1) / 2, (y0 + y1) / 2 - 120,
               f"{r['area']:.1f} m² under tak · {r['drop']:.0f} mm lavere".replace(".", ","), size=110, color=DIM)

    # Interior doors
    for d in interior_doors(cfg, walls):
        w = d["wall"]
        if w is None:
            continue
        local = (lambda u, n, w=w: (u, w["c"] + n)) if w["axis"] == "x" else (lambda u, n, w=w: (w["c"] + n, u))
        h = w["t"] / 2
        gap(p, local, d["u0"], d["u1"], -h, h)
        if d.get("kind", "door") == "door":
            into = 1 if d.get("swing", "+").startswith("+") else -1
            door_symbol(p, local, d["u0"], d["u1"], into * h, into, d.get("hinge", "start"))

    # Exterior openings (centres are absolute: x for front/back, y for gables)
    edges = {"front": [], "back": [], "left": [], "right": []}
    bl = blocks(cfg)
    for o in cfg.get("openings", []):
        b = opening_block(cfg, o)
        if b is None or o.get("level") == "gable":
            continue
        local = {
            "front": lambda u, n: (u, n),
            "back": lambda u, n: (u, W - n),
            "left": lambda u, n, b=b: (b["x0"] + n, u),
            "right": lambda u, n, b=b: (b["x1"] - n, u),
        }[o["wall"]]
        u0, u1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
        outer_gable = (o["wall"] == "left" and b["name"] == bl[0]["name"]) or \
                      (o["wall"] == "right" and b["name"] == bl[-1]["name"])
        if o["wall"] in ("front", "back") or outer_gable:
            edges[o["wall"]] += [u0, u1]
        gap(p, local, u0, u1, -cl, t)
        if o["kind"] == "window":
            window_symbol(p, local, u0, u1, -cl, t)
        else:
            door_symbol(p, local, u0, u1, t, 1, o.get("hinge", "start"))

    for a, b in passages(cfg):
        p.text((a + b) / 2, W / 2 + 110, "Overbygd", size=170, weight=600, rotate=-90)
        p.text((a + b) / 2 + 220, W / 2, f"passasje {(b - a) * W / 1e6:.1f} m²".replace(".", ","),
               size=150, rotate=-90)

    # Sauna: insulated lining, stove with its safety zone, chimney and vents
    sc = cfg.get("sauna")
    if model.sauna and sc:
        st = sc["stove"]
        cx, cy = st["center"]
        along_x = st.get("facing", "-x") in ("-x", "+x")
        sx, sy = (st["depth"], st["width"]) if along_x else (st["width"], st["depth"])
        for p_ in model.parts:
            if p_.layer == "sauna_lining" and not p_.name.startswith("Himling"):
                bb = p_.solid.bounding_box()
                p.rect(bb.min.X, bb.min.Y, bb.max.X, bb.max.Y, fill="#efe3c8", stroke="#b9a77f", sw=5)
        d = st["side"]
        p.rect(cx - sx / 2 - d, cy - sy / 2 - d, cx + sx / 2 + d, cy + sy / 2 + d,
               stroke="#c0392b", sw=8, extra='stroke-dasharray="50 40"')
        p.rect(cx - sx / 2, cy - sy / 2, cx + sx / 2, cy + sy / 2, fill="#3a3a3a", stroke=LINE, sw=8)
        ch = sc["chimney"]
        p.ellipse(cx, cy, ch["outer"] / 2, ch["outer"] / 2, stroke="#fff", sw=10)
        p.ellipse(cx, cy, ch["inner"] / 2, ch["inner"] / 2, stroke="#fff", sw=6)
        for p_ in model.parts:
            if p_.layer == "sauna_vent":
                bb = p_.solid.bounding_box()
                p.rect(bb.min.X, bb.min.Y, bb.max.X, bb.max.Y, fill="#9aa0a6", stroke="none", sw=0)
                lbl = "tilluft" if "Tilluft" in p_.name else "avtrekk"
                p.text((bb.min.X + bb.max.X) / 2, bb.max.Y + 110, lbl, size=90, color=DIM)
        sa = model.sauna
        room = next(r for r in model.rooms if r["name"] == sc["room"])
        lx, ly = room.get("label_at", ((room["bounds"][0] + room["bounds"][2]) / 2, (room["bounds"][1] + room["bounds"][3]) / 2))
        p.text(lx, ly - 330, f"himling {sa['height'] / 1000:.1f} m · {sa['eff_volume']:.1f} m³".replace(".", ","),
               size=120, color=DIM)

    # Kitchen: base runs, tall unit, wall cabinets (dashed), sink and hob
    kc = cfg.get("kitchen")
    if model.kitchen and kc:
        def run_rect(run):
            (u0, u1), face, d = sorted(run["u"]), run["face"], run["depth"]
            if run["wall"] in ("x0", "x1"):
                a, b = sorted((face, face + (d if run["wall"] == "x0" else -d)))
                return a, u0, b, u1
            a, b = sorted((face, face + (d if run["wall"] == "y0" else -d)))
            return u0, a, u1, b
        for run in model.kitchen["runs"]:
            p.rect(*run_rect(run), fill="#fff", stroke=FURN, sw=10)
        for run in model.kitchen["tall"]:
            x0_, y0_, x1_, y1_ = run_rect(run)
            p.rect(x0_, y0_, x1_, y1_, fill="#f1ede6", stroke=LINE, sw=10)
            p.line((x0_, y0_), (x1_, y1_), stroke=FURN, sw=6)
            p.line((x0_, y1_), (x1_, y0_), stroke=FURN, sw=6)
        for run in model.kitchen["wall"]:
            p.rect(*run_rect(run), stroke=FURN, sw=6, extra='stroke-dasharray="40 30"')
        for f in model.kitchen["fixtures"]:
            (fx0, fx1), (fy0, fy1) = sorted(f["x"]), sorted(f["y"])
            if f["kind"] == "sink":
                p.ellipse((fx0 + fx1) / 2, (fy0 + fy1) / 2, (fx1 - fx0) / 2.3, (fy1 - fy0) / 2.3, sw=8)
            else:
                for dy in (-140, 140):
                    p.ellipse((fx0 + fx1) / 2, (fy0 + fy1) / 2 + dy, 95, 95, sw=8)

    # Cook stove with fire walls and floor plate
    if model.cookstove:
        c = model.cookstove
        fp = cfg["cookstove"]["floor_plate"]
        fx_ = c.get("facing", "-y") == "-x"
        if fx_:
            p.rect(c["x0"] - fp["front"], c["y0"] - fp["side"], c["x1"] + fp.get("back", 0), c["y1"] + fp["side"],
                   fill="#e4e5e6", stroke="none", sw=0)
        else:
            p.rect(c["x0"] - fp["side"], c["y0"] - fp["front"], c["x1"] + fp["side"], c["y1"] + fp.get("back", 0),
                   fill="#e4e5e6", stroke="none", sw=0)
        for fw in c["firewalls"]:
            p.rect(fw["x0"], fw["y0"], fw["x1"], fw["y1"], fill="#b9b4ab", stroke=LINE, sw=6)
        p.rect(c["x0"], c["y0"], c["x1"], c["y1"], fill="#3a3a3a", stroke=LINE, sw=8)
        cx_ = (c["x0"] + c["x1"]) / 2
        if fx_:
            cy_ = (c["y0"] + c["y1"]) / 2
            p.ellipse(c["x0"] + (c["x1"] - c["x0"]) * 0.42, cy_, 200, 200, stroke="#fff", sw=8)
            p.text(cx_, c["y0"] - 330, "ESSE Bakeheart", size=110, color=DIM)
            p.text(cx_, c["y0"] - 470, "brannmur bak og mot benk", size=90, color=DIM)
        else:
            p.ellipse(cx_, c["y0"] + (c["y1"] - c["y0"]) * 0.42, 200, 200, stroke="#fff", sw=8)
            p.text(cx_, c["y0"] - 420, "ESSE Bakeheart", size=110, color=DIM)
            fws = cfg.get("cookstove", {}).get("firewalls", [])
            note = ("brannmur bak og mot benk" if any(f.get("covers") == "side" for f in fws)
                    else "brannplate bak" if fws else "")
            if note:
                p.text(cx_, c["y0"] - 560, note, size=90, color=DIM)

    # Stair: treads, walking line and arrow pointing up
    if model.stair:
        st = model.stair
        if st.get("swap"):                           # stair along y: draw in a swapped frame (x ↔ y)
            p = _Swapped(p)
        mx = (lambda x: 2 * st["xe"] - x) if st.get("direction") == "-x" else (lambda x: x)
        fa, fb = sorted((mx(st["x_foot"]), st["xe"]))
        p.rect(fa, st["y0"], fb, st["y1"], fill="#fff", stroke=LINE, sw=8)
        for i in range(1, st["n"]):
            fx = mx(st["xs"] + (i - 1) * st["g"])
            p.line((fx, st["y0"]), (fx, st["y1"]), stroke=LINE, sw=5)
        cy = (st["y0"] + st["y1"]) / 2
        foot, top = mx(st["x_foot"]), st["xe"]
        d = 1 if top > foot else -1
        p.line((foot + d * 60, cy), (top - d * 60, cy), stroke=LINE, sw=8)
        p.poly([(top - d * 60, cy), (top - d * 200, cy + 70), (top - d * 200, cy - 70)], fill=LINE, stroke="none", sw=0)
        p.text(foot + d * 260, st["y0"] - 130, "OPP", size=110, weight=600)

        p = getattr(p, "plan", p)

    # Hems above: dashed outline (it lies above the cut plane)
    if model.loft:
        lf, i = model.loft, model.info
        p.rect(lf["x0"], lf["ya"], lf["x1"], lf["yb"], stroke=LINE, sw=10, extra='stroke-dasharray="60 50"')
        p.text(lf["x0"] + 120, lf["yb"] - 160,
               f"- - hems over: {i['loft_floor_m2']:.1f} m², maks fri høyde {i['loft_max_h'] / 1000:.2f} m".replace(".", ","),
               size=110, anchor="start", color=DIM)

    if model.storage_loft:
        sl = model.storage_loft
        p.rect(sl["x0"], sl["y0"], sl["x1"], sl["y1"], stroke=DIM, sw=8, extra='stroke-dasharray="60 50"')
        p.text(sl["x0"] + 120, sl["y1"] - 160, "- - bodhems over", size=100, anchor="start", color=DIM)

    # Room labels
    for r in model.rooms:
        x0, y0, x1, y1 = r["bounds"]
        lx, ly = r.get("label_at", ((x0 + x1) / 2, (y0 + y1) / 2))
        p.text(lx, ly + 110, r["name"], size=190, weight=600)
        p.text(lx, ly - 120, f"{r['area']:.1f} m²".replace(".", ","), size=160)

    # Dimensions (to the outside of the wall frame)
    # Chain with openings close to the wall, overall size further out
    block_edges = [x for b in bl for x in (b["x0"], b["x1"])]
    fr = -cl - front_ext
    for side, ref in (("front", fr), ("back", W + cl)):
        out = -1 if side == "front" else 1
        if edges[side]:
            hdim(p, [0, L, *edges[side]], ref + out * 650, ref)
    hdim(p, block_edges, fr - 1200 if edges["front"] else fr - 650, fr)
    hdim(p, [0, L], fr - (1750 if edges["front"] else 1200), fr)
    for side, ref in (("left", -cl), ("right", L + cl)):
        out = -1 if side == "left" else 1
        if edges[side]:
            vdim(p, [0, W, *edges[side]], ref + out * 650 + (right_ext if side == "right" else 0), ref)
    vdim(p, [0, W], -cl - (1200 if edges["left"] else 650), -cl)

    # Title block
    ty = -cl - front_ext - 2400
    i = model.info
    nb = lambda v: f"{v:.1f}".replace(".", ",")
    p.text(0, ty, cfg["cabin"]["name"] + " – plantegning", size=300, weight=700, anchor="start")
    areas = (f"BYA {nb(i['bya_m2'])} m²   ·   BRA {nb(i['bra_m2'])} m²   ·   "
             + (f"oppvarmet {nb(i['heated_bra_m2'])} m²   ·   " if model.unheated else "")
             + (f"uterom {nb(i['outdoor_rooms_m2'])} m² under tak   ·   " if i.get("outdoor_rooms_m2") else "")
             + (f"hems {nb(i.get('loft_floor_m2', 0))} m² (ikke BRA)" if i.get("loft_floor_m2") else "").rstrip(" ·"))
    build_ = (f"massivtre: yttervegg {t} mm, innervegg {cfg['interior']['clt']} / bærende "
              f"{cfg['interior']['clt_bearing']} mm   ·   mål i mm til utside massivtre")
    narrow = L < 10000                       # small cabins: two text lines, scale bar below
    if narrow:
        p.text(0, ty - 380, areas.rstrip(" ·"), size=150, anchor="start", color=DIM)
        p.text(0, ty - 600, build_, size=150, anchor="start", color=DIM)
    else:
        p.text(0, ty - 380, areas + "   ·   " + build_, size=150, anchor="start", color=DIM)
    # Scale bar 0–5 m
    sx, sy = (0, ty - 1150) if narrow else (L - 5000, ty - 150)
    for k in range(5):
        p.rect(sx + k * 1000, sy, sx + (k + 1) * 1000, sy + 120,
               fill=LINE if k % 2 == 0 else "#fff", stroke=LINE, sw=8)
    for k in range(6):
        p.text(sx + k * 1000, sy + 300, f"{k}", size=140, color=DIM, halo=False)
    p.text(sx + 5000 + 150, sy + 60, "m", size=140, anchor="start", color=DIM, halo=False)

    path.write_text(p.svg())
    return path


# ── Loft plan (hemsplan) ─────────────────────────────────────────────
def loft_plan(model, path: Path):
    """Plan cut ~1 m above the hems floor: hems and storage loft with free-height lines,
    stair opening with railing, ridge beam, gable window, and what is open below."""
    cfg = model.cfg
    if not model.loft:
        return None
    L, W = cfg["cabin"]["length"], cfg["cabin"]["width"]
    t, cl = ext_t(cfg), cfg["walls"].get("cladding", 0)
    lf, i = model.loft, model.info
    nb = lambda v, d=1: f"{v:.{d}f}".replace(".", ",")
    p = Plan(L, W, margin=1700, extra_bottom=2300)
    rf = cfg["roof"]
    c_lo, c_hi = lf["contours"].get(1000, (lf["ya"], lf["yb"]))      # gables are cut where h ≥ 1 m

    # Roof outline (dashed) and ridge (dash-dot)
    p.rect(-rf["gable_overhang"], -rf["eave_overhang"], L + rf["gable_overhang"], W + rf["eave_overhang"],
           stroke=DIM, sw=8, extra='stroke-dasharray="120 80"')
    p.line((-rf["gable_overhang"], W / 2), (L + rf["gable_overhang"], W / 2), stroke=DIM, sw=6,
           extra='stroke-dasharray="200 60 30 60"')
    p.text(L - 500, W / 2 + 120, "møne", size=100, color=DIM)

    # Long walls end below the cut: thin outline. Gables (and bearing walls to the ridge) are cut.
    for b in blocks(cfg):
        x0, x1 = b["x0"], b["x1"]
        p.rect(x0 - cl, -cl, x1 + cl, W + cl, stroke=FURN, sw=6)
        for gx in (x0 - cl, x1 - t):
            p.rect(gx, c_lo, gx + t + cl, c_hi, fill=WALL, stroke="none", sw=0)
    for w in interior_walls(cfg):
        if w["bearing"] and w["axis"] == "y":
            h = w["t"] / 2
            p.rect(w["c"] - h, max(w["a"], c_lo), w["c"] + h, min(w["b"], c_hi), fill=WALL, stroke="none", sw=0)

    # Hems floor with free-height zones
    x0, x1, ya, yb = lf["x0"], lf["x1"], lf["ya"], lf["yb"]
    p.rect(x0, ya, x1, yb, fill="#f6eedd", stroke=LINE, sw=10)
    p.rect(x0, ya, x1, c_lo, fill="#e6e1d8", stroke="none", sw=0)
    p.rect(x0, c_hi, x1, yb, fill="#e6e1d8", stroke="none", sw=0)
    for h, (y_lo, y_hi) in sorted(lf["contours"].items()):
        for y in (y_lo, y_hi):
            p.line((x0, y), (x1, y), stroke=DIM, sw=6, extra='stroke-dasharray="40 40"')
        p.text(x0 + 140, y_lo + 110, f"{nb(h / 1000)} m", size=100, anchor="start", color=DIM)
        p.text(x0 + 140, y_hi - 110, f"{nb(h / 1000)} m", size=100, anchor="start", color=DIM)
    p.text((x0 + x1) / 2, (ya + c_lo) / 2, "under 1,0 m", size=100, color=DIM)
    p.text((x0 + x1) / 2, (c_hi + yb) / 2, "under 1,0 m", size=100, color=DIM)

    draw_joinery(p, model, "loft")

    # Ridge beam hanging down into the hems
    b0, b1, bh = lf["beam"]
    p.rect(x0, b0, x1, b1, stroke=LINE, sw=6, extra='stroke-dasharray="25 25"')

    # Stair opening with railing
    if lf.get("hole"):
        hx0, hx1, hy0, hy1 = lf["hole"]
        rt = lf["railing"][0]
        p.rect(hx0, hy0, hx1, hy1, fill="#fff", stroke=LINE, sw=8)
        st = model.stair
        if st:
            mx = (lambda x: 2 * st["xe"] - x) if st.get("direction") == "-x" else (lambda x: x)
            for k in range(1, st["n"]):
                fx = mx(st["xs"] + (k - 1) * st["g"])
                if hx0 < fx < hx1:
                    p.line((fx, hy0), (fx, hy1), stroke=FURN, sw=5)
        p.text((hx0 + hx1) / 2, (hy0 + hy1) / 2, "trapp ned", size=110, weight=600)
        for p_ in model.parts:
            if p_.name.startswith("Rekkverk trappeåpning"):
                bb = p_.solid.bounding_box()
                p.rect(bb.min.X, bb.min.Y, bb.max.X, bb.max.Y, fill=WALL_INT, stroke="none", sw=0)

    # Gable window(s) in the triangle
    bl = blocks(cfg)
    for o in cfg.get("openings", []):
        if o.get("level") != "gable":
            continue
        b = opening_block(cfg, o)
        local = (lambda u, n, b=b: (b["x0"] + n, u)) if o["wall"] == "left" else (lambda u, n, b=b: (b["x1"] - n, u))
        u0, u1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
        gap(p, local, u0, u1, -cl, t)
        window_symbol(p, local, u0, u1, -cl, t)
        X = local(0, -cl - 120)[0]
        p.text(X, (u0 + u1) / 2, o["name"].split(" mot")[0].lower(), size=100,
               anchor="end" if o["wall"] == "left" else "start", color=DIM)

    lx = (x0 + x1) / 2
    hi15 = lf["contours"].get(1500, (W / 2, W / 2))[1]
    ty_ = (hi15 + c_hi) / 2 + 150                        # in the band between 1,5 and 1,0 m (back side)
    p.text(lx, ty_ + 130, "Hems", size=230, weight=700)
    p.text(lx, ty_ - 160, f"{nb(i['loft_floor_m2'])} m² gulv · {nb(i['loft_usable_m2'])} m² over 1,0 m", size=140)
    p.text(lx, (b0 + b1) / 2 - 230 if not lf.get("hole") or lf["hole"][3] < b0 else lf["hole"][2] - 200,
           f"mønebjelke: fri høyde {nb(bh / 1000, 2)} m · maks {nb(i['loft_max_h'] / 1000, 2)} m",
           size=110, color=DIM)

    # Storage loft with ladder
    if model.storage_loft:
        sl = model.storage_loft
        p.rect(sl["x0"], sl["y0"], sl["x1"], sl["y1"], fill="#f6eedd", stroke=LINE, sw=10)
        p.text((sl["x0"] + sl["x1"]) / 2, (sl["y0"] + sl["y1"]) / 2 + 150, "Bodhems", size=190, weight=700)
        p.text((sl["x0"] + sl["x1"]) / 2, (sl["y0"] + sl["y1"]) / 2 - 100,
               f"{nb(i.get('storage_loft_m2', 0))} m² · maks {nb(i.get('storage_loft_max_h', 0) / 1000, 2)} m",
               size=120)
        ld = (cfg.get("storage_loft") or {}).get("ladder")
        if ld:
            lx0, lx1 = sorted(ld["x"])
            fy = ld["wall_face_y"]
            off = ld.get("offset", 150)
            ya_, yb_ = (fy - off - 70, fy - off) if ld.get("side", "-y") == "-y" else (fy + off, fy + off + 70)
            p.rect(lx0, ya_, lx1, yb_, stroke=LINE, sw=8)
            for k in range(1, 4):
                xx = lx0 + k * (lx1 - lx0) / 4
                p.line((xx, ya_), (xx, yb_), stroke=LINE, sw=5)
            p.text(lx1 + 100, (ya_ + yb_) / 2, "stige", size=100, anchor="start", color=DIM)

    # What lies below / is open (labels only)
    for r in model.rooms:
        rx0, ry0, rx1, ry1 = r["bounds"]
        cx, cy = (rx0 + rx1) / 2, (ry0 + ry1) / 2
        inside_loft = x0 - 10 <= cx <= x1 + 10
        in_storage = model.storage_loft and model.storage_loft["x0"] <= cx <= model.storage_loft["x1"] \
            and model.storage_loft["y0"] <= cy <= model.storage_loft["y1"]
        if inside_loft or in_storage:
            continue
        if model.sauna and r["name"] == cfg.get("sauna", {}).get("room"):
            note = f"himling massivtre {nb(model.sauna['height'] / 1000)} m"
        else:
            note = "åpent til taket"
        p.text(cx, cy + 100, r["name"], size=150, weight=600, color=DIM)
        p.text(cx, cy - 110, note, size=110, color=DIM)
    for a, b in passages(cfg):
        p.text((a + b) / 2, W / 2, "passasje (tak over)", size=130, rotate=-90, color=DIM)

    # Dimensions
    hdim(p, [x0, x1, *([model.storage_loft["x0"], model.storage_loft["x1"]] if model.storage_loft else [])],
         -cl - 650, -cl)
    hdim(p, [0, L], -cl - 1200, -cl)
    vdim(p, [ya, yb, *sorted({y for v in lf["contours"].values() for y in v})], L + cl + 1000, L + cl)
    vdim(p, [0, W], -cl - 650, -cl)

    # Title block
    ty = -cl - 2500
    p.text(0, ty, cfg["cabin"]["name"] + " – plantegning hems", size=300, weight=700, anchor="start")
    p.text(0, ty - 380, f"snitt ca. 1 m over hemsgulvet (+{nb(lf['level'] / 1000, 2)} m over bakken)   ·   "
           f"stiplede linjer = fri høyde til taket   ·   hems og bodhems teller ikke i BRA (fri høyde under 1,9 m)",
           size=150, anchor="start", color=DIM)
    sx, sy = L - 5000, ty - 150
    for k in range(5):
        p.rect(sx + k * 1000, sy, sx + (k + 1) * 1000, sy + 120, fill=LINE if k % 2 == 0 else "#fff", stroke=LINE, sw=8)
    for k in range(6):
        p.text(sx + k * 1000, sy + 300, f"{k}", size=140, color=DIM, halo=False)
    p.text(sx + 5000 + 150, sy + 60, "m", size=140, anchor="start", color=DIM, halo=False)

    path.write_text(p.svg())
    return path
