from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .dataset import ResolvedHighlight, ResolvedStop, TripDataset
from .models import ClassifiedPlacemark, Coordinate


def _coordinate_dict(coordinate: Coordinate) -> dict[str, float | None]:
    return {
        "longitude": coordinate.longitude,
        "latitude": coordinate.latitude,
        "altitude": coordinate.altitude,
    }


def _placemark_dict(item: ClassifiedPlacemark) -> dict[str, Any]:
    placemark = item.placemark
    return {
        "id": placemark.id,
        "source_index": placemark.source_index,
        "name": placemark.name,
        "folder": placemark.folder,
        "description": placemark.description,
        "style_url": placemark.style_url,
        "geometry_type": placemark.geometry_type,
        "coordinates": [_coordinate_dict(value) for value in placemark.coordinates],
        "category": item.category,
        "classification_source": item.classification_source,
        "duplicate_group": item.duplicate_group,
    }


def _stop_dict(stop: ResolvedStop) -> dict[str, Any]:
    return {
        "index": stop.index,
        "name": stop.name,
        "date": stop.date,
        "coordinate": _coordinate_dict(stop.coordinate),
        "coordinate_source": stop.coordinate_source,
        "source_placemark_id": stop.source_placemark_id,
    }


def _highlight_dict(highlight: ResolvedHighlight) -> dict[str, Any]:
    return {
        "name": highlight.name,
        "coordinate": _coordinate_dict(highlight.coordinate),
        "coordinate_source": highlight.coordinate_source,
        "source_placemark_id": highlight.source_placemark_id,
    }


def _counts(dataset: TripDataset) -> dict[str, int]:
    return {
        "folders": len(dataset.folders),
        "placemarks": len(dataset.placemarks),
        "points": sum(item.placemark.geometry_type == "Point" for item in dataset.placemarks),
        "line_strings": sum(
            item.placemark.geometry_type == "LineString" for item in dataset.placemarks
        ),
        "stops": len(dataset.stops),
        "highlights": len(dataset.highlights),
        "timeline_entries": len(dataset.timeline),
    }


