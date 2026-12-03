"""Ventilated exterior cladding and wall-mounted solar panels."""

from __future__ import annotations


from .core import blocks, box, opening_block, spaced, wall_label, wall_out, yz_prism


# ── Exterior cladding ───────────────────────────────────────────────
def _cladding(m, W, z_beam, z_floor, roof):
    """Ventilated vertical board cladding outside the CLT walls (supplier's guide):
    membrane → vertical counter battens (air gap) → horizontal battens c/c 600 →
    vertical boards. 300 mm+ to the ground; ≥ 7 mm to flashings; follows the roof
    underside at the top (gables up to the roof)."""
    cc = m.cfg.get("cladding")
    if not cc:
        return
    zu, tan = roof["zu"], roof["tan"]
    zw = roof["zw"]
    mem = cc.get("membrane", 1)
    ins = cc.get("insulation", 0)
    cw, ch = cc["counter_batten"]        # [width, thickness]
    bh, bt = cc["batten"]                # [height, thickness]
    tb, wb = cc["board"]                 # [thickness, width]
    cover = cc.get("board_cover", wb)
    n_ins, n_mem, n_cb, n_b, n_bd = ins, ins + mem, ins + mem + ch, ins + mem + ch + bt, ins + mem + ch + bt + tb
    wo = n_bd
    deck_top = z_beam + m.cfg.get("passage", {}).get("deck", 28)
    bl = blocks(m.cfg)
    stats = dict(boards=0, area=0.0, counter_m=0.0, battens_m=0.0, membrane_m2=0.0, screws=0, max_board=0)

    def wall_openings(b, wall):
        out = []
        for o in m.cfg.get("openings", []):
            if o["wall"] == wall and (opening_block(m.cfg, o) or {}).get("name") == b["name"]:
                z0 = z_floor + o["sill"] + (m.cfg["cabin"]["wall_height"] if o.get("level") == "gable" else 0)
                out.append((o["center"] - o["width"] / 2, o["center"] + o["width"] / 2, z0, z0 + o["height"]))
        return out

    for b in bl:
        passage_left = b["name"] != bl[0]["name"]
        passage_right = b["name"] != bl[-1]["name"]
        for wall in ("front", "back", "left", "right"):
            long_wall = wall in ("front", "back")
            on_passage = (wall == "left" and passage_left) or (wall == "right" and passage_right)
            if on_passage and cc.get("skip_passage"):
                continue                                 # bare CLT in the passage (sheltered)
            on_deck = wall == "front" and bool(m.cfg.get("open_deck", {}).get("x") == "full")
            zb = deck_top + cc.get("deck_gap", 25) if (on_passage or on_deck) else z_beam - cc.get("below_floor", 50)
            ops = wall_openings(b, wall)
            if long_wall:
                skip = cc.get("skip_passage")
                ua = b["x0"] - (0 if (skip and passage_left) else wo)
                ub = b["x1"] + (0 if (skip and passage_right) else wo)
                y_face, out = (0, -1) if wall == "front" else (W, 1)
                top = lambda u, n=None: zw - wo * tan - 10           # under the eave
                def solid(u0, u1, n0, n1, z0, z1, y_face=y_face, out=out):
                    y = y_face - n1 if out < 0 else y_face + n0
                    return box(u1 - u0, n1 - n0, z1 - z0, u0, y, z0)
                def strip(u0, u1, n0, n1, z0, top=top, solid=solid):
                    return solid(u0, u1, n0, n1, z0, top(u0))
            else:
                ua, ub = 0, W
                x_face, out = (b["x0"], -1) if wall == "left" else (b["x1"], 1)
                top = lambda u: zu(min(max(u, 0), W)) - 10
                def strip(u0, u1, n0, n1, z0, top=top, x_face=x_face, out=out):
                    pts = [(u0, z0), (u1, z0), (u1, top(u1))]
                    if u0 < W / 2 < u1:
                        pts.append((W / 2, top(W / 2)))
                    pts.append((u0, top(u0)))
                    x = x_face - n1 if out < 0 else x_face + n0
                    return yz_prism(pts, x, n1 - n0)
                def solid(u0, u1, n0, n1, z0, z1, x_face=x_face, out=out):
                    x = x_face - n1 if out < 0 else x_face + n0
                    return box(n1 - n0, u1 - u0, z1 - z0, x, u0, z0)

            def cut(sh, u0, u1, n0, n1):
                for (a, c, z0, z1) in ops:
                    if c > u0 and a < u1:
                        sh = sh - solid(max(a, u0) - 1, min(c, u1) + 1, n0 - 1, n1 + 1, z0, z1)
                return sh

            label = wall_label(m.cfg, b, wall).lower()
            # Solar panels set flush in the cladding: cut boards and horizontal battens there
            sol = m.cfg.get("solar")
            if sol and sol["wall"] == wall and sol["block"] == b["name"]:
                pw_, ph_ = sol["panel"][:2]
                u0 = sol["start"]
                u1 = u0 + sol["count"] * pw_ + (sol["count"] - 1) * sol.get("gap", 20)
                fr = sol.get("frame", 30)
                ops = ops + [(u0 - fr, u1 + fr, sol["bottom"] - fr, sol["bottom"] + ph_ + fr)]
                stats["solar_cut"] = (u1 - u0 + 2 * fr) * (ph_ + 2 * fr) / 1e6
            # Membrane (vindsperre)
            m.add(f"Vindsperre {label}", "wall_membrane", cut(strip(ua, ub, n_ins, n_mem, zb), ua, ub, n_ins, n_mem))
            # Vertical counter battens: the ventilation gap
            for u in spaced(ua, ub, cc.get("counter_batten_spacing", 600), cw):
                m.add("Sløyfe", "wall_battens", cut(strip(u, u + cw, n_mem, n_cb, zb), u, u + cw, n_mem, n_cb))
                stats["counter_m"] += (top(u) - zb) / 1000
            # Horizontal battens (spikerslag) c/c 600
            z_hi = top(ua) if long_wall else zu(W / 2) - 10
            z = zb + 30
            while z + bh < z_hi - 30:
                if long_wall:
                    a, c = ua, ub
                else:
                    ya = max(0, (z + bh + 20 - zw) / tan)       # where the roof comes down to this batten
                    a, c = ya, W - ya
                if c - a > 100:
                    segs, cur = [], a
                    for (o0, o1, z0, z1) in sorted(ops):
                        if z1 > z and z0 < z + bh and o1 > cur and o0 < c:
                            segs.append((cur, max(cur, o0))); cur = o1
                    segs.append((cur, c))
                    for s0, s1 in segs:
                        if s1 - s0 > 50:
                            m.add("Lekt", "wall_battens", solid(s0, s1, n_cb, n_b, z, z + bh))
                            stats["battens_m"] += (s1 - s0) / 1000
                z += cc.get("batten_spacing", 600)
            rows = max(1, int((z_hi - zb) // cc.get("batten_spacing", 600)))
            # Vertical boards
            u = ua
            while u < ub - 1:
                w = min(cover, ub - u)
                if w - cc.get("board_gap", 3) < 20:      # no sliver at the end
                    break
                board = cut(strip(u, u + w - cc.get("board_gap", 3), n_b, n_bd, zb), u, u + w, n_b, n_bd)
                m.add("Kledningsbord", "cladding", board, kind="Kledning", size=f"{tb}x{wb}")
                hgt = max(top(u), top(u + w)) - zb
                stats["boards"] += 1
                stats["max_board"] = max(stats["max_board"], hgt)
                stats["screws"] += 2 * rows
                u += cover
            # Net area
            if long_wall:
                gross = (ub - ua) * (top(ua) - zb)
            else:
                gross = W * (zw - 10 - zb) + W * (zu(W / 2) - zw) / 2
            net = gross - sum((c - a) * (z1 - z0) for a, c, z0, z1 in ops)
            stats["area"] += net / 1e6
            stats["membrane_m2"] += gross / 1e6

    # Corner boards: an L of two boards at every outside corner, covering the end of the
    # build-up (membrane, battens, boards). The leg on the long wall overlaps the gable leg.
    ct, cw_ = cc.get("corner_board", [24, 148])
    tan_ = tan
    n_corner, corner_m = 0, 0.0
    deck_full = m.cfg.get("open_deck", {}).get("x") == "full"
    for b in bl:
        passage_left = b["name"] != bl[0]["name"]
        passage_right = b["name"] != bl[-1]["name"]
        top = zw - wo * tan_ - 10                    # under the eave soffit
        for side_x, x_face, sx in (("left", b["x0"], -1), ("right", b["x1"], 1)):
            on_passage = passage_left if side_x == "left" else passage_right
            for side_y, y_face, sy in (("front", 0, -1), ("back", W, 1)):
                z_long = deck_top + cc.get("deck_gap", 25) if (side_y == "front" and deck_full) \
                    else z_beam - cc.get("below_floor", 50)
                if on_passage and cc.get("skip_passage"):
                    # Black flashing closing the end of the build-up, flush with the CLT gable face,
                    # with short legs onto the cladding face and onto the bare CLT
                    ft_, leg = cc.get("flashing", [2, 30])
                    ex0 = x_face if sx > 0 else x_face - ft_
                    ey0 = min(y_face + sy * (wo + ft_), y_face - sy * leg)
                    m.add("Endebeslag mot passasje", "cladding_flashing",
                          box(ft_, wo + ft_ + leg, top - z_long, ex0, ey0, z_long), kind="Beslag")
                    lx = min(x_face, x_face - sx * leg)
                    ly = y_face + sy * wo if sy > 0 else y_face - wo - ft_
                    m.add("Endebeslag mot passasje", "cladding_flashing",
                          box(leg, ft_, top - z_long, lx, ly, z_long), kind="Beslag")
                    stats["flashing_m"] = stats.get("flashing_m", 0) + (top - z_long) / 1000
                    continue
                z_gable = deck_top + cc.get("deck_gap", 25) if on_passage else z_beam - cc.get("below_floor", 50)
                # Long-wall leg: lies on the long wall cladding, its end flush with the gable leg's face
                xo = x_face + sx * (wo + ct)                 # outer face of the gable leg
                lx0 = min(xo, xo - sx * cw_)
                ly0 = y_face + sy * wo if sy > 0 else y_face - wo - ct
                m.add("Hjørnebord", "cladding", box(cw_, ct, top - z_long, lx0, ly0, z_long), kind="Hjørnebord")
                # Gable leg: lies on the gable cladding, tucked behind the long-wall leg
                gx0 = x_face + sx * wo if sx > 0 else x_face - wo - ct
                g_in = y_face + sy * (wo - (cw_ - ct))       # inner edge, reaching onto the gable boards
                gy0 = min(y_face + sy * wo, g_in)
                m.add("Hjørnebord", "cladding", box(ct, cw_ - ct, top - z_gable, gx0, gy0, z_gable), kind="Hjørnebord")
                n_corner += 2
                corner_m += (2 * top - z_long - z_gable) / 1000
    stats.update(corner_boards=n_corner, corner_m=corner_m)

    if stats["max_board"] > cc.get("board_length", 1e9):
        m.warnings.append(f"Kledningsbord må skjøtes: opptil {stats['max_board']:.0f} mm, lagerlengde {cc['board_length']} mm")
    m.cladding = stats


# ── Solar panels on a wall + equipment in the technical room ─────────
def _solar(m, W, z_floor):
    sol = m.cfg.get("solar")
    if not sol:
        return
    b = next(bk for bk in blocks(m.cfg) if bk["name"] == sol["block"])
    wo = wall_out(m.cfg)
    cc = m.cfg.get("cladding", {})
    n_cb = cc.get("insulation", 0) + cc.get("membrane", 1) + cc.get("counter_batten", [48, 30])[1]
    pw, ph, pt = sol["panel"]
    gap = sol.get("gap", 20)
    z0 = sol["bottom"]
    wall = sol["wall"]
    if wall not in ("left", "right"):
        raise ValueError("solar: bare gavlvegger støttes foreløpig")
    out = -1 if wall == "left" else 1
    x_face = b["x0"] if wall == "left" else b["x1"]

    def slab(n0, n1, u0, u1, za, zb):
        x = x_face - n1 if out < 0 else x_face + n0
        return box(n1 - n0, u1 - u0, zb - za, x, u0, za)

    u = sol["start"]
    for i in range(sol["count"]):
        m.add(f"Solcellepanel {i+1}", "solar", slab(wo - pt, wo, u, u + pw, z0, z0 + ph),
              kind="Solcellepanel", size=f"{ph}x{pw}", watt=sol["watt"])
        for r in (0.25, 0.75):                       # vertical rails on the counter battens
            ur = u + pw * r - 20
            m.add("Montasjeskinne", "solar_mount", slab(n_cb, wo - pt, ur, ur + 40, z0 - 30, z0 + ph + 30))
        u += pw + gap
    u_end = u - gap
    fr = sol.get("frame", 30)
    if sol.get("backing"):                           # non-combustible board behind the field (fire, wooden facade)
        n_mem = cc.get("insulation", 0) + cc.get("membrane", 1)
        m.add("Ubrennbar plate bak solcellefeltet (fibersement)", "firewall",
              slab(n_mem, n_mem + sol["backing"], sol["start"] - fr, u_end + fr, z0 - fr, z0 + ph + fr))
    # Flashing over the field, sloping out
    m.add("Beslag over solcellefelt", "solar_mount",
          slab(n_cb, wo + 30, sol["start"] - fr, u_end + fr, z0 + ph + fr, z0 + ph + fr + 3))
    kwp = sol["count"] * sol["watt"] / 1000
    m.info.update(solar_kwp=kwp, solar_panels=sol["count"])

    # Equipment in the technical room
    for e in sol.get("equipment", []):
        x0, x1 = sorted(e["x"]); y0, y1 = sorted(e["y"])
        m.add(e["name"], "solar_equipment", box(x1 - x0, y1 - y0, e["height"], x0, y0, z_floor + e.get("z", 0)))
    if sol.get("max_pv") and kwp * 1000 > sol["max_pv"]:
        m.warnings.append(f"Solceller {kwp * 1000:.0f} W er mer enn anlegget tåler ({sol['max_pv']} W)")
