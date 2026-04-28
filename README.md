# Find My Location Logger

Kleines Python-CLI zum regelmaessigen Abfragen von Apple Find My ueber `pyicloud` und zum Protokollieren von Geraetestandorten in eine CSV.

## Features

- periodisches Polling auf festem Intervall
- optionales Filtern auf bestimmte Geraetenamen
- CSV-Logging mit UTC-Zeitstempel, Koordinaten, Adresse und Akkustatus
- 2FA-Unterstuetzung mit Auswahl von Trusted Devices
- `--iterations` fuer Tests, Cronjobs oder einmalige Runs

## Setup

```bash
cd /Users/harishalilovic/findmy-location-logger
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

## Nutzung

```bash
findmy-location-logger \
  --apple-id "deine-apple-id@example.com" \
  --password "$APPLE_PASSWORD" \
  --interval-minutes 5 \
  --output ./findmy_locations.csv
```

Optional nur bestimmte Geraete tracken:

```bash
findmy-location-logger \
  --apple-id "deine-apple-id@example.com" \
  --password "$APPLE_PASSWORD" \
  --device-name "CarPhone 1" \
  --device-name "CarPhone 2"
```

Wenn 2FA aktiv ist, zuerst einen Code an ein Trusted Device senden:

```bash
findmy-location-logger \
  --apple-id "deine-apple-id@example.com" \
  --password "$APPLE_PASSWORD" \
  --trusted-device-index 0
```

Danach denselben Befehl mit Code erneut starten:

```bash
findmy-location-logger \
  --apple-id "deine-apple-id@example.com" \
  --password "$APPLE_PASSWORD" \
  --trusted-device-index 0 \
  --2fa-code 123456
```

## Entwicklung

```bash
pytest -q
```
