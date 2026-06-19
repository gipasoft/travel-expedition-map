from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


GeometryType = Literal["Point", "LineString"]
PointCategory = Literal[
    "pernottamento",
    "parco",
    "trekking",
    "viewpoint",
    "scenic_drive",
    "citta",
]
ClassificationCategory = PointCategory | Literal["route"]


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
    geometry_type: GeometryType
    coordinates: tuple[Coordinate, ...]


@dataclass(frozen=True)
class ParsedKml:
    document_name: str | None
    folders: tuple[str, ...]
    placemarks: tuple[Placemark, ...]


@dataclass(frozen=True)
class ClassifiedPlacemark:
    placemark: Placemark
    category: ClassificationCategory
    classification_source: str
    duplicate_group: str | None
