# USA Ovest Expedition Map

Phase 1 imports the Google My Maps KMZ and creates normalized datasets and audit
reports. It deliberately does not render the map.

## Requirements

- Python 3.11 or newer
- No third-party packages

## Generate the Phase 1 dataset

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data
```

The command writes:

- `dataset.json`: complete normalized source and editorial dataset;
- `points.csv`: all classified Point placemarks;
- `routes.geojson`: all LineString placemarks;
- `stops.csv`: 16 ordered itinerary stops;
- `highlights.csv`: 9 highlighted landmarks;
- `summary.json`: counts, duplicates, fallbacks, and warnings;
- `report.md`: human-readable audit report.

Validate without writing files:

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --verify-only
```

Run all tests with `python -m unittest discover -s tests -v`.
