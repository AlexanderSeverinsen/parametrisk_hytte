"""Shared basics: config loading, data classes, layers, geometry and config helpers."""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from build123d import Align, Box, Plane, Polygon, Pos, Solid, extrude


MIN = (Align.MIN, Align.MIN, Align.MIN)


# Layers in each standard render
STRUCTURE_LAYERS = {"foundation", "glulam", "clt_floor", "clt_wall", "clt_interior", "clt_roof", "deck",
                    "clt_joinery", "clt_loft"}


ROOF_COVERING = {"roof_insulation", "roof_underlay", "roof_battens", "roof_boards", "roof_trim", "gutter"}


SAUNA_LAYERS = {"clt_kitchen", "kitchen_front", "kitchen_appliance", "cookstove", "cookstove_hob", "floor_plate", "firewall", "water", "toilet", "biomottak", "shower", "shower_detail", "door_frame", "door_hardware", "glass_smoke", "sauna_lining", "stove", "chimney", "sauna_vent", "solar_equipment",
                "heater", "heater_unit", "heater_vent", "heater_tank", "heater_inside"}


CLADDING_LAYERS = {"wall_membrane", "wall_battens", "cladding", "solar", "solar_mount", "window_trim", "window_sill",
                   "cladding_flashing"}


STRUCTURE_LAYERS = STRUCTURE_LAYERS | {"railing", "terrain"}


EXTERIOR_LAYERS = STRUCTURE_LAYERS | ROOF_COVERING | SAUNA_LAYERS | CLADDING_LAYERS | {"glass", "window_frame", "door", "furniture"}


INTERIOR_LAYERS = EXTERIOR_LAYERS - ROOF_COVERING - CLADDING_LAYERS - {"clt_roof", "clt_loft"}


WALL_NAMES = {"front": "Front", "back": "Bakside", "left": "Venstre gavl", "right": "Høyre gavl"}


def load_config(path: str | Path = "cabin.toml") -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


@dataclass
class Part:
    name: str
    layer: str
    solid: Solid
    meta: dict = field(default_factory=dict)


@dataclass
class Board:
    group: str
    name: str
    section: tuple[int, int]
    length: float


@dataclass
class CltElement:
    name: str
    kind: str            # Gulv | Yttervegg | Gavltrekant | Innervegg | Tak
    thickness: int
    length: float        # longest side of the bounding rectangle
    width: float
    gross_m2: float      # bounding rectangle, incl. openings (Splitkon prices gross area)
    net_m2: float        # actual material after openings / triangle cut-offs

    @property
    def volume_m3(self):
        return self.gross_m2 * self.thickness / 1000


@dataclass
class Model:
    cfg: dict
    parts: list[Part] = field(default_factory=list)
    boards: list[Board] = field(default_factory=list)
    clt: list[CltElement] = field(default_factory=list)
    areas: dict[str, float] = field(default_factory=dict)  # m²
    warnings: list[str] = field(default_factory=list)
    info: dict[str, float] = field(default_factory=dict)
    rooms: list[dict] = field(default_factory=list)
    loft: dict | None = None
    storage_loft: dict | None = None
    covering: dict | None = None
    gutters: dict | None = None
    sauna: dict | None = None
    cladding: dict | None = None
    open_deck: dict | None = None
    deck_stair: dict | None = None
    railing: dict | None = None
    heater: dict | None = None
    cookstove: dict | None = None
    kitchen: dict | None = None
    door_cuts: list = field(default_factory=list)
    windows: list = field(default_factory=list)
    trim: dict | None = None
    stair: dict | None = None

    def add(self, name: str, layer: str, solid: Solid, **meta):
        self.parts.append(Part(name, layer, solid, meta))

    def board(self, group, name, section, length, solid, layer="glulam"):
        section = tuple(int(s) for s in section)
        self.add(name, layer, solid, group=group, section=f"{section[0]}x{section[1]}", length=round(length))
        self.boards.append(Board(group, name, section, round(length)))

    def panel(self, name, kind, thickness, a, b, solid, layer, net_m2=None):
        """CLT element with bounding size a × b (mm)."""
        length, width = max(a, b), min(a, b)
        gross = length * width / 1e6
        net = gross if net_m2 is None else net_m2
        self.add(name, layer, solid, clt=int(thickness), size=f"{round(length)}x{round(width)}",
                 gross_m2=round(gross, 2), kind=kind)
        self.clt.append(CltElement(name, kind, int(thickness), round(length), round(width), gross, net))

        tr = self.cfg.get("transport", {})
        if length > tr.get("max_length", 1e9) or width > tr.get("max_width", 1e9):
            self.warnings.append(f"{name}: {round(length)} × {round(width)} mm er større enn transportgrensen "
                                 f"{tr['max_length']} × {tr['max_width']} mm")

    def area(self, key, m2):
        self.areas[key] = self.areas.get(key, 0.0) + m2


