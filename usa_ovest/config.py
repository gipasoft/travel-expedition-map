from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .models import Coordinate, PointCategory


VALID_CATEGORIES = {
    "pernottamento",
    "parco",
    "trekking",
    "viewpoint",
    "scenic_drive",
    "citta",
}


class ConfigError(ValueError):
    """Raised when the trip configuration is missing or inconsistent."""


@dataclass(frozen=True)
class LocationDefinition:
    name: str
    source_names: tuple[str, ...]
    fallback: Coordinate | None


@dataclass(frozen=True)
class TimelineEntry:
    date: str
    stop: str


@dataclass(frozen=True)
class LabelOverride:
    dx: float = 0.0
    dy: float = 0.0
    anchor: Literal["start", "middle", "end"] = "start"


@dataclass(frozen=True)
class TechnicalLabelDefinition:
    name: str
    kind: Literal["city", "national_park", "highlight", "stop"]
    priority: int
    fallback: Coordinate


@dataclass(frozen=True)
class TripConfig:
    expected_counts: dict[str, int]
    folder_categories: dict[str, PointCategory]
    name_categories: dict[str, PointCategory]
    keyword_categories: dict[str, PointCategory]
    stops: tuple[LocationDefinition, ...]
    highlights: tuple[LocationDefinition, ...]
    timeline: tuple[TimelineEntry, ...]
    technical_labels: tuple[TechnicalLabelDefinition, ...] = ()
    label_overrides: dict[str, LabelOverride] | None = None


def _category_map(raw: Any, field: str) -> dict[str, PointCategory]:
    if not isinstance(raw, dict):
        raise ConfigError(f"{field} must be an object")
    result: dict[str, PointCategory] = {}
    for key, value in raw.items():
        if value not in VALID_CATEGORIES:
            raise ConfigError(f"unknown category {value!r} in {field}")
        result[str(key)] = value
    return result


def _coordinate(raw: Any, owner: str) -> Coordinate | None:
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) != 2:
        raise ConfigError(f"{owner} fallback must be [longitude, latitude]")
    try:
        longitude, latitude = float(raw[0]), float(raw[1])
    except (TypeError, ValueError) as error:
        raise ConfigError(f"{owner} fallback must contain numbers") from error
    if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
        raise ConfigError(f"{owner} fallback coordinate is out of range")
    return Coordinate(longitude, latitude)


def _locations(raw: Any, field: str) -> tuple[LocationDefinition, ...]:
    if not isinstance(raw, list):
        raise ConfigError(f"{field} must be an array")
    result: list[LocationDefinition] = []
    for item in raw:
        if not isinstance(item, dict) or not str(item.get("name", "")).strip():
            raise ConfigError(f"each {field} entry requires a name")
        name = str(item["name"]).strip()
        source_names = item.get("source_names", [])
        if not isinstance(source_names, list):
            raise ConfigError(f"{name} source_names must be an array")
        result.append(
            LocationDefinition(
                name=name,
                source_names=tuple(str(value) for value in source_names),
                fallback=_coordinate(item.get("fallback"), name),
            )
        )
    return tuple(result)


def _label_overrides(raw: Any) -> dict[str, LabelOverride]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError("label_overrides must be an object")
    result: dict[str, LabelOverride] = {}
    for name, value in raw.items():
        if not isinstance(value, dict):
            raise ConfigError(f"label override for {name!r} must be an object")
        anchor = str(value.get("anchor", "start"))
        if anchor not in {"start", "middle", "end"}:
            raise ConfigError(f"label override for {name!r} has invalid anchor")
        try:
            dx = float(value.get("dx", 0))
            dy = float(value.get("dy", 0))
        except (TypeError, ValueError) as error:
            raise ConfigError(f"label override for {name!r} dx/dy must be numbers") from error
        result[str(name)] = LabelOverride(dx=dx, dy=dy, anchor=anchor)  # type: ignore[arg-type]
    return result


def _technical_labels(raw: Any) -> tuple[TechnicalLabelDefinition, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ConfigError("technical_labels must be an array")
    result: list[TechnicalLabelDefinition] = []
    valid_kinds = {"city", "national_park", "highlight", "stop"}
    for item in raw:
        if not isinstance(item, dict) or not str(item.get("name", "")).strip():
            raise ConfigError("each technical label requires a name")
        kind = str(item.get("kind", "highlight"))
        if kind not in valid_kinds:
            raise ConfigError(f"unknown technical label kind {kind!r}")
        coordinate = _coordinate(item.get("fallback"), str(item["name"]).strip())
        if coordinate is None:
            raise ConfigError(f"technical label {item['name']!r} requires fallback")
        try:
            priority = int(item.get("priority", 40))
        except (TypeError, ValueError) as error:
            raise ConfigError(f"technical label {item['name']!r} priority must be an integer") from error
        result.append(
            TechnicalLabelDefinition(
                name=str(item["name"]).strip(),
                kind=kind,  # type: ignore[arg-type]
                priority=priority,
                fallback=coordinate,
            )
        )
    return tuple(result)


def load_config(path: Path | str) -> TripConfig:
    source = Path(path)
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"cannot read config {source}: {error}") from error
    if not isinstance(raw, dict):
        raise ConfigError("config root must be an object")

    counts = raw.get("expected_counts", {})
    if not isinstance(counts, dict) or any(not isinstance(value, int) for value in counts.values()):
        raise ConfigError("expected_counts must contain integers")
    timeline_raw = raw.get("timeline", [])
    if not isinstance(timeline_raw, list):
        raise ConfigError("timeline must be an array")
    timeline = tuple(
        TimelineEntry(date=str(item["date"]), stop=str(item["stop"]))
        for item in timeline_raw
        if isinstance(item, dict) and "date" in item and "stop" in item
    )
    if len(timeline) != len(timeline_raw):
        raise ConfigError("each timeline entry requires date and stop")

    return TripConfig(
        expected_counts={str(key): value for key, value in counts.items()},
        folder_categories=_category_map(raw.get("folder_categories", {}), "folder_categories"),
        name_categories=_category_map(raw.get("name_categories", {}), "name_categories"),
        keyword_categories=_category_map(raw.get("keyword_categories", {}), "keyword_categories"),
        stops=_locations(raw.get("stops", []), "stops"),
        highlights=_locations(raw.get("highlights", []), "highlights"),
        timeline=timeline,
        technical_labels=_technical_labels(raw.get("technical_labels", [])),
        label_overrides=_label_overrides(raw.get("label_overrides", {})),
    )
