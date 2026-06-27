from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .assets_fetch import build_photo_data_uris
from .background_poster import DEFAULT_BACKGROUND, write_background_poster
from .classification import classify_placemarks
from .config import ConfigError, load_config
from .dataset import DatasetError, TripDataset, build_dataset
from .geodata import download_natural_earth, load_natural_earth
from .kmz_parser import KmzParseError, parse_kmz
from .poster_map import write_poster_browser, write_poster_map
from .render_browser import find_browser
from .reporting import write_reports
from .technical_map import write_technical_map

MANIFEST_PATH = Path(__file__).resolve().parent.parent / "assets/photos/manifest.json"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare USA West KMZ datasets and audit reports.")
    parser.add_argument("--kmz", type=Path, required=True, help="Source Google My Maps KMZ")
    parser.add_argument("--config", type=Path, required=True, help="Trip configuration JSON")
    parser.add_argument("--output", type=Path, required=True, help="Output dataset directory")
    parser.add_argument(
        "--technical-map",
        action="store_true",
        help="Generate Phase 2 technical SVG/PDF/PNG map outputs",
    )
    parser.add_argument(
        "--poster-map",
        action="store_true",
        help="Generate Phase 3 A2 expedition poster SVG/PDF/PNG map outputs",
    )
    parser.add_argument(
        "--background-poster",
        action="store_true",
        help="Generate SVG/PDF/PNG poster by overlaying the real route on the supplied raster map",
    )
    parser.add_argument(
        "--background-image",
        type=Path,
        default=DEFAULT_BACKGROUND,
        help="Raster map image used by --background-poster",
    )
    parser.add_argument(
        "--geodata-cache",
        type=Path,
        default=Path("data/cache/natural-earth"),
        help="Natural Earth download cache directory",
    )
    parser.add_argument(
        "--map-output",
        type=Path,
        help="Directory for map-technical.svg/pdf/png; defaults to the dataset output parent",
    )
    parser.add_argument(
        "--photos-cache",
        type=Path,
        default=Path("assets/photos"),
        help="Directory for cached landmark photo files",
    )
    parser.add_argument(
        "--no-browser-render",
        action="store_true",
        help="Force the legacy in-Python poster PNG/PDF writer instead of headless browser",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Validate and print source invariants without writing files",
    )
    return parser


def _invariant_line(dataset: TripDataset) -> str:
    points = sum(item.placemark.geometry_type == "Point" for item in dataset.placemarks)
    routes = sum(item.placemark.geometry_type == "LineString" for item in dataset.placemarks)
    return (
        f"{len(dataset.placemarks)} placemarks, {points} points, {routes} routes, "
        f"{len(dataset.stops)} stops, {len(dataset.highlights)} highlights"
    )


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        parsed = parse_kmz(arguments.kmz)
        config = load_config(arguments.config)
        classified = classify_placemarks(parsed.placemarks, config)
        dataset = build_dataset(parsed, classified, config)
        if arguments.verify_only:
            print(_invariant_line(dataset))
            return 0
        paths = write_reports(dataset, arguments.output)
        technical_paths = ()
        poster_paths = ()
        background_paths = ()
        map_output = arguments.map_output or arguments.output.parent
        if arguments.technical_map or arguments.poster_map:
            geodata_paths = download_natural_earth(arguments.geodata_cache)
            geodata = load_natural_earth(geodata_paths)
            if arguments.technical_map:
                technical_paths = write_technical_map(dataset, geodata, map_output)
            if arguments.poster_map:
                try:
                    photos = build_photo_data_uris(MANIFEST_PATH, arguments.photos_cache)
                except Exception as photo_error:
                    print(f"Warning: could not load photos: {photo_error}", file=sys.stderr)
                    photos = {}
                browser = None if arguments.no_browser_render else find_browser()
                if browser is not None:
                    try:
                        poster_paths = write_poster_browser(
                            dataset, geodata, map_output, browser=browser, photos=photos
                        )
                    except subprocess.CalledProcessError as browser_error:
                        print(
                            f"Warning: browser render failed: {browser_error}; using legacy writer",
                            file=sys.stderr,
                        )
                        poster_paths = write_poster_map(dataset, geodata, map_output, photos=photos)
                else:
                    poster_paths = write_poster_map(dataset, geodata, map_output, photos=photos)
        if arguments.background_poster:
            background_paths = write_background_poster(
                dataset,
                map_output,
                background_path=arguments.background_image,
            )
    except (KmzParseError, ConfigError, DatasetError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(f"Generated {len(paths)} files in {arguments.output}")
    for path in paths:
        print(path)
    if technical_paths:
        print(f"Generated {len(technical_paths)} technical map files in {technical_paths[0].parent}")
        for path in technical_paths:
            print(path)
    if poster_paths:
        print(f"Generated {len(poster_paths)} poster map files in {poster_paths[0].parent}")
        for path in poster_paths:
            print(path)
    if background_paths:
        print(f"Generated {len(background_paths)} background poster files in {background_paths[0].parent}")
        for path in background_paths:
            print(path)
    return 0
