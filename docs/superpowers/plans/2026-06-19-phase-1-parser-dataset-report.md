# Phase 1 Parser, Dataset, and Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Import the supplied Google My Maps KMZ and produce deterministic normalized datasets and audit reports without starting map rendering.

**Architecture:** A standard-library Python package parses KML from the KMZ into typed records, classifies point placemarks through explicit configuration, resolves itinerary stops and highlighted landmarks, then writes machine-readable and human-readable reports. Rendering, projection, basemap downloads, and poster export remain outside this phase.

**Tech Stack:** Python 3.11+, standard library (`zipfile`, `xml.etree.ElementTree`, `dataclasses`, `json`, `csv`, `argparse`, `unittest`).

## Global Constraints

- Preserve the source KMZ unchanged and accept its path through the CLI.
- Expect 57 Placemark, 54 Point, 3 LineString, and 7 folders for the supplied file.
- Use Italian canonical categories: `pernottamento`, `parco`, `trekking`, `viewpoint`, `scenic_drive`, `citta`.
- Preserve all source placemarks even when graphical duplicates are detected.
- Produce no SVG, PDF, PNG, basemap, hillshade, or other rendering artifact in Phase 1.
- Record whether stop and landmark coordinates come from `kmz` or `config`.
- Keep the user's uncommitted specification changes and the corrected factual count of 7 National Parks plus Monument Valley Tribal Park.

---

### Task 1: Typed KMZ Parser

**Files:**
- Create: `usa_ovest/__init__.py`
- Create: `usa_ovest/models.py`
- Create: `usa_ovest/kmz_parser.py`
- Create: `tests/__init__.py`
- Create: `tests/helpers.py`
- Test: `tests/test_kmz_parser.py`

**Interfaces:**
- Consumes: `parse_kmz(path: Path) -> ParsedKml`.
- Produces: immutable `Coordinate`, `Placemark`, and `ParsedKml` dataclasses used by every later task.

- [ ] **Step 1: Write failing parser tests**

```python
def test_parse_kmz_preserves_document_order_and_folder(tmp_path):
    kmz = write_test_kmz(tmp_path, point_count=1, line_count=1)
    parsed = parse_kmz(kmz)
    assert [item.id for item in parsed.placemarks] == ["pm-001", "pm-002"]
    assert parsed.placemarks[0].folder == "Hotel"
    assert parsed.placemarks[0].geometry_type == "Point"
    assert parsed.placemarks[1].geometry_type == "LineString"

def test_parse_kmz_rejects_missing_kml(tmp_path):
    kmz = write_empty_zip(tmp_path)
    with self.assertRaisesRegex(KmzParseError, "KML"):
        parse_kmz(kmz)
```

- [ ] **Step 2: Run tests and verify the expected failure**

Run: `python -m unittest tests.test_kmz_parser -v`
Expected: FAIL because `usa_ovest.kmz_parser` does not exist.

- [ ] **Step 3: Implement typed parsing**

```python
@dataclass(frozen=True)
class Coordinate:
    longitude: float
    latitude: float
    altitude: float | None = None

@dataclass(frozen=True)
class Placemark:
    id: str
    source_index: int
    name: str
    folder: str | None
    description: str | None
    style_url: str | None
    geometry_type: Literal["Point", "LineString"]
    coordinates: tuple[Coordinate, ...]

@dataclass(frozen=True)
class ParsedKml:
    document_name: str | None
    folders: tuple[str, ...]
    placemarks: tuple[Placemark, ...]
```

Open the KMZ with `zipfile.ZipFile`, select `doc.kml` or the sole `.kml` entry,
walk nested `Document` and `Folder` containers in source order, parse KML 2.2
Point and LineString coordinate tuples, validate longitude and latitude ranges,
and raise `KmzParseError` for missing, malformed, empty, or unsupported geometry.

- [ ] **Step 4: Run parser tests**

Run: `python -m unittest tests.test_kmz_parser -v`
Expected: all parser tests PASS.

- [ ] **Step 5: Commit the parser**

