from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .classification import classify_placemarks
from .config import ConfigError, load_config
from .dataset import DatasetError, TripDataset, build_dataset
from .kmz_parser import KmzParseError, parse_kmz
from .reporting import write_reports


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare USA West KMZ datasets and audit reports.")
    parser.add_argument("--kmz", type=Path, required=True, help="Source Google My Maps KMZ")
    parser.add_argument("--config", type=Path, required=True, help="Trip configuration JSON")
    parser.add_argument("--output", type=Path, required=True, help="Output dataset directory")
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
    except (KmzParseError, ConfigError, DatasetError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(f"Generated {len(paths)} files in {arguments.output}")
    for path in paths:
        print(path)
    return 0
