"""Builds the cabin geometry from cabin.toml – massivtre (CLT) construction.

CLT elements are added through `Model.panel()`: they end up in the 3D model and
in the element list (for the Splitkon quote), and are checked against the
transport limits. Glulam / sawn timber goes through `Model.board()` and ends up
in the cut list.

User-facing names are Norwegian; code identifiers are English.

The model is split into one module per building part; `build()` puts them together."""

from __future__ import annotations

import math

from .checks import _checks
from .annex import _annexes, _side_deck
from .corners import _corner_rooms
from .cladding import _cladding, _solar
from .core import Model, blocks, ext_t, passages, wall_out
from .foundation import _floor, _foundation, _open_deck
from .interior import _ceilings, _diagonal_walls, _knee_walls, _loft_beams, _loft_walls, _rafters, _firewall_tiles, _floor_finish, _interior, _wall_tiles
from .joinery import _joinery
from .kitchen import _cookstove, _kitchen
from .layout import interior_walls
from .loft import _free_stair, _loft, _storage_loft
from .openings import _doors, _window_trim
from .roof import _roof
from .sauna import _sauna
from .utilities import _air_heaters, _fixtures, _heater, _shower, _vents
from .walls import _exterior_walls

# Public API used by build.py, web_export.py and plan.py
from .core import EXTERIOR_LAYERS, INTERIOR_LAYERS, STRUCTURE_LAYERS, load_config, opening_block  # noqa: F401
from .layers import LAYER_LABELS, LAYERS, web_layers  # noqa: F401
from .layout import interior_doors  # noqa: F401

__all__ = ["build", "load_config", "blocks", "ext_t", "passages", "opening_block", "interior_walls",
           "interior_doors", "LAYER_LABELS", "web_layers", "EXTERIOR_LAYERS", "INTERIOR_LAYERS", "STRUCTURE_LAYERS"]