def box(dx, dy, dz, x, y, z) -> Solid:
    return Pos(x, y, z) * Box(dx, dy, dz, align=MIN)


def yz_prism(points, x0, thickness) -> Solid:
    """Polygon drawn in the YZ plane (y, z) and extruded along +x."""
    face = Plane.YZ.offset(x0) * Polygon(*points, align=None)
    return extrude(face, amount=thickness, dir=(1, 0, 0))     # explicit: independent of winding


def xz_prism(points, y0, thickness) -> Solid:
    """Polygon drawn in the XZ plane (x, z) and extruded from y0 towards +y."""
    face = Plane.XZ.offset(-y0) * Polygon(*points, align=None)
    return extrude(face, amount=thickness, dir=(0, 1, 0))     # explicit: independent of winding


def poly_area(points):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))) / 2


def split_equal(total, max_width):
    """Split `total` into the fewest equal strips no wider than max_width."""
    n = max(1, math.ceil(total / max_width - 1e-9))
    return [(i * total / n, total / n) for i in range(n)]


def spaced(start, end, spacing, size):
    """Positions for members of `size` from start to end, c/c spacing, both ends included."""
    pos, p = [], start
    while p + size < end - 1e-6:
        pos.append(p)
        p += spacing
    if not pos or end - size - pos[-1] > size * 0.5:
        pos.append(end - size)
    else:
        pos[-1] = end - size
    return pos


def ext_t(cfg):
    return cfg["walls"]["clt"]


def wall_out(cfg) -> float:
    """Total thickness outside the CLT walls (membrane, battens, cladding)."""
    c = cfg.get("cladding")
    if not c:
        return 0
    return c.get("insulation", 0) + c.get("membrane", 1) + c["counter_batten"][1] + c["batten"][1] + c["board"][0]


def blocks(cfg) -> list[dict]:
    """Enclosed volumes along x, sorted. Default: one volume over the whole length."""
    L = cfg["cabin"]["length"]
    bl = cfg.get("blocks") or [{"name": cfg["cabin"]["name"], "x": [0, L]}]
    return sorted((dict(name=b["name"], x0=min(b["x"]), x1=max(b["x"])) for b in bl), key=lambda b: b["x0"])


def block_at(cfg, x):
    return next((b for b in blocks(cfg) if b["x0"] - 1 <= x <= b["x1"] + 1), None)


def passages(cfg) -> list[tuple[float, float]]:
    """Open, roofed gaps between the volumes."""
    bl = blocks(cfg)
    return [(a["x1"], b["x0"]) for a, b in zip(bl, bl[1:]) if b["x0"] - a["x1"] > 1]


def opening_block(cfg, o):
    bl = blocks(cfg)
    if "block" in o:
        return next(b for b in bl if b["name"] == o["block"])
    if o["wall"] in ("front", "back"):
        return block_at(cfg, o["center"])
    return bl[0] if o["wall"] == "left" else bl[-1]


def wall_label(cfg, b, wall):
    bl = blocks(cfg)
    name = WALL_NAMES[wall]
    if (wall == "left" and b["name"] != bl[0]["name"]) or (wall == "right" and b["name"] != bl[-1]["name"]):
        name = "Gavl mot passasje"
    return name if len(bl) == 1 else f"{name} – {b['name']}"


def _pipe(p1, p2, r) -> Solid:
    """Cylinder from point p1 to p2."""
    from build123d import Plane as P_, Vector
    a, b = Vector(*p1), Vector(*p2)
    d = b - a
    return Solid.make_cylinder(r, d.length, P_(origin=a, z_dir=d))
