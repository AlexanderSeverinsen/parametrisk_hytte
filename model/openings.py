"""Windows (karm/ramme/glass), detailed doors, exterior linings and sills."""

from __future__ import annotations


from .core import blocks, box, ext_t, opening_block, wall_out, xz_prism, yz_prism
from .layout import interior_doors, interior_walls


def _window_unit(m, name, pl, u0, u1, v0, v1):
    """Window in a CLT opening [u0,u1]×[v0,v1]: karm, sash ring and glass from `[window]`.
    pl(du, dw, dv, u, w, v) places a box with w measured inwards from the CLT outer face.
    The karm sits `projection` mm out past the CLT, so the rest of the reveal is bare CLT
    inside (the CLT works as the interior lining); `joint` is left open all round."""
    ws = m.cfg["window"]
    j, d, out = ws.get("joint", 12), ws["frame_depth"], ws.get("projection", 0)
    fw, sw, sd, gt = ws["frame_width"], ws["sash_width"], ws["sash_depth"], ws["glass"]
    a0, a1, b0, b1 = u0 + j, u1 - j, v0 + j, v1 - j
    w0 = -out

    def ring(c0, c1, e0, e1, wa, depth, width):
        return pl(c1 - c0, depth, e1 - e0, c0, wa, e0) - \
            pl(c1 - c0 - 2 * width, depth + 2, e1 - e0 - 2 * width, c0 + width, wa - 1, e0 + width)

    m.add(f"{name} (karm)", "window_frame", ring(a0, a1, b0, b1, w0, d, fw), kind=ws.get("product", "Vindu"))
    c0, c1, e0, e1 = a0 + fw, a1 - fw, b0 + fw, b1 - fw
    ws0 = w0 + ws.get("sash_offset", 4)
    m.add(f"{name} (ramme)", "window_frame", ring(c0, c1, e0, e1, ws0, sd, sw))
    m.add(name, "glass", pl(c1 - c0 - 2 * sw + 20, gt, e1 - e0 - 2 * sw + 20, c0 + sw - 10, ws0 + (sd - gt) / 2, e0 + sw - 10))
    m.windows.append(dict(name=name, outer=(round(a1 - a0), round(b1 - b0)), hole=(round(u1 - u0), round(v1 - v0)),
                          reveal_inside=round(ext_t(m.cfg) - (d - out))))


# ── Detailed doors (karm, leaf, glass, grooves, handle, hinges) ──────
def _door_frame(m, W, o):
    """Local frame for a door opening: returns (prism(pts_uz, n0, n1), u0, u1, z0, depth).
    n = 0 at the wall face the door opens towards, increasing into the wall."""
    if "at" in o:                                         # interior door
        w = o["wall"]
        into = -1 if o.get("swing", "+").startswith("+") else 1
        face = w["c"] - into * w["t"] / 2
        plane = "xz" if w["axis"] == "x" else "yz"
        depth = w["t"] + o.get("reveal_extra", 0)
        u0, u1 = o["u0"], o["u1"]
    else:                                                 # exterior door, opens outwards
        b = opening_block(m.cfg, o)
        t = ext_t(m.cfg)
        wall = o["wall"]
        plane = "xz" if wall in ("front", "back") else "yz"
        face, into = {"front": (0, 1), "back": (W, -1), "left": (b["x0"], 1), "right": (b["x1"], -1)}[wall]
        depth = t
        u0, u1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2

    def prism(pts, n0, n1):
        start = face + n0 if into > 0 else face - n1
        if plane == "xz":
            return xz_prism(pts, start, n1 - n0)
        return yz_prism(pts, start, n1 - n0)
    return prism, u0, u1, depth