```bash
git add usa_ovest tests
git commit -m "feat: parse KMZ placemarks and routes"
```

### Task 2: Configuration, Classification, and Duplicate Detection

**Files:**
- Create: `config/trip.json`
- Create: `usa_ovest/config.py`
- Create: `usa_ovest/classification.py`
- Test: `tests/test_classification.py`

**Interfaces:**
- Consumes: `TripConfig`, `Placemark` records from Task 1.
- Produces: `ClassifiedPlacemark` with `category`, `duplicate_group`, and `classification_source`.

- [ ] **Step 1: Write failing precedence and duplicate tests**

```python
def test_folder_category_precedes_name_rules():
    result = classify_placemarks((point("Las Vegas", folder="Hotel"),), config())
    assert result[0].category == "pernottamento"
    assert result[0].classification_source == "folder:Hotel"

def test_nearby_points_share_duplicate_group():
    items = (point("A", lon=-118.0, lat=34.0), point("B", lon=-118.0001, lat=34.0001))
    result = classify_placemarks(items, config(), duplicate_radius_m=75)
    assert result[0].duplicate_group == result[1].duplicate_group
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m unittest tests.test_classification -v`
Expected: FAIL because classification interfaces do not exist.

- [ ] **Step 3: Implement configuration and classification**

`config/trip.json` must encode exact folder rules for Hotel, Parchi, Trekking,
and Scenic Drive; explicit normalized-name overrides for cities, parks, route
features, and viewpoints; the 16 ordered stops; the 9 highlighted landmarks;
and the supplied dated timeline entries. Use Unicode casefolding and accent
removal for matching. Folder rules take precedence, then exact name overrides,
then keyword rules, with `viewpoint` as the explicit final point fallback.

Assign duplicate groups deterministically in source order using haversine distance
within 75 metres. Do not remove any record. LineString placemarks have category
`route` and are excluded from the six point-category totals.

- [ ] **Step 4: Run classification tests**

Run: `python -m unittest tests.test_classification -v`
Expected: all classification tests PASS.

- [ ] **Step 5: Commit classification**

```bash
git add config usa_ovest tests/test_classification.py
git commit -m "feat: classify KMZ points deterministically"
```

### Task 3: Normalized Trip Dataset

**Files:**
- Create: `usa_ovest/dataset.py`
- Test: `tests/test_dataset.py`

**Interfaces:**
- Consumes: `ParsedKml`, tuple of `ClassifiedPlacemark`, and `TripConfig`.
- Produces: `TripDataset`, `ResolvedStop`, and `ResolvedHighlight` through `build_dataset(parsed, classified, config) -> TripDataset`.

- [ ] **Step 1: Write failing resolution tests**

```python
def test_stop_prefers_matching_kmz_point():
    dataset = build_dataset(parsed_with(point("Los Angeles")), classified, config())
    assert dataset.stops[0].coordinate_source == "kmz"
    assert dataset.stops[0].source_placemark_id == "pm-001"

def test_missing_stop_uses_documented_config_coordinate():
    dataset = build_dataset(parsed_without("Kingman"), classified, config())
    kingman = dataset.stops[2]
    assert kingman.name == "Kingman"
    assert kingman.coordinate_source == "config"
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m unittest tests.test_dataset -v`
Expected: FAIL because `build_dataset` does not exist.

- [ ] **Step 3: Implement dataset resolution**

Resolve source names by normalized exact match in configured priority order.
Use the first matching source placemark deterministically; use configured fallback
coordinates only when no source name matches. Preserve repeated Los Angeles as
two ordered stops with the same source coordinate. Allow timeline dates to be
null for Kingman and Bridgeport / Lee Vining because no exact date was supplied.

Resolve Bixby Bridge and McWay Falls from their KMZ placemarks. Resolve Golden
Gate Bridge, Alcatraz, Horseshoe Bend, Antelope Canyon, Sphere Las Vegas, Half
Dome, and General Sherman Tree from explicit documented config coordinates unless
a configured KMZ alias is present. Validate that there are exactly 16 stops and
9 highlighted landmarks and that all coordinates lie in the western USA bounds.

