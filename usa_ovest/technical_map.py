from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import html
import struct
import zlib

from .dataset import ResolvedHighlight, ResolvedStop, TripDataset
from .geodata import GeoFeature, NaturalEarthData
from .models import Coordinate
from .projection import ProjectedCoordinate, project_coordinate, project_parts


@dataclass(frozen=True)
class _Viewport:
    min_x: float
    min_y: float
    max_x: float
    max_y: float
    width: int = 1400
    height: int = 950
    padding: int = 50

    def screen(self, point: ProjectedCoordinate) -> tuple[float, float]:
        scale_x = (self.width - self.padding * 2) / (self.max_x - self.min_x)
        scale_y = (self.height - self.padding * 2) / (self.max_y - self.min_y)
        scale = min(scale_x, scale_y)
        x = self.padding + (point.x - self.min_x) * scale
        y = self.height - self.padding - (point.y - self.min_y) * scale
        return x, y


@dataclass(frozen=True)
class _Box:
    x1: float
    y1: float
    x2: float
    y2: float

    def overlaps(self, other: "_Box") -> bool:
        return self.x1 < other.x2 and self.x2 > other.x1 and self.y1 < other.y2 and self.y2 > other.y1

    def data(self) -> str:
        return f"{self.x1:.2f},{self.y1:.2f},{self.x2:.2f},{self.y2:.2f}"


@dataclass(frozen=True)
class _LabelCandidate:
    text: str
    coordinate: Coordinate
    kind: str
    priority: int
    default_dx: float
    default_dy: float
    anchor: str = "start"


@dataclass(frozen=True)
class _PlacedLabel:
    candidate: _LabelCandidate
    x: float
    y: float
    anchor: str
    box: _Box
    leader_start: tuple[float, float] | None
    leader_end: tuple[float, float] | None


def _projected_dataset_points(dataset: TripDataset) -> list[ProjectedCoordinate]:
    points = [project_coordinate(stop.coordinate) for stop in dataset.stops]
    points.extend(project_coordinate(highlight.coordinate) for highlight in dataset.highlights)
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            points.extend(project_coordinate(coordinate) for coordinate in item.placemark.coordinates)
    return points


def _projected_geodata_points(geodata: NaturalEarthData) -> list[ProjectedCoordinate]:
    points: list[ProjectedCoordinate] = []
    for layer in (geodata.states, geodata.coastlines, geodata.lakes, geodata.rivers, geodata.places):
        for feature in layer:
            for part in feature.parts:
                points.extend(project_coordinate(coordinate) for coordinate in part)
    return points


def _viewport(dataset: TripDataset, geodata: NaturalEarthData) -> _Viewport:
    points = _projected_dataset_points(dataset) + _projected_geodata_points(geodata)
    if not points:
        points = [project_coordinate(Coordinate(-124, 32)), project_coordinate(Coordinate(-108, 43))]
    min_x = min(point.x for point in points)
    min_y = min(point.y for point in points)
    max_x = max(point.x for point in points)
    max_y = max(point.y for point in points)
    margin_x = (max_x - min_x) * 0.05 or 1
    margin_y = (max_y - min_y) * 0.05 or 1
    return _Viewport(min_x - margin_x, min_y - margin_y, max_x + margin_x, max_y + margin_y)


def _path_data(parts: tuple[tuple[Coordinate, ...], ...], viewport: _Viewport) -> str:
    commands: list[str] = []
    for part in project_parts(parts):
        if not part:
            continue
        first_x, first_y = viewport.screen(part[0])
        commands.append(f"M {first_x:.2f} {first_y:.2f}")
        for point in part[1:]:
            x, y = viewport.screen(point)
            commands.append(f"L {x:.2f} {y:.2f}")
    return " ".join(commands)


