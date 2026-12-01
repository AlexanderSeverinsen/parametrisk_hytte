"""Sauna: lining or bare CLT, stove with safety distances, chimney, ventilation."""

from __future__ import annotations

import math

from .core import Part, _pipe, box, ext_t
from .layout import interior_walls


# ── Sauna: insulated lining, ceiling, stove, chimney, ventilation ────
def _sauna(m, z0, roof):
    """Insulated sauna box inside the CLT walls (Polhus: 45–70 mm mineral wool,
    ≥ 30 mm air gap to the outer wall), wood stove with safety distances from the
    datasheet, and a Schiedel-type insulated steel chimney."""
    sc = m.cfg.get("sauna")
    if not sc:
        return
    room = next(r for r in m.rooms if r["name"] == sc["room"])
    x0, y0, x1, y1 = room["bounds"]
    # Room bounds follow wall centrelines – move them to the actual wall faces
    for w in interior_walls(m.cfg):
        h = w["t"] / 2
        if w["axis"] == "x" and w["a"] <= (x0 + x1) / 2 <= w["b"]:
            y0 = y0 + h if abs(w["c"] - y0) < 1 else y0
            y1 = y1 - h if abs(w["c"] - y1) < 1 else y1
        if w["axis"] == "y" and w["a"] <= (y0 + y1) / 2 <= w["b"]:
            x0 = x0 + h if abs(w["c"] - x0) < 1 else x0
            x1 = x1 - h if abs(w["c"] - x1) < 1 else x1
    bare = sc.get("lining", "insulated") == "none"      # bare CLT walls, CLT slab as ceiling
    if bare:
        gap, lt = 0, 0
    else:
        gap, lt = sc["air_gap"], sc["air_gap"] + sc["insulation"] + sc["batten"] + sc["panel"]
    ix0, iy0, ix1, iy1 = x0 + lt, y0 + lt, x1 - lt, y1 - lt
    H = sc["ceiling_height"]
    ct = sc.get("ceiling_clt", 80) if bare else \
        sc["panel"] + sc["batten"] + sc["insulation"] + sc.get("ceiling_joist", 98)

    # Lining: one layer per wall (panel + batten + foil + insulation), standing off the CLT
    walls = [] if bare else [("venstre", box(lt - gap, y1 - y0 - 2 * gap, H, x0 + gap, y0 + gap, z0)),
             ("høyre", box(lt - gap, y1 - y0 - 2 * gap, H, ix1, y0 + gap, z0)),
             ("mot forrom", box(ix1 - ix0, lt - gap, H, ix0, y0 + gap, z0)),
             ("bak", box(ix1 - ix0, lt - gap, H, ix0, iy1, z0))]
    openings = [p for p in m.parts if p.layer in ("glass", "door")] + \
               [Part("proxy", "door", c) for c in m.door_cuts]
    for name, solid in walls:
        sb = solid.bounding_box()
        for p in openings:
            ob = p.solid.bounding_box()
            if ob.max.X < sb.min.X - lt or ob.min.X > sb.max.X + lt or ob.max.Y < sb.min.Y - lt \
                    or ob.min.Y > sb.max.Y + lt or ob.max.Z < sb.min.Z or ob.min.Z > sb.max.Z:
                continue
            thin_x = (ob.max.X - ob.min.X) < 60
            if thin_x:
                cut = box(lt * 3, ob.max.Y - ob.min.Y, ob.max.Z - ob.min.Z, ob.min.X - lt * 1.5, ob.min.Y, ob.min.Z)
            else:
                cut = box(ob.max.X - ob.min.X, lt * 3, ob.max.Z - ob.min.Z, ob.min.X, ob.min.Y - lt * 1.5, ob.min.Z)
            solid = solid - cut
        m.add(f"Innerkledning sauna {name}", "sauna_lining", solid)
    ceiling = box(x1 - x0 - 2 * gap, y1 - y0 - 2 * gap, ct, x0 + gap, y0 + gap, z0 + H)

    # Stove
    st = sc["stove"]
    cx, cy = st["center"]
    along_x = st.get("facing", "-x") in ("-x", "+x")
    sx, sy = (st["depth"], st["width"]) if along_x else (st["width"], st["depth"])
    s0x, s0y, s1x, s1y = cx - sx / 2, cy - sy / 2, cx + sx / 2, cy + sy / 2
    m.add(st["model"], "stove", box(sx, sy, st["height"], s0x, s0y, z0), kind="Badstuovn")

    vol = (ix1 - ix0) * (iy1 - iy0) * H / 1e9
    glass = sum((p.solid.bounding_box().max.Z - p.solid.bounding_box().min.Z) *
                max(p.solid.bounding_box().max.X - p.solid.bounding_box().min.X,
                    p.solid.bounding_box().max.Y - p.solid.bounding_box().min.Y) / 1e6
                for p in m.parts if p.layer == "glass"
                and x0 - 200 <= p.solid.bounding_box().center().X <= x1 + 200
                and y0 - 200 <= p.solid.bounding_box().center().Y <= y1 + 200)
    eff = vol * sc.get("massive_factor", 1.0) + glass * sc.get("glass_factor", 1.2)
    vmin, vmax = st["volume"]

    # Safety distances (datasheet): to the combustible lining, benches and ceiling
    face = st.get("facing", "-x")
    gaps = {"-x": s0x - ix0, "+x": ix1 - s1x, "-y": s0y - iy0, "+y": iy1 - s1y}
    back = {"-x": "+x", "+x": "-x", "-y": "+y", "+y": "-y"}[face]
    need = {d: st["side"] for d in gaps}
    need[face], need[back] = st["front"], st["back"]
    checks = [(f"Ovn → vegg ({d})", gaps[d], need[d]) for d in gaps]
    for f in m.cfg.get("furniture", []):
        if f["kind"] != "bench":
            continue
        (bx0, bx1), (by0, by1) = sorted(f["x"]), sorted(f["y"])
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        dx = max(bx0 - s1x, s0x - bx1, 0)
        dy = max(by0 - s1y, s0y - by1, 0)
        checks.append((f"Ovn → {f.get('name', 'benk').lower()}", math.hypot(dx, dy), st["side"]))
    checks.append(("Ovn → himling", H - st["height"], st["ceiling"]))
    checks.append(("Romhøyde", H, st["min_room_height"]))

    # Chimney: uninsulated connection pipe, then insulated from ≥ 400 mm below the ceiling
    ch = sc["chimney"]
    ri, ro = ch["inner"] / 2 + 2, ch["outer"] / 2
    z_stove = z0 + st["height"]
    z_tr = z0 + H - ch["transition_below_ceiling"]
    dist_wall = min(cx - ix0, ix1 - cx, cy - iy0, iy1 - cy) - ri
    checks.append(("Uisolert røykrør → vegg", dist_wall, ch["uninsulated_clearance"]))
    zu, tan, cos, half = roof["zu"], roof["tan"], roof["cos"], roof["half"]
    # Chimney height (TEK guidance / manufacturers): ≥ 0.8 m above the roof where it
    # goes through, and the outlet ≥ 3 m horizontally from the roof surface at outlet
    # height (i.e. higher than any roof within 3 m) – but never more than 0.8 m above the ridge.
    surf = lambda y: zu(y) + (roof["dv"] * cos + roof["cover_n"]) / cos
    up = cy - ro if cy > half else cy + ro                      # uphill edge of the chimney
    z_roof = surf(up)
    W_ = m.cfg["cabin"]["width"]
    y_lo = max(cy - ch["clear_horizontal"], -m.cfg["roof"]["eave_overhang"])
    y_hi = min(cy + ch["clear_horizontal"], W_ + m.cfg["roof"]["eave_overhang"])
    ridge = m.info["ridge_height"]
    near = ridge if y_lo <= half <= y_hi else max(surf(y_lo), surf(y_hi))
    z_top = min(max(z_roof + ch["min_above_roof"], near + ch.get("margin", 50)),
                ridge + ch["max_above_ridge"])
    rule = "over mønet (mønet er innenfor 3 m)" if y_lo <= half <= y_hi and z_top > z_roof + ch["min_above_roof"] \
        else "0,8 m over takflaten"
    checks.append(("Pipe fritt over tak", ch["max_free"] - (z_top - z_roof), 0))

    m.add("Røykrør (uisolert)", "chimney", _pipe((cx, cy, z_stove), (cx, cy, z_tr), ri), kind="Røykrør")
    m.add(f"{ch['system']} (isolert)", "chimney", _pipe((cx, cy, z_tr), (cx, cy, z_top - 80), ro), kind="Pipe")
    m.add("Pipehatt", "chimney", _pipe((cx, cy, z_top - 80), (cx, cy, z_top - 60), 125) +
          _pipe((cx, cy, z_top - 60), (cx, cy, z_top), ro * 0.6))
    # Holes with the safety gap through the sauna ceiling and the CLT roof
    hole = lambda z_a, z_b: _pipe((cx, cy, z_a), (cx, cy, z_b), ro + ch["insulated_clearance"])
    if bare:
        m.panel("Himling sauna", "Etasjeskille sauna", ct, x1 - x0, y1 - y0,
                ceiling - hole(z0 + H - 10, z0 + H + ct + 10), "clt_loft")
    else:
        m.add("Himling sauna", "sauna_lining", ceiling - hole(z0 + H - 10, z0 + H + ct + 10))
    for p in m.parts:
        if p.layer == "clt_roof":
            bb = p.solid.bounding_box()
            if bb.min.X - ro < cx < bb.max.X + ro and bb.min.Y - ro < cy < bb.max.Y + ro:
                p.solid = p.solid - hole(z_roof - 1500, z_roof + 200)

    # Ventilation: inlet low near the stove, outlet high on the opposite side (both to outside)
    vd = sc.get("vent_diameter", 100) / 2
    t_ext = ext_t(m.cfg)
    if face in ("-x", "+x"):
        wx_in = x1 + t_ext if back == "+x" else x0 - t_ext
        wx_out = x0 - t_ext if back == "+x" else x1 + t_ext
        m.add("Tilluft (lavt ved ovnen)", "sauna_vent", _pipe((ix1 if back == "+x" else ix0, cy, z0 + 300),
                                                            (wx_in, cy, z0 + 300), vd))
        yo = iy0 + (iy1 - iy0) * 0.75
        m.add("Avtrekk (høyt, motsatt side)", "sauna_vent", _pipe((ix0 if back == "+x" else ix1, yo, z0 + H - 200),
                                                                (wx_out, yo, z0 + H - 200), vd))

    # Insulated chimney length → elements (kit: 960 + 455 with cap; extensions 955 / 455)
    ins_len = z_top - z_tr
    kit = sum(ch["kit_insulated"])
    extra = max(0, ins_len - kit)
    n1000 = int(extra // ch["element_lengths"][0])
    rest = extra - n1000 * ch["element_lengths"][0]
    n500 = 0
    if rest > 0:
        if rest <= ch["element_lengths"][1]:
            n500 = 1
        else:
            n1000 += 1

    for label, value, limit in checks:
        if value < limit:
            m.warnings.append(f"Sauna: {label} er {value:.0f} mm – krav {limit:.0f} mm")
    if not vmin <= eff <= vmax:
        m.warnings.append(f"Sauna: effektivt volum {eff:.1f} m³ er utenfor ovnens område {vmin}–{vmax} m³")
    m.sauna = dict(inner=(ix1 - ix0, iy1 - iy0), height=H, volume=vol, glass_m2=glass, eff_volume=eff,
                   vrange=(vmin, vmax), checks=checks, stove=st["model"], lining=lt,
                   chimney=dict(system=ch["system"], uninsulated=z_tr - z_stove, insulated=ins_len,
                                above_roof=z_top - z_roof, top=z_top, above_ridge=z_top - ridge, rule=rule,
                                dist_ridge=abs(cy - half), ext_1000=n1000, ext_500=n500))
    if z_top - z_roof > ch.get("platform_limit", 1200):
        m.warnings.append(f"Pipa står {z_top - z_roof:.0f} mm over tak – over {ch['platform_limit']} mm "
                          "krever pipeplattform eller feieluke")
