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
