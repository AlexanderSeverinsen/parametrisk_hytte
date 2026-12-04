"""All layers in one place: Norwegian label, group in the website's layer panel, and tags.

Every part the model adds must use a layer listed here – `build()` warns otherwise.
The OCP viewer, the PNG renders and the website (views and layer panel) all read
this table, so a new layer only has to be added once (plus a colour in cabin.toml).

Tags:
  structure – shown in the "konstruksjon" views
  outside   – roof covering and cladding: hidden in the interior views
  loft      – hems floor: hidden in "innvendig", shown in "med hems"
  base      – shown in "gulv og fundament"
  electrical, water – shown in "tekniske installasjoner" (with walls/floors see-through for
                      context), together with the diesel heater
"""

LAYERS = {
    # Konstruksjon
    "foundation":        ("Fundament", "Konstruksjon", {"structure", "base"}),
    "glulam":            ("Limtre", "Konstruksjon", {"structure", "base"}),
    "clt_floor":         ("Gulv (massivtre)", "Konstruksjon", {"structure", "base"}),
    "clt_wall":          ("Yttervegger (massivtre)", "Konstruksjon", {"structure"}),
    "clt_interior":      ("Innervegger (massivtre)", "Konstruksjon", {"structure"}),
    "clt_loft":          ("Hems (massivtre)", "Konstruksjon", {"structure", "loft"}),
    "clt_joinery":       ("Trapp (massivtre)", "Konstruksjon", {"structure"}),
    # Tak
    "clt_roof":          ("Tak (massivtre)", "Tak", {"structure", "outside"}),
    "roof_insulation":   ("Takisolasjon", "Tak", {"outside"}),
    "roof_underlay":     ("Undertak", "Tak", {"outside"}),
    "roof_battens":      ("Sløyfer og lekter", "Tak", {"outside"}),
    "roof_boards":       ("Takbord", "Tak", {"outside"}),
    "roof_trim":         ("Vindski, møne- og forkantbord", "Tak", {"outside"}),
    "gutter":            ("Takrenner og nedløp", "Tak", {"outside"}),
    # Fasade
    "wall_membrane":     ("Vindsperre", "Fasade", {"outside"}),
    "wall_battens":      ("Sløyfer og spikerslag (vegg)", "Fasade", {"outside"}),
    "cladding":          ("Kledning", "Fasade", {"outside"}),
    "cladding_flashing": ("Endebeslag (sort)", "Fasade", {"outside"}),
    "solar":             ("Solcellepaneler", "Energi", {"outside", "electrical"}),
    "solar_mount":       ("Skinner og beslag (solceller)", "Energi", {"outside", "electrical"}),
    # Vinduer og dører
    "glass":             ("Vinduer (glass)", "Vinduer og dører", set()),
    "window_frame":      ("Vinduer (karm og ramme)", "Vinduer og dører", set()),
    "window_trim":       ("Vindusforinger", "Vinduer og dører", {"outside"}),
    "window_sill":       ("Vannbrett", "Vinduer og dører", {"outside"}),
    "door":              ("Dører", "Vinduer og dører", set()),
    "door_frame":        ("Karmer og foringer", "Vinduer og dører", set()),
    "door_hardware":     ("Håndtak, hengsler og knapper", "Vinduer og dører", set()),
    "glass_smoke":       ("Røkfarget glass", "Vinduer og dører", set()),
    # Interiør og bad
    "floor_boards":      ("Gulvbord (heltre gran)", "Interiør", set()),
    "floor_rubber":      ("Gummigulv (gang)", "Interiør", set()),
    "clt_furniture":     ("Møbler i massivtre (øy, bokhylle, senger)", "Interiør", set()),
    "textile":           ("Madrasser og puter", "Interiør", set()),
    "furniture":         ("Møbler", "Interiør", set()),
    "toilet":            ("Toalett", "Bad", {"water"}),
    "shower":            ("Dusj", "Bad", set()),
    "shower_detail":     ("Bøtte og slange", "Bad", set()),
    # Kjøkken og varme
    "clt_kitchen":       ("Kjøkken (massivtre 60 mm)", "Kjøkken", set()),
    "clt_worktop":       ("Benkeplate (massivtre, hvit voks + TopOil)", "Kjøkken", set()),
    "clt_table_top":     ("Spisebordplate (massivtre, sort voks + TopOil)", "Kjøkken", set()),
    "kitchen_front":     ("Kjøkkenfronter", "Kjøkken", set()),
    "kitchen_appliance": ("Vask, kokeplate, beslag", "Kjøkken", set()),
    "hob_detail":        ("Gasstopp: støpejernsrister og brennerlokk", "Kjøkken", set()),
    "fridge":            ("Kjøleskap", "Kjøkken", set()),
    "tiles":             ("Fliser (pariserfliser)", "Kjøkken", set()),
    "cookstove":         ("Vedkomfyr", "Varme", set()),
    "cookstove_hob":     ("Komfyr: kokeplate og beslag", "Varme", set()),
    "floor_plate":       ("Gulvplate (ubrennbar)", "Varme", set()),
    "firewall":          ("Brannmur", "Varme", set()),
    "firewall_plate":    ("Brannplate (sort, ventilert)", "Varme", set()),
    "heater":            ("Dieselvarmer (kasse, eksos)", "Varme", set()),
    "heater_unit":       ("Varmeenhet", "Varme", set()),
    "heater_vent":       ("Varmluft/returluft", "Varme", set()),
    "heater_tank":       ("Dieseltank", "Varme", set()),
    "heater_inside":     ("Styring (termostat, modem, DC-DC)", "Varme", set()),
    # Vann, sauna, energi
    "water":             ("Vann (tank, pumpe, rør)", "Vann og avløp", {"water"}),
    "biomottak":         ("Avløp og biomottak", "Vann og avløp", {"water"}),
    "drain_grey":        ("Gråvann (avløp og renseanlegg)", "Vann og avløp", {"water"}),
    "sauna_lining":      ("Innerkledning og himling sauna", "Sauna", set()),
    "stove":             ("Badstuovn", "Sauna", set()),
    "chimney":           ("Pipe", "Sauna", set()),
    "sauna_vent":        ("Ventiler sauna", "Sauna", set()),
    "solar_equipment":   ("Inverter og batteri", "Energi", {"electrical"}),
    "electrical":        ("El: teknisk skap og kabelrør", "Energi", {"electrical"}),
    "cable":             ("Kabler", "Energi", {"electrical"}),
    "cable_pos":         ("Kabler (pluss)", "Energi", {"electrical"}),
    "lighting":          ("Lys (spotter)", "Energi", {"electrical"}),
    "air_heater":        ("Solventilator (ramme)", "Ventilasjon", {"outside"}),
    "air_heater_glass":  ("Solventilator (solfanger og solcelle)", "Ventilasjon", {"outside"}),
    "air_vent":          ("Ventilasjonskanal og innerventil", "Ventilasjon", set()),
    # Uteområde
    "deck":              ("Terrassedekke", "Uteområde", {"structure", "base"}),
    "railing":           ("Rekkverk og trapp", "Uteområde", {"structure"}),
    "terrain":           ("Planert terreng", "Uteområde", {"structure"}),
    "firewood":          ("Ved", "Uteområde", set()),
    "generator":         ("Aggregat", "Energi", {"electrical"}),
}

