from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Callable, Mapping
from urllib.request import urlretrieve
from zipfile import ZipFile

from .models import Coordinate


TARGET_STATES = {"California", "Nevada", "Arizona", "Utah"}
WESTERN_USA_BOUNDS = (-126.5, 31.0, -108.0, 43.0)


@dataclass(frozen=True)
class GeoFeature:
    layer: str
    geometry_type: str
    parts: tuple[tuple[Coordinate, ...], ...]
    properties: Mapping[str, str | int | float | None]


@dataclass(frozen=True)
class NaturalEarthSource:
    name: str
    url: str
    filename: str


@dataclass(frozen=True)
class NaturalEarthData:
    countries: tuple[GeoFeature, ...] = ()
    states: tuple[GeoFeature, ...] = ()
    coastlines: tuple[GeoFeature, ...] = ()
    lakes: tuple[GeoFeature, ...] = ()
    rivers: tuple[GeoFeature, ...] = ()
    places: tuple[GeoFeature, ...] = ()


DEFAULT_SOURCES: tuple[NaturalEarthSource, ...] = (
    NaturalEarthSource(
        "countries",
        "https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_0_countries.zip",
        "ne_50m_admin_0_countries.zip",
    ),
    NaturalEarthSource(
        "states",
        "https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_1_states_provinces.zip",
        "ne_50m_admin_1_states_provinces.zip",
    ),
    NaturalEarthSource(
        "coastlines",
        "https://naturalearth.s3.amazonaws.com/50m_physical/ne_50m_coastline.zip",
        "ne_50m_coastline.zip",
    ),
    NaturalEarthSource(
        "lakes",
        "https://naturalearth.s3.amazonaws.com/50m_physical/ne_50m_lakes.zip",
        "ne_50m_lakes.zip",
    ),
    NaturalEarthSource(
        "rivers",
        "https://naturalearth.s3.amazonaws.com/50m_physical/ne_50m_rivers_lake_centerlines.zip",
        "ne_50m_rivers_lake_centerlines.zip",
    ),
    NaturalEarthSource(
        "places",
        "https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_populated_places.zip",
        "ne_50m_populated_places.zip",
    ),
)


Downloader = Callable[[str, Path], None]


def _default_downloader(url: str, destination: Path) -> None:
    urlretrieve(url, destination)


def download_natural_earth(
    cache_dir: Path | str,
    sources: tuple[NaturalEarthSource, ...] = DEFAULT_SOURCES,
    downloader: Downloader = _default_downloader,
) -> dict[str, Path]:
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for source in sources:
        destination = cache / source.filename
        if not destination.exists():
            downloader(source.url, destination)
        paths[source.name] = destination
    return paths


def _zip_members(path: Path) -> tuple[bytes, bytes]:
    with ZipFile(path) as archive:
        names = archive.namelist()
        shp_name = next((name for name in names if name.lower().endswith(".shp")), None)
        dbf_name = next((name for name in names if name.lower().endswith(".dbf")), None)
        if shp_name is None or dbf_name is None:
            raise ValueError(f"{path} does not contain both .shp and .dbf members")
        return archive.read(shp_name), archive.read(dbf_name)


def _read_dbf(data: bytes) -> list[dict[str, str | int | float | None]]:
    record_count = int.from_bytes(data[4:8], "little")
    header_length = int.from_bytes(data[8:10], "little")
    record_length = int.from_bytes(data[10:12], "little")
    fields: list[tuple[str, str, int, int]] = []
    offset = 32
    record_offset = 1
    while offset < header_length and data[offset] != 0x0D:
        raw_name = data[offset : offset + 11].split(b"\x00", 1)[0]
        name = raw_name.decode("ascii", errors="ignore")
        kind = chr(data[offset + 11])
        length = data[offset + 16]
        decimals = data[offset + 17]
        fields.append((name, kind, record_offset, length))
        record_offset += length
        offset += 32
    records: list[dict[str, str | int | float | None]] = []
    for index in range(record_count):
        start = header_length + index * record_length
        row = data[start : start + record_length]
        if not row or row[0:1] == b"*":
            continue
        values: dict[str, str | int | float | None] = {}
        for name, kind, field_offset, length in fields:
            text = (
                row[field_offset : field_offset + length]
                .decode("utf-8", errors="ignore")
                .replace("\x00", "")
                .strip()
            )
            if text == "":
                values[name] = None
            elif kind in {"N", "F"}:
                if set(text) == {"*"}:
                    values[name] = None
                else:
                    try:
                        values[name] = float(text) if "." in text else int(text)
                    except ValueError:
                        values[name] = None
            else:
                values[name] = text
        records.append(values)
    return records


def _read_shp(data: bytes) -> list[tuple[str, tuple[tuple[Coordinate, ...], ...]]]:
    features: list[tuple[str, tuple[tuple[Coordinate, ...], ...]]] = []
    offset = 100
    while offset + 8 <= len(data):
        _, content_length_words = struct.unpack(">ii", data[offset : offset + 8])
        start = offset + 8
        end = start + content_length_words * 2
        body = data[start:end]
        offset = end
        if len(body) < 4:
            continue
        shape_type = struct.unpack("<i", body[:4])[0]
        if shape_type == 0:
            features.append(("Null", ()))
            continue
        if shape_type == 1:
            x, y = struct.unpack("<dd", body[4:20])
            features.append(("Point", ((Coordinate(x, y),),)))
            continue
        if shape_type not in {3, 5}:
            raise ValueError(f"unsupported shapefile geometry type {shape_type}")
        part_count, point_count = struct.unpack("<ii", body[36:44])
        part_offsets = list(struct.unpack(f"<{part_count}i", body[44 : 44 + 4 * part_count]))
        point_start = 44 + 4 * part_count
        coordinates = [
            Coordinate(*struct.unpack("<dd", body[point_start + index * 16 : point_start + index * 16 + 16]))
            for index in range(point_count)
        ]
        parts: list[tuple[Coordinate, ...]] = []
        for part_index, part_offset in enumerate(part_offsets):
            next_offset = part_offsets[part_index + 1] if part_index + 1 < len(part_offsets) else point_count
            parts.append(tuple(coordinates[part_offset:next_offset]))
        features.append(("LineString" if shape_type == 3 else "Polygon", tuple(parts)))
    return features


