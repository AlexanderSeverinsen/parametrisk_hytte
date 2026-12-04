"""Wood cook stove and CLT kitchen."""

from __future__ import annotations


from build123d import Align, Cylinder, Pos, Rot

from .core import _pipe, box, ext_t


# ── Wood cook stove in the living room (ESSE Lightheart) ─────────────
def _cookstove(m, W, z_floor, roof):
    """Wood cook stove (ESSE Bakeheart) placed in line with the kitchen counter, with
    fire walls (brannmur) after the general Norwegian rules (Byggforsk 552.135):
    ≥ 100 mm air to the fire wall, the fire wall reaching so that combustible
    surfaces stay ≥ 300 mm from the stove, floor plate ≥ 300 mm in front."""
    cs = m.cfg.get("cookstove")
    if not cs:
        return
    # Built in a local frame (front-left corner at the origin, front facing -y), then placed:
    # facing "-y" → `at` is the front-left corner; facing "-x" → `at` is the min corner of
    # the footprint (back against a wall at +x, e.g. a gable).
    facing = cs.get("facing", "-y")
    X0, Y0 = cs["at"]
    w, d, h = cs["size"]
    x0, y0 = 0, 0
    x1, y1 = x0 + w, y0 + d
    n_before = len(m.parts)
    zf = z_floor
    lay, met = "cookstove", "cookstove_hob"
    lh, tp = cs.get("leg_height", 230), cs.get("top_thickness", 40)
    zb, zt = zf + lh, zf + h - tp                      # body bottom / top
    # Legs (splayed cast legs, drawn as slim posts) and ash pan
    for lx in (x0 + 15, x1 - 55):
        for ly in (y0 + 15, y1 - 55):
            m.add("Bein", lay, box(40, 40, lh, lx, ly, zf))
    m.add("Askeskuff", lay, box(w - 120, d - 120, 40, x0 + 60, y0 + 40, zb - 40))
    m.add(cs["model"], lay, box(w, d, zt - zb, x0, y0, zb), kind="Vedkomfyr")
    m.add("Toppplate (støpejern)", lay, box(w + 24, d + 14, tp, x0 - 12, y0 - 12, zt))
    # Bolster lid over the hotplate (dome) with handle, flue collar behind it
    lcx, lcy = x0 + w / 2, y0 + d * 0.42
    m.add("Varmelokk", met, _pipe((lcx, lcy, zf + h), (lcx, lcy, zf + h + 35), 205) +
          _pipe((lcx, lcy, zf + h + 35), (lcx, lcy, zf + h + 70), 160) +
          _pipe((lcx, lcy, zf + h + 70), (lcx, lcy, zf + h + 85), 100))
    m.add("Lokkhåndtak", met, _pipe((lcx + 120, lcy - 120, zf + h + 75), (lcx + 230, lcy - 230, zf + h + 95), 10))
    # Doors: firebox with large glass (top), oven with thermometer (bottom); hinges left, handles right
    yd = y0 - 16
    fz0, fz1 = zb + 330, zt - 40
    m.add("Fyrdør", lay, box(w - 80, 16, fz1 - fz0, x0 + 40, yd, fz0))
    m.add("Fyrdør (glass)", "glass", box(w - 160, 4, fz1 - fz0 - 70, x0 + 80, yd - 2, fz0 + 35))
    oz0, oz1 = zb + 50, zb + 290
    m.add("Ovnsdør", lay, box(w - 80, 16, oz1 - oz0, x0 + 40, yd, oz0))
    m.add("Termometer", met, _pipe((x0 + w / 2, yd, oz1 - 60), (x0 + w / 2, yd - 8, oz1 - 60), 22))
    for zz in ((fz0 + fz1) / 2, (oz0 + oz1) / 2):
        m.add("Håndtak", met, _pipe((x1 - 30, yd, zz), (x1 - 30, yd - 25, zz), 8) +
              _pipe((x1 - 30, yd - 25, zz), (x1 + 5, yd - 25, zz - 20), 7))
    for zz in (fz0 + 25, fz1 - 45, oz0 + 25, oz1 - 45):
        m.add("Hengsel", met, box(30, 22, 25, x0 + 22, yd - 6, zz))
    m.add("Håndkleskinne", met, _pipe((x0 - 8, y0 - 35, zt - 12), (x1 + 8, y0 - 35, zt - 12), 9))
    # Floor plate (non-combustible) under the stove and in front
    fp = cs["floor_plate"]
    m.add("Gulvplate (ubrennbar)", "floor_plate",
          box(w + 2 * fp["side"], d + fp["front"] + fp.get("back", 0), 8, x0 - fp["side"], y0 - fp["front"], zf))
    # Place the stove parts in the world
    if facing == "-x":
        place = lambda sol: Pos(X0, Y0 + w, 0) * Rot(0, 0, -90) * sol
        x0, y0, x1, y1 = X0, Y0, X0 + d, Y0 + w
        fx, fy = X0 + d - cs.get("flue_from_back", 100), Y0 + w / 2
    else:
        place = lambda sol: Pos(X0, Y0, 0) * sol
        x0, y0, x1, y1 = X0, Y0, X0 + w, Y0 + d
        fx, fy = X0 + w / 2, y1 - cs.get("flue_from_back", 100)
    for p_ in m.parts[n_before:]:
        p_.solid = place(p_.solid)
    # Fire walls (brannmur)
    fws = []
    for fw in cs.get("firewalls", []):
        (a0, a1), (b0, b1) = sorted(fw["x"]), sorted(fw["y"])
        m.add(fw["name"], fw.get("layer", "firewall"), box(a1 - a0, b1 - b0, fw["height"], a0, b0, zf),
              kind=fw.get("kind", "Brannmur"))
        fws.append(dict(fw, x0=a0, x1=a1, y0=b0, y1=b1))

    # Checks (general Norwegian rules unless the stove's documentation says otherwise)
    rules = cs["rules"]
    checks = []
    t = ext_t(m.cfg)
    for fw in fws:
        gap = max(fw["x0"] - x1, x0 - fw["x1"], fw["y0"] - y1, y0 - fw["y1"], 0)
        checks.append((f"Komfyr → {fw['name'].lower()}", gap, rules["to_firewall"]))
        if fw["height"] < h + rules["to_combustible"]:
            m.warnings.append(f"{fw['name']}: {fw['height']} mm høy – skal gå minst {rules['to_combustible']} mm over komfyren")
    back = next((f for f in fws if f.get("covers") == "back"), None)
    if back:
        # each side: the back fire wall reaches 300 mm past the stove, or a side fire wall shields that side
        a, b_ = ("y0", "y1") if facing == "-x" else ("x0", "x1")
        s0, s1 = (y0, y1) if facing == "-x" else (x0, x1)
        left_ok = back[a] <= s0 - rules["to_combustible"] or any(
            f.get("covers") == "side" and f[b_] <= s0 + 1 for f in fws)
        right_ok = back[b_] >= s1 + rules["to_combustible"] or any(
            f.get("covers") == "side" and f[a] >= s1 - 1 for f in fws)
        if not (left_ok and right_ok):
            m.warnings.append(f"{back['name']}: må gå minst {rules['to_combustible']} mm forbi komfyren "
                              "(eller skjermes av brannmur på siden)")
    if not back:
        checks.append(("Komfyr → bakvegg (brennbar)", (W - t) - y1, rules["no_firewall"]))
    if facing != "-x":
        side_free = (m.cfg["cabin"]["length"] - t) - x1
        shielded = any(f.get("covers") == "side" and f["x0"] >= x1 - 1 for f in fws)   # side fire wall towards the gable
        if not shielded:
            checks.append(("Komfyr → gavlvegg (brennbar)", side_free, rules["to_combustible"]))
    else:
        checks.append(("Komfyr → frontvegg (brennbar)", y0 - t, rules["to_combustible"]))
    for label, v, lim in checks:
        if v < lim - 1:
            m.warnings.append(f"Vedkomfyr: {label} er {v:.0f} mm – krav {lim:.0f} mm")

    # Chimney: insulated from the stove top (combustible CLT wall above the fire wall)
    ch = cs["chimney"]
    ro = ch["outer"] / 2
    zu, cos, half = roof["zu"], roof["cos"], roof["half"]
    surf = lambda y: zu(y) + (roof["dv"] * cos + roof["cover_n"]) / cos
    up = fy - ro if fy > half else fy + ro
    z_roof = surf(up)
    z_top = z_roof + ch["min_above_roof"]
    if abs(fy - half) < ch["clear_horizontal"]:
        z_top = max(z_top, m.info["ridge_height"] + 50)
    m.add(f"{ch['system']} (isolert)", "chimney", _pipe((fx, fy, zf + h), (fx, fy, z_top - 80), ro), kind="Pipe")
    m.add("Pipehatt", "chimney", _pipe((fx, fy, z_top - 80), (fx, fy, z_top - 60), ro + 30) +
          _pipe((fx, fy, z_top - 60), (fx, fy, z_top), ro * 0.6))
    hole = _pipe((fx, fy, z_roof - 1500), (fx, fy, z_roof + 200), ro + ch["insulated_clearance"])
    for p in m.parts:
        if p.layer == "clt_roof":
            bb = p.solid.bounding_box()
            if bb.min.X - ro < fx < bb.max.X + ro and bb.min.Y - ro < fy < bb.max.Y + ro:
                p.solid = p.solid - hole
    back_gap = ((m.cfg["cabin"]["length"] - t) - (fx + ro)) if facing == "-x" else ((W - t) - (fy + ro))
    if back_gap < ch["insulated_clearance"]:
        m.warnings.append(f"Komfyrpipe {back_gap:.0f} mm fra veggen bak – krav {ch['insulated_clearance']} mm")
    m.cookstove = dict(model=cs["model"], checks=checks, pipe_len=z_top - (zf + h), above_roof=z_top - z_roof,
                       ridge_dist=abs(fy - half), x0=x0, y0=y0, x1=x1, y1=y1, firewalls=fws, facing=facing,
                       front_vs_counter=None)


