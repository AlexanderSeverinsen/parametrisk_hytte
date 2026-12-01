# Hytta – massivtre (CLT)

Parametrisk hyttemodell i [build123d](https://build123d.readthedocs.io), bygget i
massivtre fra Splitkon. **Alle innstillinger ligger i `cabin.toml`.** Endre et tall
og bygg på nytt.

## Bygg

    .venv/bin/python build.py --show       # alt + send til OCP-vieweren i VS Code
    .venv/bin/python build.py --no-render  # raskere, uten bilder

`out/` inneholder:

| fil | innhold |
|---|---|
| `sammendrag.txt` | mål, høyder, rom, massivtre-mengder, spenn, advarsler |
| `massivtre_elementer.csv` | alle CLT-elementer: tykkelse, størrelse, brutto/netto m², m³ (til tilbud) |
| `limtre.csv` | dragere og mønebjelke |
| `plantegning.svg` | plantegning med rom, arealer, møbler og mål (åpnes i nettleser) |
| `utvendig_*.png`, `konstruksjon_*.png`, `innvendig_*.png` | bilder |
| `hytta.step` | 3D-modell for andre CAD-programmer |

Hvert massivtre-element kontrolleres mot transportgrensen i `[transport]` (2,4 × 12 m).

## 3D-viewer

1. VS Code: ⌘⇧P → **OCP CAD Viewer: Open Viewer**
2. `.venv/bin/python build.py --show`

## Nettsted (three.js)

`build.py` oppdaterer `web/model/` automatisk. Lokalt:

    .venv/bin/python -m http.server 8000 -d web

og åpne http://127.0.0.1:8000 (`?view=interior`, `?view=framing`, `?view=base`).

## Filer

- `cabin.toml`: alle mål og innstillinger
- `model/`: geometri, én fil per bygningsdel – `build()` i `__init__.py` setter det sammen
  - `core.py`: config, datastrukturer, lag og felles hjelpefunksjoner
  - `layout.py`: planløsning fra config (innervegger, dører, rom – uten geometri)
  - `foundation.py`, `walls.py`, `openings.py` (vinduer, dører, foringer), `interior.py`, `roof.py`,
    `cladding.py`, `loft.py`, `sauna.py`, `kitchen.py`, `utilities.py` (vann, dusj, dieselvarmer), `checks.py`
- `plan.py`: plantegning (SVG)
- `build.py`: lister, sammendrag, bilder, OCP-viewer
- `web_export.py`, `web/`: nettsted

## Oppsett fra bunnen

Krever Python 3.10–3.13 (build123d finnes ikke for 3.14+ ennå):

    python3.13 -m venv .venv
    .venv/bin/pip install -r requirements.txt