def _feature_path(
    feature: GeoFeature,
    viewport: _Viewport,
    css_class: str,
    fill: str | None = None,
) -> str:
    path_fill = fill if fill is not None else ("none" if feature.geometry_type != "Polygon" else "currentColor")
    return (
        f'<path class="{css_class}" d="{_path_data(feature.parts, viewport)}" '
        f'fill="{path_fill}" vector-effect="non-scaling-stroke" />'
    )


def _label(text: str, coordinate: Coordinate, viewport: _Viewport, css_class: str, dy: int = -8) -> str:
    point = project_coordinate(coordinate)
    x, y = viewport.screen(point)
    return f'<text class="{css_class}" x="{x:.2f}" y="{y + dy:.2f}">{html.escape(text)}</text>'


def _circle(coordinate: Coordinate, viewport: _Viewport, radius: int, css_class: str) -> str:
    point = project_coordinate(coordinate)
    x, y = viewport.screen(point)
    return f'<circle class="{css_class}" cx="{x:.2f}" cy="{y:.2f}" r="{radius}" />'


def _marker_box(coordinate: Coordinate, viewport: _Viewport, radius: int, padding: int = 7) -> _Box:
    x, y = viewport.screen(project_coordinate(coordinate))
    value = radius + padding
    return _Box(x - value, y - value, x + value, y + value)


def _text_box(text: str, x: float, y: float, css_class: str, anchor: str) -> _Box:
    size = 15 if css_class == "national-park-label" else 13
    width = max(18, len(text) * size * 0.58)
    height = size + 5
    if anchor == "end":
        x1 = x - width
    elif anchor == "middle":
        x1 = x - width / 2
    else:
        x1 = x
    return _Box(x1 - 3, y - height + 3, x1 + width + 3, y + 4)


def _label_class(kind: str) -> str:
    return {
        "stop": "stop-label",
        "national_park": "national-park-label",
        "highlight": "highlight-label",
    }[kind]


def _default_priority(kind: str) -> int:
    return {"stop": 80, "national_park": 90, "highlight": 40}[kind]


def _label_candidates(dataset: TripDataset, geodata: NaturalEarthData) -> list[_LabelCandidate]:
    candidates: list[_LabelCandidate] = []
    technical_park_coordinates = tuple(
        label.fallback for label in dataset.technical_labels if label.kind == "national_park"
    )
    for stop in dataset.stops:
        candidates.append(_LabelCandidate(stop.name, stop.coordinate, "stop", _default_priority("stop"), 0, -18, "middle"))
    for item in dataset.placemarks:
        placemark = item.placemark
        if placemark.geometry_type == "Point" and item.category == "parco":
            coordinate = placemark.coordinates[0]
            if any(abs(coordinate.longitude - park.longitude) < 0.15 and abs(coordinate.latitude - park.latitude) < 0.15 for park in technical_park_coordinates):
                continue
            candidates.append(
                _LabelCandidate(
                    placemark.name,
                    coordinate,
                    "national_park",
                    _default_priority("national_park"),
                    8,
                    -10,
                )
            )
    for label in dataset.technical_labels:
        candidates.append(_LabelCandidate(label.name, label.fallback, label.kind, label.priority, 8, -10))
    for highlight in dataset.highlights:
        candidates.append(_LabelCandidate(highlight.name, highlight.coordinate, "highlight", _default_priority("highlight"), 9, 16))
    deduped: dict[str, _LabelCandidate] = {}
    for candidate in candidates:
        key = candidate.text
        if key not in deduped or candidate.priority > deduped[key].priority:
            deduped[key] = candidate
    return sorted(deduped.values(), key=lambda value: (-value.priority, value.text))