# ── Kitchen in 60 mm CLT (carcass sides, worktop) with bought fronts ──
def _kitchen(m, z_floor):
    """Runs of base cabinets, wall cabinets and a tall unit. Carcass sides, bottoms
    and worktop in CLT (listed as Splitkon elements); fronts as bought panels."""
    kc = m.cfg.get("kitchen")
    if not kc:
        return
    t = kc.get("clt", 60)
    ft, gap = kc.get("front", 19), kc.get("front_gap", 3)
    plinth, setback = kc.get("plinth", 100), kc.get("plinth_setback", 50)
    m.kitchen = dict(runs=[], tall=[], wall=[], fixtures=kc.get("fixtures", []))

    def frame(run):
        """Local frame: u along the run, v out from the wall (depth), z up."""
        wall = run["wall"]
        (u0, u1), face = sorted(run["u"]), run["face"]
        sgn = 1 if wall in ("x0", "y0") else -1          # direction from the wall into the room
        def B(ua, ub, va, vb, za, zb):
            va, vb = face + sgn * va, face + sgn * vb
            if wall in ("x0", "x1"):                     # wall at constant x, run along y
                return box(abs(vb - va), ub - ua, zb - za, min(va, vb), ua, za)
            return box(ub - ua, abs(vb - va), zb - za, ua, min(va, vb), za)
        return u0, u1, B

    def modules(u0, u1, width):
        n = max(1, round((u1 - u0) / width))
        return [u0 + i * (u1 - u0) / n for i in range(n + 1)]

    inset = kc.get("fronts", "inset") == "inset"

    def carcass(name, run, z0, z1, depth, front_sets, top=False, bottom=True):
        """Sides at every module boundary, optional top/bottom. Fronts are either inset
        (flush with the CLT edges, so the 60 mm layered edges frame every door) or
        overlay (on the face, covering the edges). front_sets = openings (z0, z1)."""
        u0, u1, B = frame(run)
        edges = modules(u0, u1, run.get("module", 600))
        sides = []
        for i, u in enumerate(edges):
            ua = u if i == 0 else (u - t if i == len(edges) - 1 else u - t / 2)
            sides.append(ua)
            m.panel(f"{name} side {i+1}", "Kjøkken", t, depth, z1 - z0,
                    B(ua, ua + t, 0, depth, z0, z1), "clt_kitchen")
        if bottom:
            m.panel(f"{name} bunn", "Kjøkken", t, u1 - u0, depth, B(u0, u1, 0, depth, z0, z0 + t), "clt_kitchen")
        if top:
            m.panel(f"{name} topp", "Kjøkken", t, u1 - u0, depth, B(u0, u1, 0, depth, z1 - t, z1), "clt_kitchen")
        for fz0, fz1 in front_sets:                       # fronts per module (and per height band)
            for k, (a, b) in enumerate(zip(edges, edges[1:])):
                if inset:
                    a_, b_ = sides[k] + t, sides[k + 1]
                    m.add(f"{name} front", "kitchen_front", B(a_ + gap, b_ - gap, depth - ft, depth, fz0 + gap, fz1 - gap))
                else:
                    m.add(f"{name} front", "kitchen_front", B(a + gap, b - gap, depth, depth + ft, fz0 + gap, fz1 - gap))

    for run in kc.get("base", []):
        u0, u1, B = frame(run)
        d = run.get("depth", 600)
        zt = z_floor + kc["height"]
        m.add("Sokkel", "kitchen_front", B(u0, u1, d - setback - ft, d - setback, z_floor, z_floor + plinth))
        zb0, zb1 = z_floor + plinth, zt - t
        carcass(run["name"], run, zb0, zb1, d, [(zb0 + t, zb1) if inset else (zb0, zb1)])
        ov = kc.get("worktop_overhang", 20)
        m.panel(f"Benkeplate {run['name'].lower()}", "Kjøkken", t, run.get("worktop_u", [u0, u1])[1] - run.get("worktop_u", [u0, u1])[0],
                d + ov, B(*run.get("worktop_u", [u0, u1]), 0, d + ov, zt - t, zt), kc.get("worktop_layer", "clt_kitchen"))
        m.kitchen["runs"].append(dict(run, depth=d))
    for run in kc.get("tall", []):
        d = run.get("depth", 600)
        z1 = z_floor + kc["top_line"]
        z0 = z_floor + plinth
        splits = [z_floor + h for h in run.get("splits", [run.get("split", 1000)])]
        fr = run.get("fridge")
        vent = fr.get("vent", 60) if isinstance(fr, dict) else 0
        u0, u1, B = frame(run)
        if inset:                                         # fixed CLT shelves between the doors (top at each split)
            for zs in splits:
                m.panel(f"{run['name']} hylle", "Kjøkken", t, u1 - u0 - 2 * t, d - vent,
                        B(u0 + t, u1 - t, vent, d, zs - t, zs), "clt_kitchen")
            cuts = [(z0 + t, splits[0] - t)] + [(a, b - t) for a, b in zip(splits, splits[1:])] + [(splits[-1], z1 - t)]
        else:
            c = [z0] + splits + [z1]
            cuts = list(zip(c, c[1:]))
        carcass(run["name"], run, z0, z1, d, cuts, top=True)
        m.add("Sokkel", "kitchen_front", B(u0, u1, d - setback - ft, d - setback, z_floor, z_floor + plinth))
        if isinstance(fr, dict):
            _fridge(m, run, fr, B, u0, u1, d, t, z_floor, z1, ft + gap if inset else 0, inset,
                    ft=ft, setback=setback, splits=run.get("splits", [run.get("split", 1000)]))
        elif fr:                                          # old placeholder: [B, H, D] at the bottom
            fw, fh, fd = fr
            m.add("Kjøleskap (integrert)", "kitchen_appliance",
                  B(u0 + t + 5, u0 + t + 5 + fw, 20, 20 + fd, z_floor + plinth + t, z_floor + plinth + t + fh))
        m.kitchen["tall"].append(dict(run, depth=d))
    for run in kc.get("wall_cabinets", []):
        d = run.get("depth", 350)
        z0, z1 = z_floor + run["bottom"], z_floor + kc["top_line"]
        carcass(run["name"], run, z0, z1, d, [(z0 + t, z1 - t) if inset else (z0, z1)], top=True)
        m.kitchen["wall"].append(dict(run, depth=d))
    for f in kc.get("fixtures", []):
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        z = z_floor + kc["height"]
        if f["kind"] == "sink":
            m.add("Oppvaskkum (stål)", "kitchen_appliance", box(x1 - x0, y1 - y0, 6, x0, y0, z - 4))
        elif f["kind"] == "hob" and f.get("burners"):
            _gas_hob(m, f, x0, y0, x1, y1, z)
        elif f["kind"] == "hob":
            m.add("Gasskokeplate 2 bluss", "kitchen_appliance", box(x1 - x0, y1 - y0, 12, x0, y0, z))


