"""Piers, glulam beams, CLT floor, open deck with stair and railing."""

from __future__ import annotations

import math
from build123d import Align, Cylinder, Pos

from .core import blocks, box, passages, spaced, split_equal, wall_out, yz_prism


def _foundation(m, L, W, fd):
    d, h, ins = fd["pier_diameter"], fd["pier_height"], fd["pier_inset"]
    nx, ny = fd["piers_x"], fd["piers_y"]
    xs = [ins + i * (L - 2 * ins) / max(nx - 1, 1) for i in range(nx)]
    ys = [ins + j * (W - 2 * ins) / max(ny - 1, 1) for j in range(ny)]
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            m.add(f"Pilar {i+1}-{j+1}", "foundation",
                  Pos(x, y, 0) * Cylinder(d / 2, h, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    m.info["piers"] = nx * ny
    return xs, ys


def _floor(m, L, W, z_pier, z_beam, ys, fl):
    # Glulam beams (dragere) along the length, one on each row of piers
    bb, bh = fl["beam"]
    for j, y in enumerate(ys):
        m.board("Gulv", f"Drager {j+1}", (bb, bh), L, box(L, bb, bh, 0, y - bb / 2, z_pier))

    # CLT floor elements per volume, spanning across the width (y), side by side along x
    t = fl["clt"]
    pw = min(fl.get("panel_width", 1e9), m.cfg["transport"]["max_width"])
    multi = len(blocks(m.cfg)) > 1
    for b in blocks(m.cfg):
        bw = b["x1"] - b["x0"]
        for i, (x, w) in enumerate(split_equal(bw, pw)):
            name = f"Gulvelement {b['name'].lower()} {i+1}" if multi else f"Gulvelement {i+1}"
            m.panel(name, "Gulv", t, W, w, box(w, W, t, b["x0"] + x, 0, z_beam), "clt_floor")
        m.area("Gulv (massivtre)", bw * W / 1e6)

    # Roofed passage: joists hung between the beams (top flush), deck boards on top –
    # a step below the indoor floors so water stays out
    pc = m.cfg.get("passage", {})
    jb, jh = pc.get("joist", [48, 198])
    deck = deck_thickness(m.cfg)
    for a, b in passages(m.cfg):
        for y0, y1 in zip(ys, ys[1:]):
            y0, y1 = y0 + bb / 2, y1 - bb / 2
            for x in spaced(a, b, pc.get("joist_spacing", 600), jb):
                m.board("Passasje", "Terrassebjelke", (jb, jh), y1 - y0, box(jb, y1 - y0, jh, x, y0, z_beam - jh))
        # joists run along y here, so passage boards (along x, ≤ 2,5 m) need no joints
        _deck_boards(m, "Terrassebord passasje", a, b, 0, W, z_beam,
                     [x + jb / 2 for x in spaced(a, b, pc.get("joist_spacing", 600), jb)])
        m.area("Terrassedekke", (b - a) * W / 1e6)
    m.info["deck_step"] = t - deck


def deck_thickness(cfg):
    """Deck board thickness: [deck_boards].board if given, else [passage].deck."""
    db = cfg.get("deck_boards")
    return db["board"][0] if db and "board" in db else cfg.get("passage", {}).get("deck", 28)


def _deck_boards(m, name, x0, x1, y0, y1, z, joists=()):
    """Individual deck boards running along x (across joists that run along y), with
    the gap from [deck_boards]. Rows longer than the board length are split with
    staggered joints, each joint centred on the nearest joist."""
    db = m.cfg.get("deck_boards", {})
    th, w = deck_thickness(m.cfg), db.get("board", [28, 220])[1]
    gap, max_len = db.get("gap", 5), db.get("max_length", 4800)
    joists = sorted(joists)
    k, y = 0, y0
    while y < y1 - 20:
        bw = min(w, y1 - y)
        cuts = [x0]
        target = x0 + (max_len / 2 if k % 2 else max_len)
        while x1 - cuts[-1] > max_len:
            near = [j for j in joists if cuts[-1] + 600 < j <= min(target, cuts[-1] + max_len)]
            c = near[-1] if near else cuts[-1] + max_len
            cuts.append(c)
            target = c + max_len
        cuts.append(x1)
        if len(cuts) > 2 and x1 - cuts[-2] < 1200:      # no stubby last board: move the last joint back
            lo, hi = cuts[-3] + 1200, x1 - 1200
            mid = (cuts[-3] + x1) / 2
            cand = [j for j in joists if lo <= j <= hi] or [mid]
            cuts[-2] = min(cand, key=lambda j: abs(j - mid))
        for a, b in zip(cuts, cuts[1:]):
            aa = a + (gap / 2 if a != x0 else 0)
            bb_ = b - (gap / 2 if b != x1 else 0)
            m.add(name, "deck", box(bb_ - aa, bw, th, aa, y, z), kind=db.get("product", "Terrassebord"))
        m.info["deck_boards_m2"] = m.info.get("deck_boards_m2", 0) + (x1 - x0) * bw / 1e6
        y += w + gap
        k += 1


def _open_deck(m, z_pier, z_beam, ys):
    """Open (unroofed) deck in front of the passage: an outer glulam beam on its own
    piers, joists hung between it and the cabin's front beam, boards level with the
    passage deck."""
    od = m.cfg.get("open_deck")
    if not od:
        return
    fl, pc = m.cfg["floor"], m.cfg.get("passage", {})
    bb, bh = od.get("beam", fl["beam"])
    jb, jh = pc.get("joist", [48, 198])
    deck = deck_thickness(m.cfg)
    L, wo = m.cfg["cabin"]["length"], wall_out(m.cfg)
    x0, x1 = (-wo, L + wo) if od["x"] == "full" else sorted(od["x"])
    depth, ins = od["depth"], od.get("pier_inset", 200)
    yb = -depth + ins                                # centreline of the outer beam
    m.board("Uteterrasse", "Drager", (bb, bh), x1 - x0, box(x1 - x0, bb, bh, x0, yb - bb / 2, z_pier))
    n = max(2, math.ceil((x1 - x0 - 2 * ins) / m.cfg["checks"].get("max_beam_span", 2400)) + 1)
    d, h = m.cfg["foundation"]["pier_diameter"], m.cfg["foundation"]["pier_height"]
    for i in range(n):
        x = x0 + ins + i * (x1 - x0 - 2 * ins) / (n - 1)
        m.add(f"Pilar uteterrasse {i+1}", "foundation",
              Pos(x, yb, 0) * Cylinder(d / 2, h, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    m.info["piers"] += n
    # Joists across, between the outer beam and the cabin's front beam (top flush with the beams)
    ya, yc = yb + bb / 2, ys[0] - bb / 2
    jx = []
    for x in spaced(x0, x1, pc.get("joist_spacing", 600), jb):
        m.board("Uteterrasse", "Terrassebjelke", (jb, jh), yc - ya, box(jb, yc - ya, jh, x, ya, z_beam - jh))
        jx.append(x + jb / 2)
    # Boards from the outer edge up to the cladding (10 mm gap)
    d_in = wo + 10
    _deck_boards(m, "Terrassebord uteterrasse", x0, x1, -depth, -d_in, z_beam, jx)
    m.area("Terrassedekke", (x1 - x0) * (depth - d_in) / 1e6)
    # In front of a passage there is no cladding – run the boards all the way in
    for a, b in passages(m.cfg):
        if x0 < a and b < x1:
            _deck_boards(m, "Terrassebord uteterrasse", a + wo, b - wo, -d_in, 0, z_beam, jx)
    z_top = z_beam + deck
    # Planned (levelled) terrain under and in front of the deck – not under the cabin
    raise_ = od.get("terrain_raise", 0)
    if raise_:
        reach = od.get("terrain_reach", 1500)
        m.add("Planert terreng (grus/pukk)", "terrain", box(x1 - x0 + 2 * reach, depth + reach, raise_,
                                                           x0 - reach, -depth - reach, 0))
    height = z_top - raise_
    m.info.update(open_deck_m2=(x1 - x0) * depth / 1e6, open_deck_height=height, open_deck_piers=n,
                  terrain_raise=raise_, railing_required=height > 500)
    m.open_deck = dict(x0=x0, x1=x1, y0=-depth, y1=-d_in, z=z_top)

    st = od.get("stair")
    gap = None
    if st:
        gap = _deck_stair(m, st, z_top, -depth, raise_)
    if od.get("railing"):
        _deck_railing(m, od["railing"], x0, x1, -depth, -d_in, z_top, gap)
    elif height > 500:
        m.warnings.append(f"Uteterrassen ligger {height:.0f} mm over planert terreng – over 0,5 m kreves rekkverk")


def _deck_stair(m, st, z_top, y_edge, z_ground=0):
    """Straight outdoor stair from the deck edge down to the (planned) ground, towards -y."""
    w = st["width"]
    cx = st["center"]
    sx0, sx1 = cx - w / 2, cx + w / 2
    n = math.ceil((z_top - z_ground) / st.get("max_rise", 180))
    r = (z_top - z_ground) / n
    g = st.get("going", 280)
    tt = st.get("tread", 36)
    sw, sh = st.get("stringer", [48, 198])
    run = (n - 1) * g
    # Stringers: from the deck edge down to the ground
    k = r / g
    pts = [(y_edge, z_top - 30), (y_edge, z_top - 30 - sh), (y_edge - run - g, 0), (y_edge - run - g + sh / k * 0.6, 0)]
    pts = [(y_edge, z_top - 30), (y_edge - run - g * 0.6, z_ground), (y_edge - run - g * 0.6 + sh * 1.6, z_ground),
           (y_edge, z_top - 30 - sh)]
    for name, x in (("venstre", sx0), ("høyre", sx1 - sw)):
        m.board("Uteterrasse", f"Trappevange {name}", (sw, sh), math.hypot(run + g, z_top), yz_prism(pts, x, sw), "railing")
    for i in range(1, n):
        ya = y_edge - i * g
        m.add(f"Trappetrinn ute {i}", "deck", box(w, g + 20, tt, sx0, ya - 20, z_top - i * r - tt))
    m.info.update(deck_stair_steps=n, deck_stair_rise=r, deck_stair_going=g, deck_stair_run=run + g)
    m.deck_stair = dict(x0=sx0, x1=sx1, y_edge=y_edge, n=n, g=g)
    return (sx0, sx1)


def railing_run(m, rc, a, b, along_x, fixed, z0, stats):
    """One straight segment of the slatted railing from a to b (along x or y); posts occupy
    fixed … fixed + post on the other axis."""
    pw = rc.get("post", 98)
    th, tw = rc.get("top_rail", [28, 145])
    bw, bh = rc.get("bottom_rail", [48, 98])
    sw = rc.get("slat", 48)
    H = rc.get("height", 1000)
    bottom_gap = rc.get("bottom_gap", 50)
    c_c = sw + rc.get("max_opening", 100) - 5       # slat spacing that keeps the opening under the limit
    length = b - a
    if length < 200:
        return
    n_posts = max(2, math.ceil(length / rc.get("post_spacing", 1500)) + 1)
    for i in range(n_posts):
        u = a + i * (length - pw) / (n_posts - 1)
        sol = box(pw, pw, H - th, u, fixed, z0) if along_x else box(pw, pw, H - th, fixed, u, z0)
        m.add("Rekkverksstolpe", "railing", sol)
        stats["posts"] += 1
    if along_x:
        m.add("Håndløper", "railing", box(length, tw, th, a, fixed + pw / 2 - tw / 2, z0 + H - th))
        m.add("Bunnsvill", "railing", box(length, bw, bh, a, fixed + pw / 2 - bw / 2, z0 + bottom_gap))
    else:
        m.add("Håndløper", "railing", box(tw, length, th, fixed + pw / 2 - tw / 2, a, z0 + H - th))
        m.add("Bunnsvill", "railing", box(bw, length, bh, fixed + pw / 2 - bw / 2, a, z0 + bottom_gap))
    stats["rail_m"] += length / 1000
    u = a + pw + (c_c - sw)
    z_s0, z_s1 = z0 + bottom_gap + bh, z0 + H - th
    while u + sw < b - pw:
        sol = box(sw, sw, z_s1 - z_s0, u, fixed + pw / 2 - sw / 2, z_s0) if along_x else \
            box(sw, sw, z_s1 - z_s0, fixed + pw / 2 - sw / 2, u, z_s0)
        m.add("Spile", "railing", sol)
        stats["slats"] += 1
        u += c_c


def _deck_railing(m, rc, x0, x1, y_out, y_in, z0, gap):
    """Clean slatted railing (posts, bottom rail, vertical slats, flat top rail) on the
    three open sides. TEK17: height ≥ 1.0 m, openings ≤ 100 mm."""
    pw = rc.get("post", 98)
    sw = rc.get("slat", 48)
    H = rc.get("height", 1000)
    gap_max = rc.get("max_opening", 100)
    c_c = sw + gap_max - 5
    stats = dict(posts=0, slats=0, rail_m=0.0)
    run = lambda a, b, along_x, fixed: railing_run(m, rc, a, b, along_x, fixed, z0, stats)

    # Front edge, with a gap for the stair
    if gap:
        run(x0, gap[0], True, y_out)
        run(gap[1], x1, True, y_out)
    else:
        run(x0, x1, True, y_out)
    # Both ends, from the front edge back to the wall
    run(y_out + pw, y_in, False, x0)
    run(y_out + pw, y_in, False, x1 - pw)
    stats.update(height=H, opening=c_c - sw)
    m.railing = stats
    if H < 1000:
        m.warnings.append(f"Rekkverket er {H} mm – TEK17 krever minst 1000 mm")
    if c_c - sw > gap_max:
        m.warnings.append(f"Åpning mellom spilene {c_c - sw:.0f} mm – maks {gap_max} mm")
