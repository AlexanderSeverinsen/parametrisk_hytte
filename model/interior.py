"""Interior CLT walls, doors and furniture."""

from __future__ import annotations

from build123d import Solid

from .core import box
from .layout import interior_doors, rooms
from .roof import _gable_triangle
from .utilities import _wc
from .walls import _check_openings


FURNITURE_HEIGHT = {
    "bed": 500, "wardrobe": 2000, "sofa": 800, "table": 750, "coffee_table": 450,
    "counter": 900, "wc": 750, "shower": 60, "sink": 850, "stove": 1100, "shelf": 1800, "bench": 450,
}


FURNITURE_NAMES = {
    "bed": "Seng", "wardrobe": "Garderobe", "sofa": "Sofa", "table": "Bord", "coffee_table": "Salongbord",
    "counter": "Kjøkkenbenk", "bench": "Benk", "wc": "Toalett", "shower": "Dusj", "sink": "Servant", "stove": "Ovn", "shelf": "Hyller",
}


def _interior(m, z0, wall_h, walls, roof):
    cfg = m.cfg
    doors = interior_doors(cfg, walls)
    for d in doors:
        if d["wall"] is None:
            m.warnings.append(f"Innerdør '{d['name']}' i {d['at']} ligger ikke på noen innervegg")

    for w in walls:
        def place(du, dw, dv, u, ww, v, w=w) -> Solid:
            z = z0 + v
            n = w["c"] - w["t"] / 2 + ww
            if w["axis"] == "x":
                return box(du, dw, dv, w["a"] + u, n, z)
            return box(dw, du, dv, n, w["a"] + u, z)

        wlen = w["b"] - w["a"]
        ops = [dict(d, u0=d["u0"] - w["a"], u1=d["u1"] - w["a"], sill=0,
                    height=d.get("height", 2100), kind=d.get("kind", "door"))
               for d in doors if d["wall"] is w]
        ops = _check_openings(m, w["name"], wlen, wall_h, ops)

        solid = place(wlen, w["t"], wall_h, 0, 0, 0)
        for o in ops:
            solid = solid - place(o["u1"] - o["u0"], w["t"] + 2, o["height"], o["u0"], -1, 0)
            if o["kind"] == "door":
                sol = place(o["u1"] - o["u0"], 40, o["height"], o["u0"], (w["t"] - 40) / 2, 0)
                if o.get("style"):
                    m.door_cuts.append(sol)
                else:
                    m.add(o["name"], "door", sol)
        gross = wlen * wall_h / 1e6
        net = gross - sum((o["u1"] - o["u0"]) * o["height"] for o in ops) / 1e6
        m.panel(w["name"], "Innervegg", w["t"], wlen, wall_h, solid, "clt_interior", net_m2=net)

        # Bearing walls along y continue up to the ridge beam as a gable-shaped element
        if w["bearing"] and w["axis"] == "y":
            _gable_triangle(m, f"{w['name']} – trekant", w["c"] - w["t"] / 2, w["t"],
                            w["a"], w["b"], z0 + wall_h, roof, "clt_interior", "Innervegg")

    for f in cfg.get("furniture", []):
        (x0, x1), (y0, y1) = sorted(f["x"]), sorted(f["y"])
        if f["kind"] == "wc" and f.get("detailed", True):
            _wc(m, f, z0)
            continue
        h = f.get("height", FURNITURE_HEIGHT.get(f["kind"], 600))
        m.add(f.get("name", FURNITURE_NAMES.get(f["kind"], f["kind"])), "furniture",
              box(x1 - x0, y1 - y0, h, x0, y0, z0), kind=f["kind"])

    m.rooms = rooms(cfg, walls)
    m.info["rooms_m2"] = sum(r["area"] for r in m.rooms)