def _gas_hob(m, f, x0, y0, x1, y1, z):
    """Built-in gas hob: cut-out in the worktop, body below, steel top plate on the worktop,
    burners (ring + dark cap, sized by output), cast-iron grates (one per half) and knobs at
    the front. `burners` = [[x, y, diameter, kW], …] relative to the hob's front-left corner."""
    name = f.get("name", "Gasskoketopp")
    cw, cd = f.get("cutout", [x1 - x0 - 24, y1 - y0 - 30])
    cx0, cy0 = (x0 + x1) / 2 - cw / 2, (y0 + y1) / 2 - cd / 2
    cut = box(cw, cd, 80, cx0, cy0, z - 70)
    for p in m.parts:                                  # milled cut-out in the worktop
        if p.name.startswith("Benkeplate"):
            bb = p.solid.bounding_box()
            if bb.min.X < cx0 + cw and bb.max.X > cx0 and bb.min.Y < cy0 + cd and bb.max.Y > cy0:
                p.solid = p.solid - cut
    body_h = f.get("height", 100) - 8
    m.add(f"{name} – underdel", "kitchen_appliance", box(cw - 10, cd - 10, body_h, cx0 + 5, cy0 + 5, z - body_h))
    m.add(f"{name} – topplate (stål)", "kitchen_appliance", box(x1 - x0, y1 - y0, 6, x0, y0, z), kind=f.get("model", ""))
    zt = z + 6
    for bx, by, d, kw in f["burners"]:
        cx, cy = x0 + bx, y0 + by
        m.add(f"{name} – brenner {kw} kW", "kitchen_appliance",
              Pos(cx, cy, zt) * Cylinder(d / 2, 14, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        m.add(f"{name} – brennerlokk", "hob_detail",
              Pos(cx, cy, zt + 14) * Cylinder(d * 0.36, 8, align=(Align.CENTER, Align.CENTER, Align.MIN)))
    # Cast-iron grates: one over each half, frame + bars through the burner centres
    g, gh, gz = 14, 12, zt + 26
    xm = (x0 + x1) / 2
    for gx0, gx1 in ((x0 + 12, xm - 3), (xm + 3, x1 - 12)):
        ya, yb = y0 + 40, y1 - 12
        bars = [box(gx1 - gx0, g, gh, gx0, ya, gz), box(gx1 - gx0, g, gh, gx0, yb - g, gz),
                box(g, yb - ya, gh, gx0, ya, gz), box(g, yb - ya, gh, gx1 - g, ya, gz)]
        for bx, by, d, kw in f["burners"]:
            cx, cy = x0 + bx, y0 + by
            if gx0 < cx < gx1:
                bars += [box(gx1 - gx0, g, gh, gx0, cy - g / 2, gz), box(g, yb - ya, gh, cx - g / 2, ya, gz)]
        grate = bars[0]
        for b_ in bars[1:]:
            grate = grate + b_
        m.add(f"{name} – støpejernsrist", "hob_detail", grate)
        for leg_x in (gx0, gx1 - g):                   # small feet down to the plate
            for leg_y in (ya, yb - g):
                m.add(f"{name} – ristfot", "hob_detail", box(g, g, gz - zt, leg_x, leg_y, zt))
    # Knobs along the front strip
    n = len(f["burners"])
    for i in range(n):
        kx = x0 + (i + 0.5) * (x1 - x0) / n
        m.add(f"{name} – bryter", "hob_detail",
              Pos(kx, y0 + 22, zt) * Cylinder(15, 22, align=(Align.CENTER, Align.CENTER, Align.MIN)))


def _fridge(m, run, fr, B, u0, u1, d, t, z_floor, z_top, recess=0, inset=False, ft=19, setback=50, splits=()):
    """Freestanding fridge standing on a shelf inside a tall cabinet, behind the
    cabinet door. Front flush with the carcass edge so its own door can swing open;
    the space behind is an open air duct (shelves stop short of the back), with
    vent grilles in the plinth and at the top of the cabinet."""
    fw, fh, fd = fr["size"]
    vent = fr.get("vent", 60)
    zb = z_floor + fr["bottom"]
    cu = (u0 + u1) / 2
    a, b = cu - fw / 2, cu + fw / 2
    if fw > u1 - u0 - 2 * t - 10:
        m.warnings.append(f"{fr['model']}: {fw} mm bredt – for bredt for {run['name'].lower()} "
                          f"({u1 - u0 - 2 * t:.0f} mm innvendig)")
    if fd + vent + recess > d:
        m.warnings.append(f"{fr['model']}: trenger {fd + vent + recess} mm dybde (inkl. luftspalte og innfelt dør), "
                          f"skapet er {d} mm")
    if not inset:                                    # overlay fronts: shelves under and over the fridge here
        for z in (zb - t, zb + fh + 10):
            m.panel(f"{run['name']} hylle", "Kjøkken", t, u1 - u0 - 2 * t, d - vent,
                    B(u0 + t, u1 - t, vent, d, z, z + t), "clt_kitchen")
    else:
        if fr["bottom"] not in splits:
            m.warnings.append(f"{fr['model']}: står ikke på en hylle – bottom ({fr['bottom']}) må være en av splits {list(splits)}")
        above = [h for h in splits if h > fr["bottom"]]
        if above and z_floor + above[0] - t < zb + fh + 5:
            m.warnings.append(f"{fr['model']}: hylla over kjøleskapet ligger for lavt – sett splits ≥ "
                              f"{fr['bottom'] + fh + 10 + t}")
    # Fridge: cabinet, door with a thin gap, recessed grip at the top of the door
    d_cab = d                                        # carcass depth (front edge of the sides)
    d = d - recess                                   # front stands just behind the inset cabinet door
    v0 = d - fd
    door = 52
    m.add(fr["model"], "fridge", B(a, b, v0, d - door, zb, zb + fh), kind="Kjøleskap")
    m.add(f"{fr['model']} (dør)", "fridge", B(a + 2, b - 2, d - door + 3, d, zb + 2, zb + fh - 40))
    m.add(f"{fr['model']} (håndtaksgrep)", "kitchen_appliance", B(a + 40, b - 40, d - 12, d - 2, zb + fh - 38, zb + fh - 8))
    m.add(f"{fr['model']} (topp)", "fridge", B(a, b, d - door + 3, d, zb + fh - 36, zb + fh))
    # Vent grilles: intake in the plinth, exhaust at the top of the cabinet front
    # on the face of the plinth board and of the top front (inset: flush with the carcass edge)
    plinth_face = d_cab - setback
    front_face = d_cab if inset else d_cab + ft
    m.add("Ventilasjonsrist (sokkel)", "door_hardware", B(a, b, plinth_face, plinth_face + 2, z_floor + 20, z_floor + 80))
    m.add("Ventilasjonsrist (topp)", "door_hardware", B(a, b, front_face, front_face + 2, z_top - 70, z_top - 20))
    m.kitchen["fridge"] = dict(model=fr["model"], bottom=fr["bottom"], top=fr["bottom"] + fh)
