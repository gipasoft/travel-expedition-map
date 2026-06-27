# USA Ovest Expedition Map

Pipeline Python per trasformare il KMZ Google My Maps del viaggio "USA Ovest -
Ottobre 2026" in dataset verificabili, mappa tecnica e poster A2 in stile
expedition map.

## Requirements

- Python 3.11 or newer
- No runtime third-party Python packages
- Edge or Chrome installed for the preferred high-resolution poster PNG/PDF
  renderer

The project can still generate poster PNG/PDF files without a browser by using
the built-in legacy renderer with `--no-browser-render`.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Validate The KMZ

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --verify-only
```

Expected invariant for the current trip:

```text
57 placemarks, 54 points, 3 routes, 16 stops, 9 highlights
```

## Generate Dataset Reports

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data
```

The command writes:

- `dataset.json`: normalized source and editorial dataset
- `points.csv`: classified Point placemarks
- `routes.geojson`: LineString route placemarks
- `stops.csv`: 16 ordered itinerary stops
- `highlights.csv`: 9 highlighted landmarks
- `summary.json`: counts, fallbacks, duplicates, and warnings
- `report.md`: human-readable audit report

## Generate Technical Map

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --technical-map `
  --geodata-cache data\cache\natural-earth `
  --map-output output
```

On first run, the command downloads Natural Earth datasets into
`data/cache/natural-earth`. It writes:

- `output/map-technical.svg`
- `output/map-technical.pdf`
- `output/map-technical.png`

## Generate Expedition Poster

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --poster-map `
  --geodata-cache data\cache\natural-earth `
  --photos-cache assets\photos `
  --map-output output
```

The poster is an A2 landscape layout, 594 x 420 mm, with embedded fonts and
landmark photos. It writes:

- `output/map-poster.svg`
- `output/map-poster.pdf`
- `output/map-poster.png`

By default, PNG/PDF poster rendering uses headless Edge/Chrome for the best
fidelity. If no browser is found, or if the browser render fails, the CLI falls
back to the legacy Python writer and prints a warning. To force the legacy path:

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --poster-map `
  --geodata-cache data\cache\natural-earth `
  --map-output output `
  --no-browser-render
```

Use both `--technical-map` and `--poster-map` to generate all map outputs in one
run.

## Generate Poster On The Supplied Map

To use the supplied illustrated map as the final graphic base and overlay the
real KMZ route and numbered stops:

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --background-poster `
  --map-output output
```

This writes:

- `output/map-background-poster.svg`
- `output/map-background-poster.pdf`
- `output/map-background-poster.png`

The default background image is `assets/basemap/mappa-senza-percorso.png`. To
use another raster base:

```powershell
python -m usa_ovest `
  --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" `
  --config config\trip.json `
  --output output\data `
  --background-poster `
  --background-image "C:\path\to\map.png" `
  --map-output output
```

The SVG is the master output: it embeds the PNG background and draws the route
as editable SVG paths. The PNG fallback is generated directly from the raster
background with the route and stop medallions painted on top.

## Assets And Caches

- Fonts are committed under `assets/fonts/` and embedded into the SVG.
- The supplied illustrated map is committed under
  `assets/basemap/mappa-senza-percorso.png`.
- Photo metadata and licenses live in `assets/photos/manifest.json` and
  `assets/photos/CREDITS.md`.
- Landmark photos are cached in `assets/photos/`; missing files are downloaded
  from the manifest when generating the poster.
- Natural Earth zip files are cached in `data/cache/natural-earth/`.
- Generated outputs live under `output/`.

`assets/photos/*.jpg`, `data/cache/`, and `output/` are local/generated assets
and are not required to be committed for normal development.

## Notes

The poster currently uses the editorial summary "22 giorni", "circa 5000 km",
"4 stati", "21 pernottamenti", and "8 National Parks + Monument Valley Tribal
Park". The route geometry and stop ordering come from the KMZ/config pipeline;
the base graphic can be changed later without changing those data contracts.
