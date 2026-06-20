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

## Generate the Phase 2 technical map

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --technical-map `
  --geodata-cache data\cache\natural-earth `
  --map-output output
```

The command downloads and caches the required Natural Earth datasets on first
run, reprojects the basemap, KMZ routes, stops, and highlights to EPSG:5070, and
writes:

- `output/map-technical.svg`;
- `output/map-technical.pdf`;
- `output/map-technical.png`.

The technical map is intentionally plain: state boundaries, Pacific coastline,
lakes, rivers, major cities, route LineStrings, numbered stops, and highlights
only. Artistic styling, sidebar layout, and final poster composition remain out
of scope for Phase 2.

## Generate the Phase 3 expedition poster

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --poster-map `
  --geodata-cache data\cache\natural-earth `
  --map-output output
```

The Phase 3 poster keeps the Phase 2 geographic foundation, projection, KMZ
routes, stops, and highlights, then builds an A2 landscape editorial layout
with a parchment background, route hierarchy, sidebar statistics, legend, and
timeline. It writes:

- `output/map-poster.svg`;
- `output/map-poster.pdf`;
- `output/map-poster.png`.

Use both `--technical-map` and `--poster-map` in the same command to generate
the Phase 2 technical map and Phase 3 poster together.