def _doors(m, W, z_floor):
    styles = m.cfg.get("door_styles", {})
    walls = interior_walls(m.cfg)
    ext = [dict(o) for o in m.cfg.get("openings", []) if o.get("style")]
    inn = [d for d in interior_doors(m.cfg, walls) if d.get("style") and d["wall"]]
    # Doors in the inner walls of corner outdoor rooms: exterior doors, opening out into the outdoor room
    inn += [dict(name=d["name"], style=d["style"], hinge=d["hinge"], height=d["height"], at=None, u0=d["u0"], u1=d["u1"],
                 swing="+" if d["out_side"] > 0 else "-",
                 wall=dict(axis=d["wall"], c=(d["n0"] + d["n1"]) / 2, t=d["n1"] - d["n0"]))
            for d in m.corner_doors if d.get("style")]
    rect = lambda a0, a1, za, zb: [(a0, za), (a1, za), (a1, zb), (a0, zb)]
    for o in ext + inn:
        st = styles[o["style"]]
        prism, u0, u1, depth = _door_frame(m, W, o)
        H = o.get("height", 2100)
        z0 = z_floor + o.get("sill", 0)
        g = st.get("frame_gap", 5)
        kw, kd = st["frame"]                              # karm profile [width, depth]
        a0, a1, zt = u0 + g, u1 - g, z0 + H - g           # karm outer
        nk0 = st.get("frame_offset", 0)
        lay = st.get("frame_layer", "door_frame")      # painted karm uses the door colour
        # Karm: two posts + head (+ low threshold on exterior doors)
        for pts in (rect(a0, a0 + kw, z0, zt), rect(a1 - kw, a1, z0, zt), rect(a0, a1, zt - kw, zt)):
            m.add(f"Karm {o['name']}", lay, prism(pts, nk0, nk0 + kd), kind="Karm")
        zl0 = z0
        if st.get("threshold"):
            th = st["threshold"]
            m.add(f"Terskel {o['name']}", "door_hardware", prism(rect(a0 + kw, a1 - kw, z0, z0 + th), nk0, nk0 + kd))
            zl0 = z0 + th
        # Lining (foring) for the rest of the reveal behind the karm
        if depth - nk0 - kd > 5:
            for pts in (rect(a0, a0 + kw * 0.5, z0, zt), rect(a1 - kw * 0.5, a1, z0, zt), rect(a0, a1, zt - kw * 0.5, zt)):
                m.add(f"Foring {o['name']}", lay, prism(pts, nk0 + kd, depth))
        # Leaf
        lg = st.get("leaf_gap", 3)
        la0, la1, lz0, lz1 = a0 + kw - st.get("rebate", 12), a1 - kw + st.get("rebate", 12), zl0 + lg, zt - kw + st.get("rebate", 12)
        lt = st["leaf"]
        ln0 = nk0 + st.get("leaf_offset", 2)
        lw, lh = la1 - la0, lz1 - lz0
        hinge_lo = o.get("hinge", "start") == "start"      # hinges at the low-u side
        ux = la1 - 90 if hinge_lo else la0 + 90           # handle position along u
        if st["type"] == "glass":
            m.add(f"{o['name']} (glass)", "glass_smoke", prism(rect(la0, la1, lz0, lz1), ln0, ln0 + lt), kind=st["model"])
        else:
            leaf = prism(rect(la0, la1, lz0, lz1), ln0, ln0 + lt)
            cu = (la0 + la1) / 2
            # Diamond window
            dg = st.get("diamond", 0.52) * lw / 2
            dz = lz1 - st.get("diamond_top", 0.23) * lh
            diamond = lambda r: [(cu, dz - r), (cu + r, dz), (cu, dz + r), (cu - r, dz)]
            fr = st.get("diamond_frame", 28)
            leaf = leaf - prism(diamond(dg), ln0 - 1, ln0 + lt + 1)
            # Chevron grooves (inverted V from a centre groove) on the outer face
            gd, gw, sp = st.get("groove", [3, 8, 150])
            cuts = [prism(rect(cu - gw / 2, cu + gw / 2, lz0, lz1), ln0 - 1, ln0 + gd)]
            zz = lz1 + lw
            while zz > lz0 - lw:
                for side in (-1, 1):
                    xe = cu + side * lw / 2
                    pts = [(cu, zz), (cu, zz + gw * 1.41), (xe, zz - lw / 2 + gw * 1.41), (xe, zz - lw / 2)]
                    cuts.append(prism(pts, ln0 - 1, ln0 + gd))
                zz -= sp
            body = prism(rect(la0, la1, lz0, lz1), ln0 - 2, ln0 + gd + 1)
            keep_out = prism(diamond(dg + fr + 10), ln0 - 3, ln0 + gd + 2)
            for c in cuts:
                c2 = c & body
                if c2.volume < 1:
                    continue                              # groove entirely outside the leaf
                c2 = c2 - keep_out
                if c2.volume >= 1:
                    leaf = leaf - c2
            m.add(f"{o['name']} (dørblad)", "door", leaf, kind=st["model"])
            ring = prism(diamond(dg + fr), ln0 - 6, ln0 + lt + 6) - prism(diamond(dg), ln0 - 7, ln0 + lt + 7)
            m.add(f"{o['name']} (glassramme)", "door", ring)
            m.add(f"{o['name']} (glass)", "glass", prism(diamond(dg), ln0 + lt / 2 - 12, ln0 + lt / 2 + 12))
            m.add(f"Sylinder {o['name']}", "door_hardware",
                  prism(rect(ux - 14, ux + 14, z0 + 1150, z0 + 1210), ln0 - 8, ln0))
        # Handle (both faces) and hinges (on the face the door opens towards)
        zh = z0 + st.get("handle_height", 1000)
        if st.get("handle") == "knob":
            for n0, n1 in ((ln0 - 45, ln0), (ln0 + lt, ln0 + lt + 45)):
                m.add(f"Håndtak {o['name']}", "door_hardware", prism(rect(ux - 30, ux + 30, zh - 30, zh + 30), n0, n1))
        else:
            for n0, n1, sgn in ((ln0 - 55, ln0 - 45, -1), (ln0 + lt + 45, ln0 + lt + 55, 1)):
                hu0, hu1 = (ux - 150, ux + 20) if hinge_lo else (ux - 20, ux + 150)
                m.add(f"Håndtak {o['name']}", "door_hardware", prism(rect(hu0, hu1, zh - 10, zh + 10), n0, n1))
                m.add(f"Håndtak {o['name']}", "door_hardware",
                      prism(rect(ux - 10, ux + 10, zh - 10, zh + 10), min(n0, ln0 if sgn < 0 else ln0 + lt), max(n1, ln0 if sgn < 0 else ln0 + lt)))
        hu = la0 - 6 if hinge_lo else la1 - 14
        for zz in st.get("hinges", [250, 1800]):
            zz = lz0 + zz if zz > 0 else lz1 + zz
            m.add(f"Hengsel {o['name']}", "door_hardware", prism(rect(hu, hu + 20, zz, zz + 100), ln0 - 8, ln0 + 4))


