"""Wood cook stove and CLT kitchen."""

from __future__ import annotations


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
    x0, y0 = cs["at"]                                  # front-left corner (front faces -y)
    w, d, h = cs["size"]
    x1, y1 = x0 + w, y0 + d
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
    # Fire walls (brannmur)
    fws = []
    for fw in cs.get("firewalls", []):
        (a0, a1), (b0, b1) = sorted(fw["x"]), sorted(fw["y"])
        m.add(fw["name"], "firewall", box(a1 - a0, b1 - b0, fw["height"], a0, b0, zf), kind="Brannmur")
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
        left_ok = back["x0"] <= x0 - rules["to_combustible"] or any(
            f.get("covers") == "side" and f["x1"] <= x0 + 1 for f in fws)
        right_ok = back["x1"] >= x1 + rules["to_combustible"] or any(
            f.get("covers") == "side" and f["x0"] >= x1 - 1 for f in fws)
        if not (left_ok and right_ok):
            m.warnings.append(f"{back['name']}: må gå minst {rules['to_combustible']} mm forbi komfyren "
                              "(eller skjermes av brannmur på siden)")
    if not back:
        checks.append(("Komfyr → bakvegg (brennbar)", (W - t) - y1, rules["no_firewall"]))
    side_free = (m.cfg["cabin"]["length"] - t) - x1
    checks.append(("Komfyr → gavlvegg (brennbar)", side_free, rules["to_combustible"]))
    for label, v, lim in checks:
        if v < lim - 1:
            m.warnings.append(f"Vedkomfyr: {label} er {v:.0f} mm – krav {lim:.0f} mm")

    # Chimney: insulated from the stove top (combustible CLT wall above the fire wall)
    ch = cs["chimney"]
    fx, fy = x0 + w / 2, y1 - cs.get("flue_from_back", 100)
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
    back_gap = (W - t) - (fy + ro)
    if back_gap < ch["insulated_clearance"]:
        m.warnings.append(f"Komfyrpipe {back_gap:.0f} mm fra bakveggen – krav {ch['insulated_clearance']} mm")
    m.cookstove = dict(model=cs["model"], checks=checks, pipe_len=z_top - (zf + h), above_roof=z_top - z_roof,
                       ridge_dist=abs(fy - half), x0=x0, y0=y0, x1=x1, y1=y1, firewalls=fws,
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

    def carcass(name, run, z0, z1, depth, front_sets, top=False, bottom=True):
        u0, u1, B = frame(run)
        edges = modules(u0, u1, run.get("module", 600))
        for i, u in enumerate(edges):                     # sides at every module boundary
            ua = u if i == 0 else (u - t if i == len(edges) - 1 else u - t / 2)
            m.panel(f"{name} side {i+1}", "Kjøkken", t, depth, z1 - z0,
                    B(ua, ua + t, 0, depth, z0, z1), "clt_kitchen")
        if bottom:
            m.panel(f"{name} bunn", "Kjøkken", t, u1 - u0, depth, B(u0, u1, 0, depth, z0, z0 + t), "clt_kitchen")
        if top:
            m.panel(f"{name} topp", "Kjøkken", t, u1 - u0, depth, B(u0, u1, 0, depth, z1 - t, z1), "clt_kitchen")
        for fz0, fz1 in front_sets:                       # fronts per module (and per height band)
            for a, b in zip(edges, edges[1:]):
                m.add(f"{name} front", "kitchen_front", B(a + gap, b - gap, depth, depth + ft, fz0 + gap, fz1 - gap))

    for run in kc.get("base", []):
        u0, u1, B = frame(run)
        d = run.get("depth", 600)
        zt = z_floor + kc["height"]
        m.add("Sokkel", "kitchen_front", B(u0, u1, d - setback - ft, d - setback, z_floor, z_floor + plinth))
        carcass(run["name"], run, z_floor + plinth, zt - t, d, [(z_floor + plinth, zt - t)])
        ov = kc.get("worktop_overhang", 20)
        m.panel(f"Benkeplate {run['name'].lower()}", "Kjøkken", t, run.get("worktop_u", [u0, u1])[1] - run.get("worktop_u", [u0, u1])[0],
                d + ov, B(*run.get("worktop_u", [u0, u1]), 0, d + ov, zt - t, zt), "clt_kitchen")
        m.kitchen["runs"].append(dict(run, depth=d))
    for run in kc.get("tall", []):
        d = run.get("depth", 600)
        z1 = z_floor + kc["top_line"]
        split = z_floor + run.get("split", 1000)
        carcass(run["name"], run, z_floor + plinth, z1, d, [(z_floor + plinth, split), (split, z1)], top=True)
        u0, u1, B = frame(run)
        m.add("Sokkel", "kitchen_front", B(u0, u1, d - setback - ft, d - setback, z_floor, z_floor + plinth))
        if run.get("fridge"):
            fw, fh, fd = run["fridge"]
            m.add("Kjøleskap (integrert)", "kitchen_appliance",
                  B(u0 + t + 5, u0 + t + 5 + fw, 20, 20 + fd, z_floor + plinth + t, z_floor + plinth + t + fh))
        m.kitchen["tall"].append(dict(run, depth=d))
    for run in kc.get("wall_cabinets", []):
        d = run.get("depth", 350)
        z0, z1 = z_floor + run["bottom"], z_floor + kc["top_line"]
        carcass(run["name"], run, z0, z1, d, [(z0, z1)], top=True)
        m.kitchen["wall"].append(dict(run, depth=d))
    for f in kc.get("fixtures", []):
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        z = z_floor + kc["height"]
        if f["kind"] == "sink":
            m.add("Oppvaskkum (stål)", "kitchen_appliance", box(x1 - x0, y1 - y0, 6, x0, y0, z - 4))
        elif f["kind"] == "hob":
            m.add("Gasskokeplate 2 bluss", "kitchen_appliance", box(x1 - x0, y1 - y0, 12, x0, y0, z))