- [ ] **Step 4: Run dataset tests**

Run: `python -m unittest tests.test_dataset -v`
Expected: all dataset tests PASS.

- [ ] **Step 5: Commit the normalized dataset builder**

```bash
git add usa_ovest/dataset.py tests/test_dataset.py config/trip.json
git commit -m "feat: resolve itinerary and landmark datasets"
```

### Task 4: Dataset Writers, Audit Report, and CLI

**Files:**
- Create: `usa_ovest/reporting.py`
- Create: `usa_ovest/cli.py`
- Create: `usa_ovest/__main__.py`
- Create: `README.md`
- Test: `tests/test_reporting.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `TripDataset`.
- Produces: `write_reports(dataset, output_dir) -> tuple[Path, ...]` and CLI exit code `0` on success.

- [ ] **Step 1: Write failing report tests**

```python
def test_write_reports_creates_phase_one_contract(tmp_path):
    paths = write_reports(sample_dataset(), tmp_path)
    assert {path.name for path in paths} == {
        "dataset.json", "points.csv", "routes.geojson", "stops.csv",
        "highlights.csv", "summary.json", "report.md",
    }

def test_summary_exposes_source_counts(tmp_path):
    write_reports(sample_dataset(), tmp_path)
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["counts"]["placemarks"] == 57
    assert summary["counts"]["points"] == 54
    assert summary["counts"]["line_strings"] == 3
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m unittest tests.test_reporting tests.test_cli -v`
Expected: FAIL because report and CLI modules do not exist.

- [ ] **Step 3: Implement deterministic writers and command entry point**

Write UTF-8 JSON with sorted keys and stable indentation, CSV with explicit
headers, and valid GeoJSON FeatureCollection routes. `dataset.json` contains all
placemarks and resolved editorial entities. `report.md` lists source counts,
category counts, duplicate groups, coordinate fallbacks, dated timeline entries,
and validation warnings. Do not include rendering instructions or artifacts.

Expose:

```text
python -m usa_ovest --kmz PATH --config config/trip.json --output output/data
```

Return exit code 2 with a concise stderr message for invalid KMZ, config, or
dataset validation. Document the exact command and output contract in README.

- [ ] **Step 4: Run report and CLI tests**

Run: `python -m unittest tests.test_reporting tests.test_cli -v`
Expected: all report and CLI tests PASS.

- [ ] **Step 5: Commit report generation**

```bash
git add usa_ovest README.md tests/test_reporting.py tests/test_cli.py
git commit -m "feat: generate phase one datasets and audit report"
```

### Task 5: Real KMZ Acceptance Verification

**Files:**
- Modify only if validation finds a Phase 1 defect: files created in Tasks 1-4.
- Generate, do not commit: `output/data/*`.

**Interfaces:**
- Consumes: `C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz`.
- Produces: verified Phase 1 datasets and report in `output/data`.

- [ ] **Step 1: Run the full automated suite**

Run: `python -m unittest discover -s tests -v`
Expected: all tests PASS.

- [ ] **Step 2: Generate the real dataset**

Run: `python -m usa_ovest --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" --config config/trip.json --output output/data`
Expected: exit code 0 and seven output paths listed.

- [ ] **Step 3: Verify acceptance invariants**

Run: `python -m usa_ovest --kmz "C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz" --config config/trip.json --output output/data --verify-only`
Expected: `57 placemarks, 54 points, 3 routes, 16 stops, 9 highlights` and exit code 0.

- [ ] **Step 4: Inspect generated reports**

Confirm that category totals sum to 54, all fallback coordinates are named,
all three route features contain at least two coordinate pairs, the timeline
contains the 14 supplied dated entries, and `report.md` contains no unresolved
errors. Record any non-blocking ambiguous classification as a warning.

- [ ] **Step 5: Run repository hygiene checks**

Run: `git diff --check` and `git status --short`
Expected: no whitespace errors; only intended source, test, documentation, and
user specification changes are present. Generated `output/` files stay ignored.
