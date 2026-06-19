from __future__ import annotations

import math
import unicodedata

from .config import TripConfig
from .models import ClassifiedPlacemark, Placemark, PointCategory


def normalize_name(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(
        "".join(character for character in decomposed if not unicodedata.combining(character)).split()
    )


def _distance_m(first: Placemark, second: Placemark) -> float:
    first_coordinate = first.coordinates[0]
    second_coordinate = second.coordinates[0]
    latitude_1 = math.radians(first_coordinate.latitude)
    latitude_2 = math.radians(second_coordinate.latitude)
    latitude_delta = latitude_2 - latitude_1
    longitude_delta = math.radians(second_coordinate.longitude - first_coordinate.longitude)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_1) * math.cos(latitude_2) * math.sin(longitude_delta / 2) ** 2
    )
    return 6_371_008.8 * 2 * math.asin(math.sqrt(haversine))


def _classify_point(placemark: Placemark, config: TripConfig) -> tuple[PointCategory, str]:
    normalized_folder_rules = {
        normalize_name(key): (value, key) for key, value in config.folder_categories.items()
    }
    if placemark.folder:
        folder_match = normalized_folder_rules.get(normalize_name(placemark.folder))
        if folder_match:
            return folder_match[0], f"folder:{folder_match[1]}"

    normalized_name = normalize_name(placemark.name)
    for configured_name, category in config.name_categories.items():
        if normalized_name == normalize_name(configured_name):
            return category, f"name:{configured_name}"
    for keyword, category in config.keyword_categories.items():
        if normalize_name(keyword) in normalized_name:
            return category, f"keyword:{keyword}"
    return "viewpoint", "fallback:viewpoint"


def classify_placemarks(
    placemarks: tuple[Placemark, ...],
    config: TripConfig,
    *,
    duplicate_radius_m: float = 75,
) -> tuple[ClassifiedPlacemark, ...]:
    point_groups: list[tuple[str, Placemark]] = []
    results: list[ClassifiedPlacemark] = []

    for placemark in placemarks:
        if placemark.geometry_type == "LineString":
            results.append(ClassifiedPlacemark(placemark, "route", "geometry:LineString", None))
            continue

        duplicate_group = next(
            (
                group
                for group, representative in point_groups
                if _distance_m(placemark, representative) <= duplicate_radius_m
            ),
            None,
        )
        if duplicate_group is None:
            duplicate_group = f"dup-{len(point_groups) + 1:03d}"
            point_groups.append((duplicate_group, placemark))

        category, source = _classify_point(placemark, config)
        results.append(ClassifiedPlacemark(placemark, category, source, duplicate_group))

    return tuple(results)