def _offsets(candidate: _LabelCandidate, override_dx: float, override_dy: float) -> list[tuple[float, float]]:
    if override_dx or override_dy:
        first = (override_dx, override_dy)
    else:
        first = (candidate.default_dx, candidate.default_dy)
    offsets = [
        first,
        (candidate.default_dx, candidate.default_dy),
        (28, -22),
        (34, 22),
        (-34, -22),
        (-42, 22),
        (60, -36),
        (68, 36),
        (-68, -36),
        (-76, 36),
        (0, -44),
        (0, 48),
        (100, -50),
        (-110, -50),
        (110, 54),
        (-120, 54),
    ]
    for radius in (90, 130, 175, 225, 280, 340, 410):
        offsets.extend(
            [
                (radius, -radius * 0.25),
                (radius, radius * 0.25),
                (-radius, -radius * 0.25),
                (-radius, radius * 0.25),
                (radius * 0.45, -radius),
                (radius * 0.45, radius),
                (-radius * 0.45, -radius),
                (-radius * 0.45, radius),
            ]
        )
    deduped: list[tuple[float, float]] = []
    for offset in offsets:
        if offset not in deduped:
            deduped.append(offset)
    return deduped


def _place_labels(dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport) -> list[_PlacedLabel]:
    occupied = [_marker_box(stop.coordinate, viewport, 10, 8) for stop in dataset.stops]
    occupied.extend(_marker_box(highlight.coordinate, viewport, 5, 10) for highlight in dataset.highlights)
    occupied.extend(_marker_box(feature.parts[0][0], viewport, 3, 6) for feature in geodata.places)
    placed: list[_PlacedLabel] = []
    overrides = dataset.label_overrides or {}
    for candidate in _label_candidates(dataset, geodata):
        origin = viewport.screen(project_coordinate(candidate.coordinate))
        override = overrides.get(candidate.text)
        anchor = override.anchor if override else candidate.anchor
        override_dx = override.dx if override else 0
        override_dy = override.dy if override else 0
        manual_displacement = bool(override_dx or override_dy)
        fallback: _PlacedLabel | None = None
        for dx, dy in _offsets(candidate, override_dx, override_dy):
            x = origin[0] + dx
            y = origin[1] + dy
            box = _text_box(candidate.text, x, y, _label_class(candidate.kind), anchor)
            distance = (dx**2 + dy**2) ** 0.5
            leader = manual_displacement and candidate.kind in {"highlight", "national_park"}
            label = _PlacedLabel(
                candidate,
                x,
                y,
                anchor,
                box,
                origin if leader else None,
                (x, y - 4) if leader else None,
            )
            if fallback is None:
                fallback = label
            inside_viewport = box.x1 >= 0 and box.y1 >= 0 and box.x2 <= viewport.width and box.y2 <= viewport.height
            if inside_viewport and not any(box.overlaps(existing) for existing in occupied):
                placed.append(label)
                occupied.append(box)
                break
        else:
            assert fallback is not None
            placed.append(fallback)
            occupied.append(fallback.box)
    return placed


def _leader(label: _PlacedLabel) -> str:
    if label.leader_start is None or label.leader_end is None:
        return ""
    return (
        f'<line class="label-leader" x1="{label.leader_start[0]:.2f}" y1="{label.leader_start[1]:.2f}" '
        f'x2="{label.leader_end[0]:.2f}" y2="{label.leader_end[1]:.2f}" />'
    )


def _label_svg(label: _PlacedLabel) -> str:
    text = html.escape(label.candidate.text)
    return (
        f'<text class="{_label_class(label.candidate.kind)}" x="{label.x:.2f}" y="{label.y:.2f}" '
        f'text-anchor="{label.anchor}" data-label="{text}" data-priority="{label.candidate.priority}" '
        f'data-box="{label.box.data()}">{text}</text>'
    )