# ──────────────────────────────────────────────────────────────────────
def build(cfg: dict) -> Model:
    m = Model(cfg)
    c, fd, fl, rf = cfg["cabin"], cfg["foundation"], cfg["floor"], cfg["roof"]
    L, W = c["length"], c["width"]

    # Key heights
    z_pier = fd["pier_height"]
    z_beam = z_pier + fl["beam"][1]
    z_floor = z_beam + fl["clt"]
    z_wall = z_floor + c["wall_height"]
    m.info.update(floor_level=z_floor, wall_top=z_wall)

    xs, ys = _foundation(m, L, W, fd)
    _floor(m, L, W, z_pier, z_beam, ys, fl)
    _open_deck(m, z_pier, z_beam, ys)
    _side_deck(m, z_pier, z_beam, ys)
    walls = interior_walls(cfg)
    _exterior_walls(m, W, z_floor, c["wall_height"])
    roof = _roof(m, L, W, z_wall, walls)
    _cladding(m, W, z_beam, z_floor, roof)
    _corner_rooms(m, L, W, z_pier, z_beam, z_floor, roof)
    _window_trim(m, W, z_floor)
    _annexes(m, z_beam)
    _interior(m, z_floor, c["wall_height"], walls, roof)
    _ceilings(m, z_floor)
    _diagonal_walls(m, z_floor)
    _knee_walls(m, z_floor)
    _loft_beams(m, z_floor)
    _loft_walls(m, z_floor)
    _rafters(m, z_floor)
    _loft(m, W, z_floor, z_wall, roof)
    _storage_loft(m, W, z_floor, z_wall, roof)
    _free_stair(m, z_floor)
    _doors(m, W, z_floor)
    _sauna(m, z_floor, roof)
    _cookstove(m, W, z_floor, roof)
    _kitchen(m, z_floor)
    _floor_finish(m, z_floor)
    _joinery(m, z_floor)
    _wall_tiles(m, W, z_floor)
    _firewall_tiles(m, z_floor)
    _solar(m, W, z_floor)
    _shower(m, z_floor)
    _fixtures(m, z_floor)
    _heater(m, W, z_floor)
    _air_heaters(m, W, z_floor)
    _vents(m, W, z_floor)
    _checks(m, xs, ys, walls)

    _finish_areas(m, W)
    t, bl = ext_t(cfg), blocks(cfg)
    m.info.update(
        footprint_m2=L * W / 1e6,
        enclosed_m2=sum((b["x1"] - b["x0"]) * W for b in bl) / 1e6,
        passage_m2=sum((b - a) * W for a, b in passages(cfg)) / 1e6,
        inner_floor_m2=sum((b["x1"] - b["x0"] - 2 * t) * (W - 2 * t) for b in bl) / 1e6,
    )
    # Covered outdoor rooms in corners are not enclosed (BYA yes, BRA no)
    lost = sum(r["lost_inner"] for r in m.corner_rooms) / 1e6
    m.info["inner_floor_m2"] -= lost
    m.info["enclosed_m2"] -= sum(r["area"] for r in m.corner_rooms)
    # BYA: everything under roof (volumes + roofed passage), measured to the outside of the
    # exterior walls incl. cladding; overhangs ≤ 1 m beyond that are not counted.
    # BRA: measured to the inside of the exterior walls, interior walls included; hems/passage excluded.
    wo = wall_out(cfg)
    ov_g = max(0, cfg["roof"]["gable_overhang"] - wo - 1000)
    ov_e = max(0, cfg["roof"]["eave_overhang"] - wo - 1000)
    m.info["bya_m2"] = (L + 2 * wo + 2 * ov_g) * (W + 2 * wo + 2 * ov_e) / 1e6
    # Open terraces more than 0.5 m above the ground count in BYA
    if m.info.get("open_deck_height", 0) > 500:
        m.info["bya_m2"] += m.info["open_deck_m2"]
    if m.info.get("side_deck_height", 0) > 500:
        m.info["bya_m2"] += m.info["side_deck_m2"]
    # Outbuildings: the part standing on a deck that already counts is not counted twice
    m.info["bya_m2"] += (m.info.get("annexes_beyond_deck_m2", 0) if m.info.get("side_deck_height", 0) > 500
                         else m.info.get("annexes_m2", 0))
    m.info["wall_out"] = wo
    over = max(cfg["roof"]["eave_overhang"], cfg["roof"]["gable_overhang"]) - wo
    m.info["bra_m2"] = m.info["inner_floor_m2"] + m.info.get("loft_bra_m2", 0)
    # Heated BRA (TEK17 kap. 14: ≤ 70 m² for fritidsbolig without energy requirements):
    # minus unheated rooms with their own outside door (e.g. a bod off the outdoor room)
    m.info["heated_bra_m2"] = m.info["bra_m2"] - sum(u["area"] for u in m.unheated)
    if m.unheated and m.info["heated_bra_m2"] > 70:
        m.warnings.append(f"Oppvarmet BRA er {m.info['heated_bra_m2']:.1f} m² – over 70 m² gjelder energikravene")
    if over > 1000:
        m.warnings.append("Takutstikk over 1 m – den delen teller i BYA")
    for layer in sorted({p.layer for p in m.parts} - set(LAYERS)):
        m.warnings.append(f"Laget «{layer}» mangler i model/layers.py – delene vises ikke")
    for layer in sorted({p.layer for p in m.parts} - set(cfg.get("colors", {}))):
        m.warnings.append(f"Laget «{layer}» har ingen farge under [colors] i cabin.toml")
    return m


def _finish_areas(m, W):
    """Rough wall areas for the surface treatments (gross, openings not subtracted)."""
    cfg = m.cfg
    wh = cfg["cabin"]["wall_height"]
    t = ext_t(cfg)
    tan = math.tan(math.radians(cfg["roof"]["pitch"]))
    tri = (W - 2 * t) ** 2 / 4 * tan / 1e6              # gable triangle (inside)
    for f in cfg.get("interior_finish", []):
        (x0, x1), _ = sorted(f["x"]), sorted(f["y"])
        if f["finish"] == "white_wax":                  # stue: two long walls, gable, stuevegg
            ln = (x1 - x0 - t) / 1000
            m.info["finish_wax_m2"] = 2 * ln * wh / 1000 + 2 * ((W - 2 * t) / 1000 * wh / 1000 + tri)
        else:                                           # passage: the two gables facing it
            m.info["finish_oil_m2"] = 2 * (W / 1000 * wh / 1000 + W ** 2 / 4 * tan / 1e6)
