"""Bygg hytta fra cabin.toml og skriv alt til out/.

    .venv/bin/python build.py --show     # modell, lister, tegning, bilder + send til OCP-viewer
    .venv/bin/python build.py --no-render
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from collections import defaultdict
from pathlib import Path

from build123d import Compound, export_step

import plan
import web_export
from model import EXTERIOR_LAYERS, INTERIOR_LAYERS, LAYER_LABELS, STRUCTURE_LAYERS, build, load_config

OUT = Path(__file__).parent / "out"
WEB = Path(__file__).parent / "web"

CAMERAS = {
    # name: (direction the camera looks FROM, view-up)
    "iso": ((-1.0, -1.3, 0.8), (0, 0, 1)),
    "iso_back": ((1.0, 1.3, 0.8), (0, 0, 1)),
    "front": ((0, -1, 0), (0, 0, 1)),
    "back": ((0, 1, 0), (0, 0, 1)),
    "left": ((-1, 0, 0), (0, 0, 1)),
    "right": ((1, 0, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)),
}
VIEW_NAMES = {"iso": "perspektiv", "iso_back": "perspektiv bak", "front": "front", "back": "bakside",
              "left": "venstre gavl", "right": "høyre gavl", "top": "ovenfra"}


def nb(x, d=1):
    """Norwegian number format: 1 234,5"""
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


# ── Lists ────────────────────────────────────────────────────────────
def clt_list(model, path: Path) -> list[str]:
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["element", "type", "tykkelse_mm", "lengde_mm", "bredde_mm", "brutto_m2", "netto_m2", "volum_m3"])
        for e in model.clt:
            w.writerow([e.name, e.kind, e.thickness, e.length, e.width,
                        nb(e.gross_m2, 2), nb(e.net_m2, 2), nb(e.volume_m3, 2)])

    by_t = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
    for e in model.clt:
        r = by_t[(e.kind, e.thickness)]
        r[0] += 1; r[1] += e.gross_m2; r[2] += e.net_m2; r[3] += e.volume_m3
    lines = ["Massivtre (Splitkon)            antall   brutto m²   netto m²     m³"]
    for (kind, t), (n, g, net, v) in sorted(by_t.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        lines.append(f"  {kind:<14} {t:>4} mm     {n:>4}   {nb(g):>9}  {nb(net):>9}  {nb(v, 2):>6}")
    tot = [sum(e.gross_m2 for e in model.clt), sum(e.net_m2 for e in model.clt), sum(e.volume_m3 for e in model.clt)]
    lines.append(f"  {'Sum':<22} {len(model.clt):>7}   {nb(tot[0]):>9}  {nb(tot[1]):>9}  {nb(tot[2], 2):>6}")
    biggest = max(model.clt, key=lambda e: (e.length, e.width))
    lines.append(f"  Største element: {biggest.name}, {biggest.length} × {biggest.width} mm")
    model.info["clt_m3"] = tot[2]
    model.info["clt_gross_m2"] = tot[0]
    return lines


def board_list(model, path: Path) -> tuple[list[dict], dict[str, float], list[str]]:
    rows = defaultdict(int)
    for b in model.boards:
        rows[(b.group, b.name.rstrip("0123456789 ").strip(), f"{b.section[0]}x{b.section[1]}", b.length)] += 1
    cut = [dict(group=g, part=n, section=s, length=l, count=c) for (g, n, s, l), c in sorted(rows.items())]
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["gruppe", "del", "dimensjon_mm", "lengde_mm", "antall"])
        for r in cut:
            w.writerow(r.values())

    timber = defaultdict(float)
    for b in sorted(model.boards, key=lambda b: b.section):
        timber[f"{b.section[0]}x{b.section[1]}"] += b.length / 1000
    timber = {k: round(v, 1) for k, v in timber.items()}
    lines = ["Limtre og trelast:"] + [f"  {r['part']:<16} {r['section']:>8}   {r['count']} stk à {nb(r['length'], 0)} mm"
                                      for r in cut]
    return cut, timber, lines


def loft_lines(model) -> list[str]:
    i = model.info
    if "loft_floor_m2" not in i:
        return []
    bra = "teller IKKE i BRA" if not i.get("loft_bra_m2") else f"{nb(i['loft_bra_m2'])} m² teller i BRA"
    out = [
        "",
        "Hems:",
        f"  Gulvflate                {nb(i['loft_floor_m2'])} m²  (gulv {nb(i['loft_level'], 0)} mm over bakken)",
        f"  Maks fri høyde           {nb(i['loft_max_h'], 0)} mm  → {bra} (TEK17 § 5-4: grense 1 900 mm / 0,6 m)",
        *([f"  Under mønebjelken        {nb(i['loft_beam_h'], 0)} mm"] if "loft_beam_h" in i else []),
        *([f"  Åsene over hemsgulvet    {nb(i['loft_purlin_h'], 0)} mm (underkant)"] if "loft_purlin_h" in i else []),
        *([f"  Med minst 1 m høyde      {nb(i['loft_usable_m2'])} m²"] if "loft_usable_m2" in i else []),
    ]
    if "storage_loft_m2" in i:
        out += [f"  Bodhems (oppbevaring)    {nb(i['storage_loft_m2'])} m², maks fri høyde {nb(i['storage_loft_max_h'], 0)} mm, "
                f"{nb(i['storage_loft_usable_m2'])} m² med minst 1 m, {nb(i['storage_loft_edge_h'], 0)} mm ved stigen"]
    if "stair_steps" in i:
        out.append(f"  Trapp                    {i['stair_steps']} opptrinn à {nb(i['stair_rise'], 0)} mm, "
                   f"inntrinn {nb(i['stair_going'], 0)} mm, {nb(i['stair_angle'], 0)}°")
    return out


def covering_lines(model) -> list[str]:
    cv, cov = model.covering, model.cfg.get("roof_covering", {})
    if not cv:
        return []
    ins = f"isolasjon {cov['insulation']} mm → " if cov.get("insulation") else ""
    return [
        "",
        "Taktekking (luftet tretak):",
        f"  Oppbygging      massivtre → {ins}undertak → sløyfer {cov['counter_batten'][0]}×{cov['counter_batten'][1]} "
        f"(luftespalte {cv['air_gap']} mm) → lekter {cov['batten'][1]}×{cov['batten'][0]} → takbord {cov['board'][0]}×{cov['board'][1]}",
        f"  Takflate        {nb(cv['cover_m2'])} m²   (undertak ca. samme + omlegg)",
        f"  Takbord         {cv['boards']} stk à {nb(cv['board_len'], 0)} mm (lagerlengde {nb(cov.get('board_length', 0), 0)} mm)",
        f"  Sløyfer         {nb(cv['counter_m'], 0)} m   Lekter {nb(cv['battens_m'], 0)} m ({cv['batten_rows']} rader per side)",
        f"  Syrefaste skruer ca. {nb(cv['screws'], 0)} stk",
        f"  Vindski {nb(cv['verge_m'], 1)} m, mønebord {nb(cv['ridge_m'], 1)} m",
    ]


def gutter_parts(model) -> list[str]:
    g = model.gutters
    if not g:
        return []
    return [f"Takrenne {g['system']}: {nb(g['gutter_m'], 1)} m", f"Rennekroker: {g['hooks']} stk",
            f"Endebunner: {g['end_caps']} stk", f"Tilslutningstrakter: {g['outlets']} stk",
            f"Nedløpsrør: ca. {nb(g['downpipe_m'], 1)} m", f"Bend: {g['bends']} stk",
            f"Rørklemmer: {g['clamps']} stk",
            *([f"Løv-/vannsamlere: {g['collectors']} stk"] if g["collectors"] else []),
            f"Bordtakbeslag: {nb(g['flashing_m'], 1)} m"]


def gutter_lines(model) -> list[str]:
    g = model.gutters
    if not g:
        return []
    return ["", f"Takrenner og nedløp ({g['system']}):", *[f"  {p}" for p in gutter_parts(model)],
            f"  Fall ved {nb(model.cfg['gutters'].get('fall', 2.5), 1)} mm/m: maks {nb(g['fall_mm'], 0)} mm høydeforskjell"]


def cladding_parts(model) -> list[str]:
    c = model.cladding
    if not c:
        return []
    return [f"Kledning: {nb(c['area'])} m² netto (uten vinduer/dører)",
            f"Kledningsbord: {c['boards']} stk, lengste {nb(c['max_board'], 0)} mm",
            *([f"Hjørnebord {model.cfg['cladding'].get('corner_board', [24, 148])[0]}×"
               f"{model.cfg['cladding'].get('corner_board', [24, 148])[1]}: {c['corner_boards']} stk, "
               f"{nb(c['corner_m'], 1)} m"] if c.get("corner_boards") else []),
            f"Sløyfer 30×48: {nb(c['counter_m'], 0)} m", f"Spikerslag 48×48: {nb(c['battens_m'], 0)} m",
            f"Vindsperre: ca. {nb(c['membrane_m2'])} m²",
            *([f"Foringer: {nb(model.trim['lining_m'], 1)} m, vannbrett: {model.trim['sills']} stk"] if model.trim else []),
            *([f"Sort endebeslag mot passasjen: {nb(c['flashing_m'], 1)} m"] if c.get("flashing_m") else []), f"Syrefaste skruer: ca. {nb(c['screws'], 0)} stk"]


def sun_lines(model) -> list[str]:
    from model.sun import fmt, site_summary
    r = site_summary(model.cfg)
    if not r:
        return []
    names = {"front": "front", "bakside": "bakside", "venstre gavl": "sauna-gavl", "høyre gavl": "stuegavl"}
    comp = lambda a: ["N", "NØ", "Ø", "SØ", "S", "SV", "V", "NV"][round((a % 360) / 45) % 8]
    out = ["", f"Sol – {model.cfg['site'].get('name', '')} ({r['lat']:.4f}° N, {r['lon']:.4f}° Ø):",
           "  Vegger: " + ", ".join(f"{names[k]} mot {comp(v)}" for k, v in r["walls"].items())]
    for n in r["notes"]:
        o = n["observation"]
        out.append(f"  Horisont fra PVGIS, kalibrert: sola bak fjellet {o['time']} {o['date']} → fjellet i "
                   f"{n['azimuth']:.0f}° hevet fra {n['before']:.1f}° til {n['sun_elevation']:.1f}°")
    for row in r["rows"]:
        out.append(f"  {row['label']:<10} sol over fjellet {fmt(row['sun']):<24} maks {row['max_el']:.0f}°   "
                   + " · ".join(f"{names[k]} {fmt(v)}" for k, v in row["walls"].items()))
    return out


def window_lines(model) -> list[str]:
    if not model.windows:
        return []
    ws = model.cfg["window"]
    out = [f"{ws['product']}: {len(model.windows)} stk, karm {ws['frame_depth']} mm, "
           f"fuge {ws.get('joint', 12)} mm, synlig massivtre inne {model.windows[0]['reveal_inside']} mm"]
    out += [f"  {w['name']}: vindu {w['outer'][0]}×{w['outer'][1]} (hull {w['hole'][0]}×{w['hole'][1]})"
            for w in model.windows]
    return out


def cladding_lines(model) -> list[str]:
    if not model.cladding:
        return []
    cc = model.cfg["cladding"]
    return ["", "Utvendig kledning (luftet, loddrett):",
            f"  Oppbygging      massivtre → vindsperre → sløyfer {cc['counter_batten'][1]}×{cc['counter_batten'][0]} "
            f"(luftespalte) → spikerslag {cc['batten'][1]}×{cc['batten'][0]} → kledning {cc['board'][0]}×{cc['board'][1]}"
            f" = {nb(model.info['wall_out'], 0)} mm utenpå massivtreet",
            *[f"  {p}" for p in cladding_parts(model)]]


def solar_parts(model) -> list[str]:
    i, sol = model.info, model.cfg.get("solar")
    if not sol or "solar_kwp" not in i:
        return []
    return [f"Solceller: {sol['count']} × {sol['watt']} W = {nb(i['solar_kwp'], 2)} kWp, stående på "
            f"{'venstre' if sol['wall'] == 'left' else 'høyre'} gavl ({sol['block']})",
            f"Panelfelt {nb((sol['count'] * sol['panel'][0] + (sol['count'] - 1) * sol.get('gap', 20)) / 1000, 2)} × "
            f"{nb(sol['panel'][1] / 1000, 2)} m, underkant {nb(sol['bottom'] / 1000, 2)} m over bakken",
            *[f"I teknisk rom: {e['name']}" for e in sol.get("equipment", [])]]


def cookstove_parts(model) -> list[str]:
    c = model.cookstove
    if not c:
        return []
    return [f"{c['model']} i linje med kjøkkenbenken langs bakveggen, med brannmur bak og mot benken",
            *[f"{label}: {nb(v, 0)} mm (krav {nb(lim, 0)})" for label, v, lim in c["checks"]],
            f"Pipe: {nb(c['pipe_len'], 0)} mm isolert, {nb(c['above_roof'], 0)} mm over takflaten "
            f"({nb(c['ridge_dist'] / 1000, 2)} m fra mønet)"]


def heater_parts(model) -> list[str]:
    h = model.heater
    if not h:
        return []
    return [f"Kasse ute på {h['wall']}, underkant {nb(h['box_bottom'], 0)} mm over bakken",
            f"Eksos peker ned, {nb(h['exhaust_to_opening'], 0)} mm fra nærmeste åpning ({h['nearest_opening']})",
            f"Dieseltank {h['tank']} l i skjermet kasse på bakken, lavere enn varmeren",
            "Inne: " + ", ".join(e["name"] for e in model.cfg["heater"].get("inside", [])) or "–"]


def sauna_parts(model) -> list[str]:
    sa = model.sauna
    if not sa:
        return []
    w, d = sa["inner"]
    return [f"Innvendig {nb(w / 1000, 2)} × {nb(d / 1000, 2)} m, himling {nb(sa['height'] / 1000, 2)} m",
            f"Volum {nb(sa['volume'])} m³ + glass {nb(sa['glass_m2'], 2)} m² → effektivt {nb(sa['eff_volume'])} m³ "
            f"(ovnen: {sa['vrange'][0]}–{sa['vrange'][1]} m³)",
            *[f"{label}: {nb(v, 0)} mm (krav {nb(lim, 0)})" for label, v, lim in sa["checks"] if lim > 0]]


def chimney_parts(model) -> list[str]:
    sa = model.sauna
    if not sa:
        return []
    c = sa["chimney"]
    out = [f"Uisolert røykrør: {nb(c['uninsulated'], 0)} mm (kappes av 1000 mm)",
           f"Isolert pipe: {nb(c['insulated'], 0)} mm",
           f"Utløp {nb(c['above_roof'], 0)} mm over takflaten, {nb(c['above_ridge'], 0)} mm over mønet "
           f"– regel: {c['rule']} ({nb(c['dist_ridge'] / 1000, 2)} m fra mønet)",
           "Sauna kit: 1 pakke (isolert 960 + 455 mm m/hatt)"]
    if c["ext_1000"]:
        out.append(f"Forlengelse 1000 mm: {c['ext_1000']} stk")
    if c["ext_500"]:
        out.append(f"Forlengelse 500 mm: {c['ext_500']} stk")
    return out


def sauna_lines(model) -> list[str]:
    if not model.sauna:
        return []
    return ["", f"Sauna ({model.sauna['stove']}):", *[f"  {p}" for p in sauna_parts(model)],
            "  Pipe:", *[f"    {p}" for p in chimney_parts(model)]]


def quantities(model) -> dict:
    i, cv = model.info, model.covering or {}
    return {"roof_cover_m2": cv.get("cover_m2"), "roof_boards": cv.get("boards"),
            "gutter_m": (model.gutters or {}).get("gutter_m"),
            "cladding_m2": (model.cladding or {}).get("area"),
            "stove": 1 if model.sauna else None, "chimney_kits": 1 if model.sauna else None,
            "solar_package": 1 if model.cfg.get("solar") else None,
            "heater": 1 if model.heater else None, "door": 1,
            "shower": 1 if model.cfg.get("shower") else None, "toilet": 1,
            "cookstove": 1 if model.cookstove else None,
            "fridge": 1 if (getattr(model, "kitchen", None) or {}).get("fridge") else None,
            "finish_wax": round(model.info.get("finish_wax_m2", 0), 1) or None,
            "finish_oil": round(model.info.get("finish_oil_m2", 0), 1) or None,
            "floor_boards": round(model.info.get("floor_boards_m2", 0), 1) or None,
            "air_heaters": len(model.cfg.get("air_heaters", [])) or None,
            "vents": len(model.cfg.get("vents", [])) or None,
            "tiles": round(model.info.get("tiles_m2", 0) * 1.1, 1) or None,
            "deck_boards": round(model.info.get("deck_boards_m2", 0), 1) or None,
            "rubber_floor_m2": round(sum(p.solid.volume for p in model.parts if p.layer == "floor_rubber")
                                     / max(1, next((f["height"] for f in model.cfg.get("fixtures", []) if f.get("layer") == "floor_rubber"), 2)) / 1e6, 1) or None,
            "worktop_m2": round(sum(p.solid.volume for p in model.parts if p.layer == "clt_worktop")
                                / model.cfg.get("kitchen", {}).get("clt", 60) / 1e6, 2) or None,
            "table_top_m2": round(sum(p.solid.volume for p in model.parts if p.layer == "clt_table_top")
                                  / model.cfg.get("kitchen", {}).get("clt", 60) / 1e6, 2) or None,
            "floor_oil_m2": round(i.get("heated_bra_m2", 0) + i.get("loft_floor_m2", 0)
                                  - sum(p.solid.volume for p in model.parts if p.layer == "floor_rubber") / 2 / 1e6, 1)
                            if model.cfg.get("floor", {}).get("oil_color") else None,
            "fronts_m2": round(sum(p.solid.volume for p in model.parts if p.layer == "kitchen_front"
                                   and "front" in p.name.lower()) / model.cfg.get("kitchen", {}).get("front", 19) / 1e6, 1) or None,
            "clt_gross_m2": i.get("clt_gross_m2"), "clt_m3": i.get("clt_m3")}


def products(model) -> list[dict]:
    q = quantities(model)
    out = []
    for p in model.cfg.get("products", []):
        qty = q.get(p.get("quantity"))
        cost = qty * p["price"] if qty and p.get("price") else None
        parts = {"gutters": gutter_parts, "sauna": sauna_parts, "chimney": chimney_parts,
                 "cladding": cladding_parts, "solar": solar_parts, "heater": heater_parts,
                 "cookstove": cookstove_parts}.get(p.get("parts"))
        extra = {"parts_list": parts(model)} if parts else {}
        out.append(dict(p, **extra, qty=round(qty, 1) if qty else None, cost=round(cost, -2) if cost else None))
    return out


def product_lines(prods) -> list[str]:
    if not prods:
        return []
    out = ["", "Valgte produkter:"]
    for p in prods:
        qty = f"{nb(p['qty'])} {p.get('unit', '')}" if p.get("qty") else ""
        cost = f"≈ {nb(p['cost'], 0)} kr" if p.get("cost") else "pris på forespørsel"
        out.append(f"  {p['name']} ({p['supplier']}, {p.get('variant', '')}): {qty}  {cost}")
    return out


def summary(model, clt_lines, board_lines) -> str:
    i, c = model.info, model.cfg["cabin"]
    title = f"{c['name']} – massivtre"
    out = [
        title,
        "=" * len(title),
        f"Utvendig mål (massivtre)   {nb(c['length'], 0)} × {nb(c['width'], 0)} mm",
        f"Utvendig mål (kledning)    {nb(c['length'] + 2 * i['wall_out'], 0)} × {nb(c['width'] + 2 * i['wall_out'], 0)} mm",
        f"BYA (bebygd areal)         {nb(i['bya_m2'])} m²  (volumer + overbygd passasje; takutstikk ≤ 1 m teller ikke)",
        f"BRA (bruksareal)           {nb(i['bra_m2'])} m²  (innside yttervegger; hems og passasje teller ikke)",
        *([f"  oppvarmet                {nb(i['heated_bra_m2'])} m²  (uten uoppvarmet bod med egen inngang – TEK17 kap. 14: ≤ 70 m²)",
           *[f"  uoppvarmet: {u['name']:<12} {nb(u['area'])} m²" for u in model.unheated]] if model.unheated else []),
        *([f"Uterom under tak           {nb(i['outdoor_rooms_m2'])} m²  (Karlsøy: terrasser/verandaer samlet ≤ 30 m²)"]
          if i.get("outdoor_rooms_m2") else []),
        f"Under tak (fotavtrykk)     {nb(i['footprint_m2'])} m²",
        f"  lukkede volumer          {nb(i['enclosed_m2'])} m²",
        f"  overbygd passasje        {nb(i['passage_m2'])} m²  (terrassedekke {nb(i['deck_step'], 0)} mm under gulv inne)",
        f"Innvendig gulvflate        {nb(i['inner_floor_m2'])} m²  (innenfor ytterveggene)",
        f"Takflate i plan            {nb(i['roof_footprint_m2'])} m²  (inkl. utstikk)",
        f"Gulvhøyde                  {nb(i['floor_level'], 0)} mm over bakken",
        f"Gesimshøyde                {nb(i['eave_height'], 0)} mm over bakken",
        f"Mønehøyde                  {nb(i['ridge_height'], 0)} mm over bakken",
        f"Pilarer                    {i['piers']}" + (f" (hvorav {i['open_deck_piers']} for uteterrassen)" if i.get("open_deck_piers") else ""),
        *([f"Åpen uteterrasse           {nb(i['open_deck_m2'])} m², {nb(i['open_deck_height'], 0)} mm over planert terreng"
           + (f" (terreng hevet {nb(i['terrain_raise'], 0)} mm)" if i.get("terrain_raise") else "")
           + (" – teller ikke i BYA, rekkverk ikke påkrevd" if not i.get("railing_required") else " – teller i BYA, rekkverk påkrevd")]
          if i.get("open_deck_m2") else []),
        *([f"  rekkverk                 {nb(model.railing['rail_m'], 1)} m, {model.railing['posts']} stolper, "
           f"{model.railing['slats']} spiler, {nb(model.railing['height'], 0)} mm høyt, åpning {nb(model.railing['opening'], 0)} mm"]
          if model.railing else []),
        *([f"  trapp                    {i['deck_stair_steps']} opptrinn à {nb(i['deck_stair_rise'], 0)} mm, "
           f"inntrinn {nb(i['deck_stair_going'], 0)} mm, {nb(i['deck_stair_run'] / 1000, 2)} m ut"]
          if i.get("deck_stair_steps") else []),
        "",
        "Rom:",
        *[f"  {r['name']:<20} {nb(r['area']):>6} m²" for r in model.rooms],
        f"  {'Sum':<20} {nb(i.get('rooms_m2', 0)):>6} m²",
        *loft_lines(model),
        "",
        *clt_lines,
        "  (brutto for trekanter = omsluttende rektangel; to trekanter kan ofte deles fra samme flate)",
        "",
        *board_lines,
        *covering_lines(model),
        *cladding_lines(model),
        *window_lines(model),
        *sun_lines(model),
        *gutter_lines(model),
        *sauna_lines(model),
        *(["", "Solceller:", *[f"  {p}" for p in solar_parts(model)]] if solar_parts(model) else []),
        *(["", "Dieselvarmer:", *[f"  {p}" for p in heater_parts(model)]] if heater_parts(model) else []),
        *(["", "Vedkomfyr:", *[f"  {p}" for p in cookstove_parts(model)]] if cookstove_parts(model) else []),
        *product_lines(products(model)),
        "",
        "Spenn (tommelfingerregler, ikke beregning):",
        *[f"  {label:<30} {nb(v, 0):>6} mm   grense {nb(lim, 0)} mm  {'OK' if v <= lim else 'OVER'}"
          for label, v, lim in i["checks"]],
    ]
    if model.warnings:
        out += ["", "ADVARSLER:", *[f"  ! {w}" for w in model.warnings]]
    return "\n".join(out)


# ── Images ───────────────────────────────────────────────────────────
def render(model, cfg, out_dir=OUT):
    import pyvista as pv

    pv.OFF_SCREEN = True
    colors = cfg["colors"]
    size = cfg["output"].get("image_size", [1400, 1000])

    meshes = []
    for p in model.parts:
        verts, tris = p.solid.tessellate(2.0, 0.3)
        pts = [(v.X, v.Y, v.Z) for v in verts]
        faces = [n for t in tris for n in (3, *t)]
        mesh = pv.PolyData(pts, faces)
        # Real edges only (element outlines and openings), not the triangulation
        edges = None
        if p.layer.startswith("clt") or p.layer == "glulam":
            edges = mesh.extract_feature_edges(feature_angle=30, boundary_edges=True,
                                               non_manifold_edges=False, manifold_edges=False)
        meshes.append((p.layer, mesh, edges))

    views = cfg["output"]["views"]
    modes = (("utvendig", EXTERIOR_LAYERS, views), ("konstruksjon", STRUCTURE_LAYERS, views),
             ("innvendig", INTERIOR_LAYERS, cfg["output"].get("interior_views", ["iso", "top"])))
    files = []
    for mode, layers, mode_views in modes:
        for view in mode_views:
            pl = pv.Plotter(off_screen=True, window_size=size)
            pl.set_background("white")
            for layer, mesh, edges in meshes:
                if layer in layers:
                    pl.add_mesh(mesh, color=colors.get(layer, "#cccccc"), smooth_shading=False,
                                opacity=0.6 if layer.startswith("glass") else 1.0)
                    if edges is not None:
                        pl.add_mesh(edges, color="#6f5a38", line_width=1.0)
            pos, up = CAMERAS[view]
            pl.camera_position = [pos, (0, 0, 0), up]
            if not view.startswith("iso"):
                pl.enable_parallel_projection()
            pl.reset_camera()
            pl.add_text(f"{mode} – {VIEW_NAMES[view]}", font_size=10, color="black")
            f = out_dir / f"{mode}_{view}.png"
            pl.screenshot(str(f))
            pl.close()
            files.append(f.name)
    return files


# ── OCP viewer ───────────────────────────────────────────────────────
VIEWER_PORT = 3939


def viewer_running(port=VIEWER_PORT) -> bool:
    import socket

    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def show(model, cfg):
    if not viewer_running():
        print(f"\nIngen 3D-viewer kjører på port {VIEWER_PORT}. Start en først:\n"
              "  VS Code: ⌘⇧P → 'OCP CAD Viewer: Open Viewer'\n"
              "  eller i nettleser: .venv/bin/python -m ocp_viewer   (åpne http://127.0.0.1:3939/viewer)")
        return

    from build123d import Color
    from ocp_vscode import Camera, show as ocp_show

    # One group per layer, so the viewer's tree can switch whole layers on/off
    groups = []
    for layer, label in LAYER_LABELS.items():
        solids = []
        for p in model.parts:
            if p.layer == layer:
                s = p.solid
                s.label = p.name
                s.color = Color(cfg["colors"].get(layer, "#cccccc"))
                solids.append(s)
        if solids:
            groups.append(Compound(children=solids, label=label))
    ocp_show(*groups, port=VIEWER_PORT, reset_camera=Camera.RESET)


def register_design(design: str, cfg: dict):
    """web/model/designs.json: the designs the website can switch between."""
    f = WEB / "model" / "designs.json"
    try:
        designs = json.loads(f.read_text())
    except (FileNotFoundError, ValueError):
        designs = {}
    designs[design] = dict(name=cfg.get("design", {}).get("name", cfg["cabin"]["name"]),
                           path="model/" if design == "cabin" else f"model/{design}/")
    designs = {k: v for k, v in designs.items() if (WEB / v["path"] / "cabin.json").exists()}
    f.write_text(json.dumps(designs, ensure_ascii=False, indent=1))


def bust_cache(index: Path):
    """Give app.js/style.css a fresh ?v= so browsers never run a stale copy."""
    import re
    import time

    v = str(int(time.time()))
    html = re.sub(r'(src="app\.js|href="style\.css)(\?v=\d+)?"', rf'\1?v={v}"', index.read_text())
    index.write_text(html)
    app = index.parent / "app.js"
    app.write_text(re.sub(r'(\./(?:environment|wood)\.js)(\?v=\d+)?"', rf'\1?v={v}"', app.read_text()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(Path(__file__).parent / "cabin.toml"))
    ap.add_argument("--show", action="store_true", help="send modellen til OCP CAD Viewer")
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args()

    cfg = load_config(args.config)
    model = build(cfg)
    # Each design gets its own output: cabin.toml → out/ and web/model/ (as before),
    # designs/<name>.toml → out/<name>/ and web/model/<name>/
    design = Path(args.config).stem
    main_design = design == "cabin"
    out = OUT if main_design else OUT / design
    web_model = WEB / "model" if main_design else WEB / "model" / design
    out.mkdir(parents=True, exist_ok=True)

    export_step(Compound([p.solid for p in model.parts]), str(out / "hytta.step"))
    clt_lines = clt_list(model, out / "massivtre_elementer.csv")
    cut, timber, board_lines = board_list(model, out / "limtre.csv")
    text = summary(model, clt_lines, board_lines)
    (out / "sammendrag.txt").write_text(text + "\n")
    print(text)

    plan.floor_plan(model, out / "plantegning.svg")
    web_export.export(model, cut, timber, web_model, LAYER_LABELS, products(model))
    shutil.copy(out / "plantegning.svg", web_model / "plantegning.svg")
    if plan.loft_plan(model, out / "plantegning_hems.svg"):
        shutil.copy(out / "plantegning_hems.svg", web_model / "plantegning_hems.svg")
    else:                                    # no loft: no stale loft plan on the site
        for f in (out / "plantegning_hems.svg", web_model / "plantegning_hems.svg"):
            f.unlink(missing_ok=True)
    register_design(design, cfg)
    bust_cache(WEB / "index.html")
    print(f"\nPlantegning: {out / 'plantegning.svg'}")

    if not args.no_render:
        print("Bilder:", ", ".join(render(model, cfg, out)))
    if args.show:
        show(model, cfg)


if __name__ == "__main__":
    main()