def _route_paths(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    paths = []
    for item in dataset.placemarks:
        placemark = item.placemark
        if placemark.geometry_type != "LineString":
            continue
        paths.append(
            f'<path class="kmz-route" d="{_path_data((placemark.coordinates,), viewport)}" '
            'fill="none" vector-effect="non-scaling-stroke" />'
        )
    return paths


def _stop(stop: ResolvedStop, viewport: _Viewport) -> str:
    point = project_coordinate(stop.coordinate)
    x, y = viewport.screen(point)
    return (
        '<g class="stop">'
        f'<circle cx="{x:.2f}" cy="{y:.2f}" r="9" />'
        f'<text x="{x:.2f}" y="{y + 4:.2f}">{stop.index}</text>'
        f'</g>'
    )


def _highlight(highlight: ResolvedHighlight, viewport: _Viewport) -> str:
    point = project_coordinate(highlight.coordinate)
    x, y = viewport.screen(point)
    return f'<path class="highlight" d="M {x:.2f} {y - 6:.2f} L {x + 6:.2f} {y:.2f} L {x:.2f} {y + 6:.2f} L {x - 6:.2f} {y:.2f} Z" />'


def _park_markers(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    markers = []
    seen: set[str] = set()
    technical_park_coordinates = tuple(
        label.fallback for label in dataset.technical_labels if label.kind == "national_park"
    )
    for item in dataset.placemarks:
        placemark = item.placemark
        if placemark.geometry_type != "Point" or item.category != "parco":
            continue
        coordinate = placemark.coordinates[0]
        if any(abs(coordinate.longitude - park.longitude) < 0.15 and abs(coordinate.latitude - park.latitude) < 0.15 for park in technical_park_coordinates):
            continue
        x, y = viewport.screen(project_coordinate(coordinate))
        markers.append(f'<path class="national-park" d="M {x:.2f} {y - 7:.2f} L {x + 7:.2f} {y + 6:.2f} L {x - 7:.2f} {y + 6:.2f} Z" />')
        seen.add(placemark.name)
    for label in dataset.technical_labels:
        if label.kind != "national_park" or label.name in seen:
            continue
        x, y = viewport.screen(project_coordinate(label.fallback))
        markers.append(f'<path class="national-park" d="M {x:.2f} {y - 7:.2f} L {x + 7:.2f} {y + 6:.2f} L {x - 7:.2f} {y + 6:.2f} Z" />')
    return markers


def render_technical_map(dataset: TripDataset, geodata: NaturalEarthData) -> str:
    viewport = _viewport(dataset, geodata)
    labels = _place_labels(dataset, geodata, viewport)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="950" viewBox="0 0 1400 950">',
        '<style>',
        '.background{fill:#f8f8f4}.country{color:#eeeeea;stroke:#cccccc;stroke-width:1}.state{color:#ffffff;stroke:#555;stroke-width:1.5}',
        '.coastline{stroke:#1f5f99;stroke-width:1.2}.lake{color:#d9edf7;stroke:#7aa6c2;stroke-width:.8}.river{stroke:#7aa6c2;stroke-width:.8}',
        '.city{fill:#555}.stop-label,.highlight-label,.national-park-label{font-family:Arial,sans-serif;font-size:13px;fill:#111}.national-park-label{font-size:15px;font-weight:bold;fill:#1f5f35}',
        '.kmz-route{stroke:#d1493f;stroke-width:2.5}.stop circle{fill:#ffd95c;stroke:#222;stroke-width:1.2}.stop text{text-anchor:middle;font-family:Arial,sans-serif;font-size:11px;font-weight:bold}',
        '.highlight{fill:#111}.highlight-label{font-size:12px;fill:#111}.national-park{fill:#2f7d45;stroke:#174425;stroke-width:1}.label-leader{stroke:#555;stroke-width:.7;stroke-dasharray:3 2}',
        '</style>',
        '<rect class="background" width="1400" height="950" />',
        '<g id="country-boundaries">',
        *(_feature_path(feature, viewport, "country") for feature in geodata.countries),
        '</g>',
        '<g id="lakes">',
        *(_feature_path(feature, viewport, "lake") for feature in geodata.lakes),
        '</g>',
        '<g id="rivers">',
        *(_feature_path(feature, viewport, "river") for feature in geodata.rivers),
        '</g>',
        '<g id="state-boundaries">',
        *(_feature_path(feature, viewport, "state", fill="none") for feature in geodata.states),
        '</g>',
        '<g id="pacific-coastline">',
        *(_feature_path(feature, viewport, "coastline") for feature in geodata.coastlines),
        '</g>',
        '<g id="kmz-routes">',
        *_route_paths(dataset, viewport),
        '</g>',
        '<g id="major-cities">',
    ]
    for feature in geodata.places:
        coordinate = feature.parts[0][0]
        name = html.escape(str(feature.properties.get("NAME") or feature.properties.get("name") or ""))
        point = project_coordinate(coordinate)
        x, y = viewport.screen(point)
        lines.append(f'<circle class="city" cx="{x:.2f}" cy="{y:.2f}" r="3" data-city="{name}" />')
    lines.extend(
        [
            '</g>',
            '<g id="national-parks">',
            *_park_markers(dataset, viewport),
            '</g>',
            '<g id="itinerary-stops">',
            *(_stop(stop, viewport) for stop in dataset.stops),
            '</g>',
            '<g id="highlights">',
            *(_highlight(highlight, viewport) for highlight in dataset.highlights),
            '</g>',
            '<g id="label-leaders">',
            *(_leader(label) for label in labels if label.leader_start is not None),
            '</g>',
            '<g id="map-labels">',
            *(_label_svg(label) for label in labels),
            '</g>',
            '<text x="20" y="30" font-family="Arial,sans-serif" font-size="18" fill="#222">USA Ovest technical basemap - EPSG:5070</text>',
            '</svg>',
        ]
    )
    return "\n".join(lines)


def _pdf_point(point: ProjectedCoordinate, viewport: _Viewport) -> tuple[float, float]:
    x, y = viewport.screen(point)
    return _pdf_screen(x, y, viewport)


def _pdf_screen(x: float, y: float, viewport: _Viewport) -> tuple[float, float]:
    return x * 842 / viewport.width, 595 - y * 595 / viewport.height


def _pdf_path(parts: tuple[tuple[Coordinate, ...], ...], viewport: _Viewport) -> str:
    commands: list[str] = []
    for part in project_parts(parts):
        if not part:
            continue
        x, y = _pdf_point(part[0], viewport)
        commands.append(f"{x:.2f} {y:.2f} m")
        for point in part[1:]:
            x, y = _pdf_point(point, viewport)
            commands.append(f"{x:.2f} {y:.2f} l")
    return " ".join(commands)


def _pdf_circle(coordinate: Coordinate, viewport: _Viewport, radius: float) -> str:
    x, y = _pdf_point(project_coordinate(coordinate), viewport)
    k = 0.5522847498
    return (
        f"{x + radius:.2f} {y:.2f} m "
        f"{x + radius:.2f} {y + radius * k:.2f} {x + radius * k:.2f} {y + radius:.2f} {x:.2f} {y + radius:.2f} c "
        f"{x - radius * k:.2f} {y + radius:.2f} {x - radius:.2f} {y + radius * k:.2f} {x - radius:.2f} {y:.2f} c "
        f"{x - radius:.2f} {y - radius * k:.2f} {x - radius * k:.2f} {y - radius:.2f} {x:.2f} {y - radius:.2f} c "
        f"{x + radius * k:.2f} {y - radius:.2f} {x + radius:.2f} {y - radius * k:.2f} {x + radius:.2f} {y:.2f} c"
    )


def _pdf_text(text: str, coordinate: Coordinate, viewport: _Viewport, size: int = 7) -> str:
    x, y = _pdf_point(project_coordinate(coordinate), viewport)
    return _pdf_text_at(text, x + 5, y + 5, size)


def _pdf_text_at(text: str, x: float, y: float, size: int = 7) -> str:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /F1 {size} Tf {x:.2f} {y:.2f} Td ({escaped}) Tj ET"


def _write_pdf(path: Path, dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport) -> None:
    labels = _place_labels(dataset, geodata, viewport)
    commands = [
        "0.972 0.972 0.957 rg 0 0 842 595 re f",
        "0.93 0.93 0.91 rg 0.75 0.75 0.75 RG 0.5 w",
    ]
    commands.extend(f"{_pdf_path(feature.parts, viewport)} f" for feature in geodata.countries)
    commands.append("1 1 1 rg 0.25 0.25 0.25 RG 0.8 w")
    commands.extend(f"{_pdf_path(feature.parts, viewport)} S" for feature in geodata.states)
    commands.append("0.85 0.93 0.97 rg 0.48 0.65 0.76 RG 0.5 w")
    commands.extend(f"{_pdf_path(feature.parts, viewport)} f" for feature in geodata.lakes)
    commands.append("0.48 0.65 0.76 RG 0.5 w")
    commands.extend(f"{_pdf_path(feature.parts, viewport)} S" for feature in geodata.rivers)
    commands.append("0.12 0.37 0.6 RG 0.7 w")
    commands.extend(f"{_pdf_path(feature.parts, viewport)} S" for feature in geodata.coastlines)
    commands.append("0.82 0.27 0.25 RG 1.4 w")
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            commands.append(f"{_pdf_path((item.placemark.coordinates,), viewport)} S")
    commands.append("0.18 0.49 0.27 rg 0.09 0.27 0.15 RG 0.6 w")
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "Point" and item.category == "parco":
            x, y = _pdf_point(project_coordinate(item.placemark.coordinates[0]), viewport)
            commands.append(f"{x:.2f} {y + 4:.2f} m {x + 4:.2f} {y - 4:.2f} l {x - 4:.2f} {y - 4:.2f} l h B")
    for label in dataset.technical_labels:
        if label.kind == "national_park":
            x, y = _pdf_point(project_coordinate(label.fallback), viewport)
            commands.append(f"{x:.2f} {y + 4:.2f} m {x + 4:.2f} {y - 4:.2f} l {x - 4:.2f} {y - 4:.2f} l h B")
    commands.append("1 0.85 0.36 rg 0 0 0 RG 0.6 w")
    for stop in dataset.stops:
        commands.append(f"{_pdf_circle(stop.coordinate, viewport, 5)} B")
        commands.append(_pdf_text(str(stop.index), stop.coordinate, viewport, 6))
    commands.append("0 0 0 rg 0 0 0 RG")
    for highlight in dataset.highlights:
        x, y = _pdf_point(project_coordinate(highlight.coordinate), viewport)
        commands.append(f"{x:.2f} {y + 4:.2f} m {x + 4:.2f} {y:.2f} l {x:.2f} {y - 4:.2f} l {x - 4:.2f} {y:.2f} l h f")
    for feature in geodata.places:
        coordinate = feature.parts[0][0]
        commands.append(f"{_pdf_circle(coordinate, viewport, 2)} f")
    commands.append("0.33 0.33 0.33 RG 0.4 w")
    for label in labels:
        if label.leader_start is not None and label.leader_end is not None:
            x1, y1 = _pdf_screen(label.leader_start[0], label.leader_start[1], viewport)
            x2, y2 = _pdf_screen(label.leader_end[0], label.leader_end[1], viewport)
            commands.append(f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")
    commands.append("0 0 0 rg")
    for label in labels:
        x, y = _pdf_screen(label.x, label.y, viewport)
        size = 8 if label.candidate.kind == "national_park" else 6
        commands.append(_pdf_text_at(label.candidate.text, x, y, size))
    commands.append("BT /F1 12 Tf 20 575 Td (USA Ovest technical basemap - EPSG:5070) Tj ET")
    content = "\n".join(commands).encode("ascii", errors="ignore")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{index} 0 obj\n".encode("ascii"))
        data.extend(obj)
        data.extend(b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(bytes(data))


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def _set_pixel(image: bytearray, width: int, height: int, x: int, y: int, color: tuple[int, int, int]) -> None:
    if 0 <= x < width and 0 <= y < height:
        offset = (y * width + x) * 3
        image[offset : offset + 3] = bytes(color)


def _draw_line(
    image: bytearray,
    width: int,
    height: int,
    start: tuple[float, float],
    end: tuple[float, float],
    color: tuple[int, int, int],
    thickness: int = 1,
) -> None:
    x0, y0 = round(start[0]), round(start[1])
    x1, y1 = round(end[0]), round(end[1])
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    error = dx + dy
    while True:
        for ox in range(-thickness // 2, thickness // 2 + 1):
            for oy in range(-thickness // 2, thickness // 2 + 1):
                _set_pixel(image, width, height, x0 + ox, y0 + oy, color)
        if x0 == x1 and y0 == y1:
            break
        twice = 2 * error
        if twice >= dy:
            error += dy
            x0 += sx
        if twice <= dx:
            error += dx
            y0 += sy


def _draw_parts(
    image: bytearray,
    width: int,
    height: int,
    parts: tuple[tuple[Coordinate, ...], ...],
    viewport: _Viewport,
    color: tuple[int, int, int],
    thickness: int = 1,
) -> None:
    for part in project_parts(parts):
        for start, end in zip(part, part[1:]):
            _draw_line(image, width, height, viewport.screen(start), viewport.screen(end), color, thickness)


def _draw_circle(
    image: bytearray,
    width: int,
    height: int,
    center: tuple[float, float],
    radius: int,
    color: tuple[int, int, int],
) -> None:
    cx, cy = round(center[0]), round(center[1])
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius**2:
                _set_pixel(image, width, height, x, y, color)


_TEXT_GLYPHS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("111", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("111", "100", "100", "100", "111"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("111", "100", "101", "101", "111"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("101", "111", "111", "111", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("111", "101", "111", "100", "100"),
    "Q": ("111", "101", "101", "111", "001"),
    "R": ("111", "101", "111", "110", "101"),
    "S": ("111", "100", "111", "001", "111"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
    " ": ("000", "000", "000", "000", "000"),
    "/": ("001", "001", "010", "100", "100"),
    "-": ("000", "000", "111", "000", "000"),
    ".": ("000", "000", "000", "000", "010"),
}


def _draw_text(
    image: bytearray,
    width: int,
    height: int,
    text: str,
    origin: tuple[float, float],
    color: tuple[int, int, int],
    centered: bool = False,
) -> None:
    scale = 2
    glyph_width = 3 * scale
    normalized = text.upper()
    total_width = len(normalized) * glyph_width + max(0, len(normalized) - 1) * scale
    x0 = round(origin[0] - total_width / 2) if centered else round(origin[0])
    y0 = round(origin[1] - 5 * scale / 2) if centered else round(origin[1])
    for index, character in enumerate(normalized):
        pattern = _TEXT_GLYPHS.get(character, _TEXT_GLYPHS[" "])
        if pattern is None:
            continue
        x_base = x0 + index * (glyph_width + scale)
        for row_index, row in enumerate(pattern):
            for col_index, value in enumerate(row):
                if value == "1":
                    for ox in range(scale):
                        for oy in range(scale):
                            _set_pixel(
                                image,
                                width,
                                height,
                                x_base + col_index * scale + ox,
                                y0 + row_index * scale + oy,
                                color,
                            )


def _draw_number(
    image: bytearray,
    width: int,
    height: int,
    text: str,
    center: tuple[float, float],
    color: tuple[int, int, int],
) -> None:
    _draw_text(image, width, height, text, center, color, centered=True)


def _write_png(path: Path, dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport) -> None:
    width, height = viewport.width, viewport.height
    labels = _place_labels(dataset, geodata, viewport)
    image = bytearray(b"\xf8\xf8\xf4" * width * height)
    for feature in geodata.countries:
        _draw_parts(image, width, height, feature.parts, viewport, (200, 200, 200), 1)
    for feature in geodata.lakes:
        _draw_parts(image, width, height, feature.parts, viewport, (122, 166, 194), 1)
    for feature in geodata.rivers:
        _draw_parts(image, width, height, feature.parts, viewport, (122, 166, 194), 1)
    for feature in geodata.states:
        _draw_parts(image, width, height, feature.parts, viewport, (55, 55, 55), 2)
    for feature in geodata.coastlines:
        _draw_parts(image, width, height, feature.parts, viewport, (31, 95, 153), 2)
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            _draw_parts(image, width, height, (item.placemark.coordinates,), viewport, (209, 73, 63), 3)
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "Point" and item.category == "parco":
            center = viewport.screen(project_coordinate(item.placemark.coordinates[0]))
            _draw_line(image, width, height, (center[0], center[1] - 7), (center[0] + 7, center[1] + 6), (47, 125, 69), 2)
            _draw_line(image, width, height, (center[0] + 7, center[1] + 6), (center[0] - 7, center[1] + 6), (47, 125, 69), 2)
            _draw_line(image, width, height, (center[0] - 7, center[1] + 6), (center[0], center[1] - 7), (47, 125, 69), 2)
    for label in dataset.technical_labels:
        if label.kind == "national_park":
            center = viewport.screen(project_coordinate(label.fallback))
            _draw_line(image, width, height, (center[0], center[1] - 7), (center[0] + 7, center[1] + 6), (47, 125, 69), 2)
            _draw_line(image, width, height, (center[0] + 7, center[1] + 6), (center[0] - 7, center[1] + 6), (47, 125, 69), 2)
            _draw_line(image, width, height, (center[0] - 7, center[1] + 6), (center[0], center[1] - 7), (47, 125, 69), 2)
    for feature in geodata.places:
        center = viewport.screen(project_coordinate(feature.parts[0][0]))
        _draw_circle(image, width, height, center, 4, (34, 34, 34))
    for highlight in dataset.highlights:
        center = viewport.screen(project_coordinate(highlight.coordinate))
        _draw_line(image, width, height, (center[0], center[1] - 6), (center[0] + 6, center[1]), (17, 17, 17), 2)
        _draw_line(image, width, height, (center[0] + 6, center[1]), (center[0], center[1] + 6), (17, 17, 17), 2)
        _draw_line(image, width, height, (center[0], center[1] + 6), (center[0] - 6, center[1]), (17, 17, 17), 2)
        _draw_line(image, width, height, (center[0] - 6, center[1]), (center[0], center[1] - 6), (17, 17, 17), 2)
    for stop in dataset.stops:
        center = viewport.screen(project_coordinate(stop.coordinate))
        _draw_circle(image, width, height, center, 10, (255, 217, 92))
        _draw_number(image, width, height, str(stop.index), center, (0, 0, 0))
    for label in labels:
        if label.leader_start is not None and label.leader_end is not None:
            _draw_line(image, width, height, label.leader_start, label.leader_end, (85, 85, 85), 1)
    for label in labels:
        color = (31, 95, 53) if label.candidate.kind == "national_park" else (17, 17, 17)
        _draw_text(image, width, height, label.candidate.text, (label.x, label.y - 10), color, centered=label.anchor == "middle")
    raw = b"".join(b"\x00" + image[row * width * 3 : (row + 1) * width * 3] for row in range(height))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(raw, 9))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def write_technical_map(
    dataset: TripDataset,
    geodata: NaturalEarthData,
    output_dir: Path | str,
) -> tuple[Path, Path, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    svg_path = output / "map-technical.svg"
    pdf_path = output / "map-technical.pdf"
    png_path = output / "map-technical.png"
    svg = render_technical_map(dataset, geodata)
    svg_path.write_text(svg, encoding="utf-8")
    viewport = _viewport(dataset, geodata)
    _write_pdf(pdf_path, dataset, geodata, viewport)
    _write_png(png_path, dataset, geodata, viewport)
    return svg_path, pdf_path, png_path
