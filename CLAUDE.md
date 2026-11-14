# GR0ND

Open-source Python-platform om kabels en leidingen in de Nederlandse bodem te tonen en te ontwerpen.

## Starten
- Lokaal: `uv run python main.py` (demo-modus zonder database en login, opent de browser).
- Tests: `uv run pytest -q`. Lint: `uv run ruff check . && uv run ruff format .`
- DB-tests draaien alleen met `GR0ND_TEST_DATABASE_URL` (PostgreSQL met PostGIS).

## Structuur (bewust weinig bestanden)
- `gr0nd/app.py` instellingen, routes, lokale start. `gr0nd/kaart.py` tracé, grondlagen, 0-zicht.
- `gr0nd/ontwerp.py` leidingtypen, controles, checklist. `gr0nd/database.py`, `gebruikers.py`, `beheer.py`.
- `gr0nd/omgeving.py` echte bovengrond (BGT), kruisingen, percelen. `gr0nd/klic.py` KLIC en proefsleuven.
- `gr0nd/projectdata.py` open data per projectgebied (één regel per bron). `gr0nd/export.py` KML en DXF.
- Kruisingsregels, boorprofiel en kasttypen staan in `ontwerp.py`. Eisen en status: `docs/eisen-opdrachtgever.md`.
- `gr0nd/static/` intro, login, kaart (`kaart.js`), analyse en eigen data (`analyse.js`), 3D-blok (`blok.js`).
- `docs/` onderzoek (export, stations en kabels, layout).

## Regels
- Modern Python, één functie doet één ding, classes waar het past, Nederlandse namen en meldingen.
- Coördinaten: RD + NAP (EPSG:7415) in meters. In het 0-zicht: u haaks op tracé, diepte positief naar beneden.
- Grondlagen zijn VOORBEELDDATA; bovengrond komt uit de BGT (anders voorbeeld). Aannames en voorbeeldwaarden altijd labelen.
- Tests halen geen data van buiten (`GR0ND_BGT=0` in `tests/conftest.py`).
- Niet doen: eigen 3D-formaat (zie docs/export-onderzoek.md), betaalde diensten aanmaken zonder akkoord.
