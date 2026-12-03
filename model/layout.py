"""Plan layout from the config: interior walls, doors and rooms (no geometry)."""

from __future__ import annotations

from build123d import Pos, Rectangle

from .core import block_at, ext_t


# ── Interior ─────────────────────────────────────────────────────────
def interior_walls(cfg) -> list[dict]:
    """Interior walls, clipped to the inside of the exterior walls and trimmed at junctions.

    Each wall: axis ('x' = runs along x), c (centreline), a..b (extent), t (thickness), bearing.
    Junctions: a wall ending against another wall stops at its face (T-junction);
    at an L-corner the wall along x runs past, the wall along y stops.
    """
    L, W = cfg["cabin"]["length"], cfg["cabin"]["width"]
    te = ext_t(cfg)
    ic = cfg.get("interior", {})
    walls = []
    for i, w in enumerate(cfg.get("interior_walls", [])):
        if isinstance(w.get("y"), (int, float)):
            axis, c, (a, b) = "x", w["y"], w["x"]
            blk = block_at(cfg, (a + b) / 2) or dict(x0=0, x1=L)
            lo, hi = blk["x0"] + te, blk["x1"] - te
        else:
            axis, c, (a, b), lo, hi = "y", w["x"], w["y"], te, W - te
        bearing = w.get("bearing", False)
        t = w.get("t", ic.get("clt_bearing", 100) if bearing else ic.get("clt", 80))
        walls.append(dict(name=w.get("name", f"Innervegg {i+1}"), axis=axis, c=c, bearing=bearing, t=t,
                          a=max(min(a, b), lo), b=min(max(a, b), hi), to_roof=w.get("to_roof", False)))

    for w in walls:
        for end in ("a", "b"):
            pos = w[end]
            for o in walls:
                if o is w or o["axis"] == w["axis"] or abs(o["c"] - pos) > 1:
                    continue
                if not (o["a"] - 1 <= w["c"] <= o["b"] + 1):
                    continue
                at_end = abs(w["c"] - o["a"]) <= 1 or abs(w["c"] - o["b"]) <= 1
                sign = -1 if end == "b" else 1
                if not at_end:                      # T-junction: stop at the face
                    w[end] = pos + sign * o["t"] / 2
                elif w["axis"] == "x":              # L-corner: x-wall runs past
                    w[end] = pos - sign * o["t"] / 2
                else:                               # L-corner: y-wall stops
                    w[end] = pos + sign * o["t"] / 2
    return walls


def find_wall(walls, at):
    """The interior wall whose centreline passes through point `at`."""
    x, y = at
    for w in walls:
        u, n = (x, y) if w["axis"] == "x" else (y, x)
        if abs(n - w["c"]) < 1 and w["a"] - 1 <= u <= w["b"] + 1:
            return w
    return None


def interior_doors(cfg, walls) -> list[dict]:
    out = []
    for d in cfg.get("interior_doors", []):
        w = find_wall(walls, d["at"])
        if w is None:
            out.append(dict(d, wall=None))
            continue
        u = d["at"][0] if w["axis"] == "x" else d["at"][1]
        out.append(dict(d, wall=w, u0=u - d["width"] / 2, u1=u + d["width"] / 2))
    return out


def rooms(cfg, walls) -> list[dict]:
    """Rooms clipped to the inside of the exterior walls, minus interior walls; with areas."""
    L, W = cfg["cabin"]["length"], cfg["cabin"]["width"]
    t = ext_t(cfg)
    out = []
    for r in cfg.get("rooms", []):
        blk = block_at(cfg, sum(r["x"]) / 2) or dict(x0=0, x1=L)
        x0, x1 = max(min(r["x"]), blk["x0"] + t), min(max(r["x"]), blk["x1"] - t)
        y0, y1 = max(min(r["y"]), t), min(max(r["y"]), W - t)
        face = Pos((x0 + x1) / 2, (y0 + y1) / 2) * Rectangle(x1 - x0, y1 - y0)
        for w in walls:
            length = w["b"] - w["a"]
            if w["axis"] == "x":
                cut = Pos((w["a"] + w["b"]) / 2, w["c"]) * Rectangle(length, w["t"])
            else:
                cut = Pos(w["c"], (w["a"] + w["b"]) / 2) * Rectangle(w["t"], length)
            face = face - cut
        out.append(dict(r, bounds=(x0, y0, x1, y1), area=face.area / 1e6))
    return out
