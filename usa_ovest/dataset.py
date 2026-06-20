from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from .classification import normalize_name
from .config import LabelOverride, LocationDefinition, TechnicalLabelDefinition, TimelineEntry, TripConfig
from .models import ClassifiedPlacemark, Coordinate, ParsedKml, Placemark


class DatasetError(ValueError):
    """Raised when normalized trip data cannot satisfy the configured contract."""


@dataclass(frozen=True)
class ResolvedStop:
    index: int
    name: str
    coordinate: Coordinate
    coordinate_source: Literal["kmz", "config"]
    source_placemark_id: str | None
    date: str | None


@dataclass(frozen=True)
class ResolvedHighlight:
    name: str
    coordinate: Coordinate
    coordinate_source: Literal["kmz", "config"]
    source_placemark_id: str | None


@dataclass(frozen=True)
class TripDataset:
    document_name: str | None
    folders: tuple[str, ...]
    placemarks: tuple[ClassifiedPlacemark, ...]
    stops: tuple[ResolvedStop, ...]
    highlights: tuple[ResolvedHighlight, ...]
    timeline: tuple[TimelineEntry, ...]
    warnings: tuple[str, ...]
    technical_labels: tuple[TechnicalLabelDefinition, ...] = ()
    label_overrides: dict[str, LabelOverride] | None = None


def _source_counts(parsed: ParsedKml) -> dict[str, int]:
    return {
        "folders": len(parsed.folders),
        "placemarks": len(parsed.placemarks),
        "points": sum(item.geometry_type == "Point" for item in parsed.placemarks),
        "line_strings": sum(item.geometry_type == "LineString" for item in parsed.placemarks),
    }


def _validate_expected_counts(parsed: ParsedKml, config: TripConfig) -> None:
    actual = _source_counts(parsed)
    for key, expected in config.expected_counts.items():
        if key not in actual:
            raise DatasetError(f"unsupported expected count {key!r}")
        if actual[key] != expected:
            raise DatasetError(f"{key}: expected {expected}, found {actual[key]}")


def _point_index(parsed: ParsedKml) -> dict[str, list[Placemark]]:
    index: dict[str, list[Placemark]] = defaultdict(list)
    for placemark in parsed.placemarks:
        if placemark.geometry_type == "Point":
            index[normalize_name(placemark.name)].append(placemark)
    return index


def _resolve_location(
    definition: LocationDefinition,
    points: dict[str, list[Placemark]],
) -> tuple[Coordinate, Literal["kmz", "config"], str | None]:
    for source_name in definition.source_names:
        matches = points.get(normalize_name(source_name), [])
        if matches:
            match = matches[0]
            return match.coordinates[0], "kmz", match.id
    if definition.fallback is not None:
        return definition.fallback, "config", None
    raise DatasetError(f"location {definition.name!r} has no KMZ match or config fallback")


def _validate_western_usa(coordinate: Coordinate, owner: str) -> None:
    if not (-130 <= coordinate.longitude <= -100 and 30 <= coordinate.latitude <= 45):
        raise DatasetError(f"{owner!r} coordinate is outside the western USA bounds")


def _timeline_dates(timeline: tuple[TimelineEntry, ...]) -> dict[str, list[str]]:
    dates: dict[str, list[str]] = defaultdict(list)
    for entry in timeline:
        dates[normalize_name(entry.stop)].append(entry.date)
    return dates


def build_dataset(
    parsed: ParsedKml,
    classified: tuple[ClassifiedPlacemark, ...],
    config: TripConfig,
) -> TripDataset:
    if len(parsed.placemarks) != len(classified):
        raise DatasetError("classified placemark count does not match parsed source")
    if len(config.stops) != 16:
        raise DatasetError(f"stops: expected 16, found {len(config.stops)}")
    if len(config.highlights) != 9:
        raise DatasetError(f"highlights: expected 9, found {len(config.highlights)}")
    _validate_expected_counts(parsed, config)

    points = _point_index(parsed)
    dates_by_stop = _timeline_dates(config.timeline)
    date_occurrences: dict[str, int] = defaultdict(int)
    stops: list[ResolvedStop] = []
    for index, definition in enumerate(config.stops, start=1):
        coordinate, source, placemark_id = _resolve_location(definition, points)
        _validate_western_usa(coordinate, definition.name)
        normalized_name = normalize_name(definition.name)
        occurrence = date_occurrences[normalized_name]
        available_dates = dates_by_stop.get(normalized_name, [])
        date = available_dates[occurrence] if occurrence < len(available_dates) else None
        date_occurrences[normalized_name] += 1
        stops.append(
            ResolvedStop(index, definition.name, coordinate, source, placemark_id, date)
        )

    highlights: list[ResolvedHighlight] = []
    for definition in config.highlights:
        coordinate, source, placemark_id = _resolve_location(definition, points)
        _validate_western_usa(coordinate, definition.name)
        highlights.append(
            ResolvedHighlight(definition.name, coordinate, source, placemark_id)
        )

    configured_stop_names = {normalize_name(stop.name) for stop in config.stops}
    unknown_timeline_stops = [
        entry.stop
        for entry in config.timeline
        if normalize_name(entry.stop) not in configured_stop_names
    ]
    if unknown_timeline_stops:
        raise DatasetError(f"timeline references unknown stops: {unknown_timeline_stops}")

    warnings = tuple(
        f"{item.name}: coordinate supplied by config"
        for item in (*stops, *highlights)
        if item.coordinate_source == "config"
    )
    return TripDataset(
        document_name=parsed.document_name,
        folders=parsed.folders,
        placemarks=classified,
        stops=tuple(stops),
        highlights=tuple(highlights),
        timeline=config.timeline,
        warnings=warnings,
        technical_labels=config.technical_labels,
        label_overrides=config.label_overrides or {},
    )