def read_shapefile_zip(path: Path | str, layer: str) -> tuple[GeoFeature, ...]:
    shp_data, dbf_data = _zip_members(Path(path))
    geometries = _read_shp(shp_data)
    records = _read_dbf(dbf_data)
    if len(geometries) != len(records):
        raise ValueError(f"{path} has {len(geometries)} shapes but {len(records)} records")
    return tuple(
        GeoFeature(layer, geometry_type, parts, properties)
        for (geometry_type, parts), properties in zip(geometries, records)
        if geometry_type != "Null"
    )


def _property(feature: GeoFeature, *names: str) -> str:
    for name in names:
        value = feature.properties.get(name)
        if value is not None:
            return str(value)
    return ""


def _feature_bounds(feature: GeoFeature) -> tuple[float, float, float, float]:
    coordinates = [coordinate for part in feature.parts for coordinate in part]
    return (
        min(coordinate.longitude for coordinate in coordinates),
        min(coordinate.latitude for coordinate in coordinates),
        max(coordinate.longitude for coordinate in coordinates),
        max(coordinate.latitude for coordinate in coordinates),
    )


def _intersects(feature: GeoFeature, bounds: tuple[float, float, float, float] = WESTERN_USA_BOUNDS) -> bool:
    xmin, ymin, xmax, ymax = _feature_bounds(feature)
    bxmin, bymin, bxmax, bymax = bounds
    return xmin <= bxmax and xmax >= bxmin and ymin <= bymax and ymax >= bymin


def _inside(coordinate: Coordinate, bounds: tuple[float, float, float, float] = WESTERN_USA_BOUNDS) -> bool:
    xmin, ymin, xmax, ymax = bounds
    return xmin <= coordinate.longitude <= xmax and ymin <= coordinate.latitude <= ymax


def _clip_feature(feature: GeoFeature) -> GeoFeature | None:
    clipped_parts: list[tuple[Coordinate, ...]] = []
    for part in feature.parts:
        current: list[Coordinate] = []
        for coordinate in part:
            if _inside(coordinate):
                current.append(coordinate)
            else:
                if feature.geometry_type == "LineString" and len(current) >= 2:
                    clipped_parts.append(tuple(current))
                current = []
        if feature.geometry_type == "Point":
            if current:
                clipped_parts.append(tuple(current[:1]))
        elif feature.geometry_type == "LineString":
            if len(current) >= 2:
                clipped_parts.append(tuple(current))
        elif len(current) >= 3:
            clipped_parts.append(tuple(current))
    if not clipped_parts:
        return None
    return GeoFeature(feature.layer, feature.geometry_type, tuple(clipped_parts), feature.properties)


def _is_us(feature: GeoFeature) -> bool:
    return _property(feature, "ADM0_A3", "adm0_a3", "ISO_A2", "iso_a2") in {"USA", "US"}


def _is_target_state(feature: GeoFeature) -> bool:
    return _is_us(feature) and _property(feature, "NAME", "name") in TARGET_STATES


def _is_major_western_place(feature: GeoFeature) -> bool:
    if not _intersects(feature):
        return False
    if _property(feature, "ADM0_A3", "adm0_a3") not in {"", "USA"}:
        return False
    population = feature.properties.get("POP_MAX") or feature.properties.get("pop_max") or 0
    scalerank = feature.properties.get("SCALERANK") or feature.properties.get("scalerank") or 99
    return population == 0 or int(population) >= 100_000 or int(scalerank) <= 6


def load_natural_earth(paths: Mapping[str, Path | str]) -> NaturalEarthData:
    countries = tuple(
        clipped
        for feature in read_shapefile_zip(paths["countries"], "countries")
        if paths.get("countries") and _property(feature, "ADM0_A3", "ISO_A2", "NAME") in {"USA", "US", "United States of America"}
        for clipped in (_clip_feature(feature),)
        if clipped is not None
    ) if "countries" in paths else ()
    states = tuple(
        feature for feature in read_shapefile_zip(paths["states"], "states") if _is_target_state(feature)
    ) if "states" in paths else ()
    coastlines = tuple(
        clipped
        for feature in read_shapefile_zip(paths["coastlines"], "coastlines")
        if _intersects(feature)
        for clipped in (_clip_feature(feature),)
        if clipped is not None
    ) if "coastlines" in paths else ()
    lakes = tuple(
        clipped
        for feature in read_shapefile_zip(paths["lakes"], "lakes")
        if _intersects(feature)
        for clipped in (_clip_feature(feature),)
        if clipped is not None
    ) if "lakes" in paths else ()
    rivers = tuple(
        clipped
        for feature in read_shapefile_zip(paths["rivers"], "rivers")
        if _intersects(feature)
        for clipped in (_clip_feature(feature),)
        if clipped is not None
    ) if "rivers" in paths else ()
    places = tuple(
        feature for feature in read_shapefile_zip(paths["places"], "places") if _is_major_western_place(feature)
    ) if "places" in paths else ()
    return NaturalEarthData(countries, states, coastlines, lakes, rivers, places)