# ── Window/door linings and sills (foringer og vannbrett) ────────────
def _window_trim(m, W, z_floor):
    """Exterior linings in the reveal from the CLT out to the cladding face, and a
    sloping sill flashing with drip edge under each window. Simple first version."""
    wt = m.cfg.get("window_trim")
    if not wt or not m.cfg.get("cladding"):
        return
    wo = wall_out(m.cfg)
    ft = wt.get("lining", 24)
    proj, over, st = wt.get("sill_projection", 35), wt.get("sill_overhang", 25), wt.get("sill_thickness", 3)
    n_lin, n_sill, lin_m = 0, 0, 0.0
    for o in m.cfg.get("openings", []):
        b = opening_block(m.cfg, o)
        if b is None:
            continue
        wall = o["wall"]
        bl_ = blocks(m.cfg)
        on_passage = (wall == "left" and b["name"] != bl_[0]["name"]) or \
                     (wall == "right" and b["name"] != bl_[-1]["name"])
        if on_passage and m.cfg["cladding"].get("skip_passage"):
            continue
        u0, u1 = o["center"] - o["width"] / 2, o["center"] + o["width"] / 2
        z0 = z_floor + o["sill"] + (m.cfg["cabin"]["wall_height"] if o.get("level") == "gable" else 0)
        z1 = z0 + o["height"]

        def place(n0, n1, a0, a1, za, zb, wall=wall, b=b):
            """n = distance out from the CLT face, a = along the wall."""
            if wall == "front":
                return box(a1 - a0, n1 - n0, zb - za, a0, -n1, za)
            if wall == "back":
                return box(a1 - a0, n1 - n0, zb - za, a0, W + n0, za)
            if wall == "left":
                return box(n1 - n0, a1 - a0, zb - za, b["x0"] - n1, a0, za)
            return box(n1 - n0, a1 - a0, zb - za, b["x1"] + n0, a0, za)

        zl = z0 if o["kind"] == "door" else z0 + st
        n0 = m.cfg.get("window", {}).get("projection", 0) if o["kind"] == "window" else 0
        m.add(f"Foring {o['name']}", "window_trim", place(n0, wo, u0, u0 + ft, zl, z1))
        m.add(f"Foring {o['name']}", "window_trim", place(n0, wo, u1 - ft, u1, zl, z1))
        m.add(f"Foring {o['name']}", "window_trim", place(n0, wo, u0, u1, z1 - ft, z1))
        n_lin += 3
        lin_m += (2 * (z1 - zl) + (u1 - u0)) / 1000
        if o["kind"] == "window":
            m.add(f"Vannbrett {o['name']}", "window_sill",
                  place(0, wo + proj, u0 - over, u1 + over, z0, z0 + st))
            m.add(f"Vannbrett {o['name']} (dryppkant)", "window_sill",
                  place(wo + proj - st, wo + proj, u0 - over, u1 + over, z0 - 20, z0))
            n_sill += 1
    m.trim = dict(linings=n_lin, lining_m=lin_m, sills=n_sill)