LAYER_LABELS = {k: v[0] for k, v in LAYERS.items()}
GROUPS = ["Konstruksjon", "Tak", "Fasade", "Vinduer og dører", "Interiør", "Bad", "Kjøkken", "Varme",
          "Vann og avløp", "Sauna", "Energi", "Ventilasjon", "Uteområde"]
assert {v[1] for v in LAYERS.values()} <= set(GROUPS), "ukjent gruppe i LAYERS"


def tagged(tag):
    return {k for k, (_, _, tags) in LAYERS.items() if tag in tags}


EXTERIOR_LAYERS = set(LAYERS)
STRUCTURE_LAYERS = tagged("structure")
INTERIOR_LAYERS = EXTERIOR_LAYERS - tagged("outside") - tagged("loft")
LOFT_LAYERS = EXTERIOR_LAYERS - tagged("outside")
BASE_LAYERS = tagged("base")
ELECTRICAL_LAYERS = tagged("electrical")
WATER_LAYERS = tagged("water")
HEATING_LAYERS = {"heater", "heater_unit", "heater_vent", "heater_tank", "heater_inside",
                  "air_heater", "air_heater_glass", "air_vent"}   # varme og ventilasjon
APPLIANCE_LAYERS = {"fridge", "kitchen_appliance", "hob_detail", "cookstove", "cookstove_hob", "chimney"}
TECH_LAYERS = ELECTRICAL_LAYERS | WATER_LAYERS | HEATING_LAYERS | APPLIANCE_LAYERS   # «Tekniske installasjoner»
# Shown see-through in the "Elektrisk" view, so the installation can be read in its context
GHOST_LAYERS = {"clt_floor", "clt_wall", "clt_interior", "clt_roof", "clt_loft", "foundation", "deck"}


def web_layers() -> dict:
    """Views and layer groups for the website (cabin.json)."""
    return {
        "presets": {"exterior": None, "interior": sorted(INTERIOR_LAYERS), "loft": sorted(LOFT_LAYERS),
                    "framing": sorted(STRUCTURE_LAYERS - {"railing", "terrain"}), "base": sorted(BASE_LAYERS),
                    "technical": sorted(TECH_LAYERS | GHOST_LAYERS),
                    "interior_open": sorted(INTERIOR_LAYERS)},
        "ghosts": {"technical": sorted(GHOST_LAYERS), "interior_open": sorted({"clt_interior", "clt_wall", "glulam", "glass", "glass_smoke",
                                                      "window_frame", "window_trim", "window_sill",
                                                      "door", "door_frame", "door_hardware"} & INTERIOR_LAYERS)},
        "groups": [[g, [k for k, v in LAYERS.items() if v[1] == g]] for g in GROUPS],
    }