def _duplicate_groups(dataset: TripDataset) -> list[dict[str, Any]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for item in dataset.placemarks:
        if item.duplicate_group:
            groups[item.duplicate_group].append(item.placemark.id)
    return [
        {"group": group, "placemark_ids": ids, "count": len(ids)}
        for group, ids in sorted(groups.items())
        if len(ids) > 1
    ]


def _summary(dataset: TripDataset) -> dict[str, Any]:
    category_counts = Counter(
        item.category
        for item in dataset.placemarks
        if item.placemark.geometry_type == "Point"
    )
    return {
        "schema_version": 1,
        "counts": _counts(dataset),
        "category_counts": dict(sorted(category_counts.items())),
        "duplicate_groups": _duplicate_groups(dataset),
        "config_coordinate_fallbacks": [
            item.name
            for item in (*dataset.stops, *dataset.highlights)
            if item.coordinate_source == "config"
        ],
        "warnings": list(dataset.warnings),
    }


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_points(path: Path, dataset: TripDataset) -> None:
    fields = [
        "id",
        "source_index",
        "name",
        "folder",
        "longitude",
        "latitude",
        "altitude",
        "category",
        "classification_source",
        "duplicate_group",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in dataset.placemarks:
            placemark = item.placemark
            if placemark.geometry_type != "Point":
                continue
            coordinate = placemark.coordinates[0]
            writer.writerow(
                {
                    "id": placemark.id,
                    "source_index": placemark.source_index,
                    "name": placemark.name,
                    "folder": placemark.folder or "",
                    "longitude": coordinate.longitude,
                    "latitude": coordinate.latitude,
                    "altitude": "" if coordinate.altitude is None else coordinate.altitude,
                    "category": item.category,
                    "classification_source": item.classification_source,
                    "duplicate_group": item.duplicate_group or "",
                }
            )


def _write_locations(path: Path, values: tuple[ResolvedStop, ...] | tuple[ResolvedHighlight, ...]) -> None:
    is_stops = bool(values) and isinstance(values[0], ResolvedStop)
    fields = (["index", "date"] if is_stops else []) + [
        "name",
        "longitude",
        "latitude",
        "coordinate_source",
        "source_placemark_id",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in values:
            row: dict[str, Any] = {
                "name": item.name,
                "longitude": item.coordinate.longitude,
                "latitude": item.coordinate.latitude,
                "coordinate_source": item.coordinate_source,
                "source_placemark_id": item.source_placemark_id or "",
            }
            if isinstance(item, ResolvedStop):
                row["index"] = item.index
                row["date"] = item.date or ""
            writer.writerow(row)


def _routes_geojson(dataset: TripDataset) -> dict[str, Any]:
    features = []
    for item in dataset.placemarks:
        placemark = item.placemark
        if placemark.geometry_type != "LineString":
            continue
        coordinates = [
            [coordinate.longitude, coordinate.latitude]
            + ([] if coordinate.altitude is None else [coordinate.altitude])
            for coordinate in placemark.coordinates
        ]
        features.append(
            {
                "type": "Feature",
                "id": placemark.id,
                "properties": {
                    "name": placemark.name,
                    "folder": placemark.folder,
                    "source_index": placemark.source_index,
                },
                "geometry": {"type": "LineString", "coordinates": coordinates},
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _report_markdown(dataset: TripDataset, summary: dict[str, Any]) -> str:
    counts = summary["counts"]
    lines = [
        "# Phase 1 Audit Report",
        "",
        "## Source",
        "",
        f"- Document: {dataset.document_name or 'Unnamed'}",
        f"- Folders: {counts['folders']}",
        f"- Placemarks: {counts['placemarks']}",
        f"- Points: {counts['points']}",
        f"- LineStrings: {counts['line_strings']}",
        "",
        "## Categories",
        "",
        "| Category | Count |",
        "|---|---:|",
    ]
    lines.extend(
        f"| {category} | {count} |"
        for category, count in summary["category_counts"].items()
    )
    lines.extend(["", "## Coordinate fallbacks", ""])
    fallbacks = summary["config_coordinate_fallbacks"]
    lines.extend(f"- {name}" for name in fallbacks) if fallbacks else lines.append("- None")
    lines.extend(["", "## Duplicate groups", ""])
    duplicates = summary["duplicate_groups"]
    lines.extend(
        f"- {item['group']}: {', '.join(item['placemark_ids'])}" for item in duplicates
    ) if duplicates else lines.append("- None")
    lines.extend(["", "## Timeline", ""])
    lines.extend(f"- {entry.date}: {entry.stop}" for entry in dataset.timeline)
    lines.extend(["", "## Validation", "", "No unresolved errors.", ""])
    return "\n".join(lines)


def write_reports(dataset: TripDataset, output_dir: Path | str) -> tuple[Path, ...]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    summary = _summary(dataset)
    paths = tuple(
        output / name
        for name in (
            "dataset.json",
            "points.csv",
            "routes.geojson",
            "stops.csv",
            "highlights.csv",
            "summary.json",
            "report.md",
        )
    )
    dataset_json = {
        "schema_version": 1,
        "document_name": dataset.document_name,
        "folders": list(dataset.folders),
        "placemarks": [_placemark_dict(item) for item in dataset.placemarks],
        "stops": [_stop_dict(item) for item in dataset.stops],
        "highlights": [_highlight_dict(item) for item in dataset.highlights],
        "timeline": [asdict(item) for item in dataset.timeline],
        "warnings": list(dataset.warnings),
    }
    _write_json(paths[0], dataset_json)
    _write_points(paths[1], dataset)
    _write_json(paths[2], _routes_geojson(dataset))
    _write_locations(paths[3], dataset.stops)
    _write_locations(paths[4], dataset.highlights)
    _write_json(paths[5], summary)
    paths[6].write_text(_report_markdown(dataset, summary), encoding="utf-8")
    return paths
