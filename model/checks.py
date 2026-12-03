"""Rule-of-thumb span checks."""

from __future__ import annotations


from .core import blocks, ext_t


# ── Checks ───────────────────────────────────────────────────────────
def _checks(m, xs, ys, walls):
    """Rough rule-of-thumb checks from [checks] in cabin.toml. NOT engineering."""
    chk, cfg = m.cfg.get("checks", {}), m.cfg
    L, t = cfg["cabin"]["length"], ext_t(cfg)

    beam_span = max(b - a for a, b in zip(xs, xs[1:])) if len(xs) > 1 else 0
    floor_span = max(b - a for a, b in zip(ys, ys[1:])) if len(ys) > 1 else 0
    gables = [x for b in blocks(cfg) for x in (b["x0"] + t / 2, b["x1"] - t / 2)]
    supports = sorted(gables + [w["c"] for w in walls if w["bearing"] and w["axis"] == "y"])
    ridge_span = max(b - a for a, b in zip(supports, supports[1:]))
    m.info.update(beam_span=beam_span, floor_span=floor_span, ridge_span=ridge_span)

    cross = cfg["roof"].get("support") == "crosswalls"
    rules = [
        ("Drager mellom pilarer", beam_span, chk.get("max_beam_span")),
        ("Spenn gulvelement", floor_span, chk.get("floor_span_ratio", 0) * cfg["floor"]["clt"] or None),
        ("Spenn takelement (mellom tverrvegger, kontinuerlig)" if cross else
         "Spenn takelement (vegg–ås)" if m.purlins else "Spenn takelement (vegg–møne)", m.info["roof_span"],
         (chk.get("roof_span_ratio_continuous", 0) if cross else chk.get("roof_span_ratio", 0)) * cfg["roof"]["clt"] or None),
    ]
    for r in m.rafters:
        rules.append((f"Spenn {r['name'].lower()}", r["span"], chk.get("rafter_span_ratio", 0) * r["h"] or None))
    if cross:
        pass
    elif m.purlins:     # each purlin carries one roof side only → slimmer than a ridge beam
        rules.append(("Spenn mellomås", m.info["purlin_span"],
                      chk.get("purlin_span_ratio", 19) * cfg["roof"]["purlin"][1]))
    else:
        rules.append(("Spenn mønebjelke", ridge_span, chk.get("ridge_span_ratio", 0) * cfg["roof"]["ridge_beam"][1] or None))
    m.info["checks"] = [(label, value, limit) for label, value, limit in rules if limit]
    for label, value, limit in m.info["checks"]:
        if value > limit:
            m.warnings.append(f"{label} er {value:.0f} mm – over tommelfingerregelen på {limit:.0f} mm")

    lo, hi = cfg.get("clt", {}).get("min_thickness", 0), cfg.get("clt", {}).get("max_thickness", 1e9)
    for th in sorted({e.thickness for e in m.clt}):
        if not lo <= th <= hi:
            m.warnings.append(f"Massivtre {th} mm er utenfor Splitkons tykkelser ({lo}–{hi} mm)")
