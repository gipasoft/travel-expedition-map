from __future__ import annotations

from pathlib import Path
import html
import re
import struct
import zlib

from .classification import normalize_name
from .dataset import TripDataset
from .geodata import GeoFeature, NaturalEarthData
from .models import Coordinate
from .poster_design import compass_rose, paper_defs, paper_overlay, pine_tree, font_style_block, photo_medallion, photo_strip, terrain_tints, quote_ribbon, mini_usa
from .projection import project_coordinate, project_parts
from .render_browser import Runner, render_svg_to_pdf, render_svg_to_png
from .technical_map import (
    _Box,
    _Viewport,
    _draw_circle,
    _draw_line,
    _draw_number,
    _draw_text,
    _label_candidates,
    _path_data,
    _png_chunk,
    _set_pixel,
    _viewport,
)


POSTER_WIDTH = 594
POSTER_HEIGHT = 420
OUTER_MARGIN = 8
MAP_X = OUTER_MARGIN
MAP_Y = OUTER_MARGIN
MAP_WIDTH = 452
MAP_HEIGHT = 404
SIDEBAR_X = 468
SIDEBAR_Y = OUTER_MARGIN
SIDEBAR_WIDTH = 118
SIDEBAR_HEIGHT = 404
MAP_SCALE_POLISH = 1.05
FONTS_DIR = Path(__file__).resolve().parent.parent / "assets/fonts"
MAJOR_STOP_NAMES = (
    "Los Angeles",
    "Grand Canyon",
    "Monument Valley",
    "Las Vegas",
    "Yosemite",
    "San Francisco",
    "Big Sur",
    "Big Sur / Morro Bay",
    "Morro Bay",
)
SECONDARY_STOP_NAMES = (
    "Bridgeport / Lee Vining",
)
ICONIC_HIGHLIGHTS = frozenset(
    {
        "Golden Gate Bridge",
        "Bixby Bridge",
        "Half Dome",
        "Horseshoe Bend",
        "Antelope Canyon",
        "Sphere Las Vegas",
    }
)


def _poster_viewport(dataset: TripDataset, geodata: NaturalEarthData) -> _Viewport:
    base = _viewport(dataset, geodata)
    return _Viewport(
        base.min_x,
        base.min_y,
        base.max_x,
        base.max_y,
        width=MAP_WIDTH,
        height=MAP_HEIGHT,
        padding=-5,
    )


def _feature_path(feature: GeoFeature, viewport: _Viewport, css_class: str, fill: str = "none") -> str:
    return (
        f'<path class="{css_class}" d="{_path_data(feature.parts, viewport)}" '
        f'fill="{fill}" vector-effect="non-scaling-stroke" />'
    )


def _route_paths(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    paths = []
    for item in dataset.placemarks:
        placemark = item.placemark
        if placemark.geometry_type == "LineString":
            paths.append(
                f'<path class="poster-route" d="{_path_data((placemark.coordinates,), viewport)}" '
                'fill="none" vector-effect="non-scaling-stroke" />'
            )
    return paths


def _park_markers(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    markers: list[str] = []
    technical_park_coordinates = tuple(
        label.fallback for label in dataset.technical_labels if label.kind == "national_park"
    )
    for item in dataset.placemarks:
        placemark = item.placemark
        if placemark.geometry_type != "Point" or item.category != "parco":
            continue
        coordinate = placemark.coordinates[0]
        if any(
            abs(coordinate.longitude - park.longitude) < 0.15
            and abs(coordinate.latitude - park.latitude) < 0.15
            for park in technical_park_coordinates
        ):
            continue
        x, y = viewport.screen(project_coordinate(coordinate))
        markers.append(pine_tree(x, y, 1.1))
    for label in dataset.technical_labels:
        if label.kind != "national_park":
            continue
        x, y = viewport.screen(project_coordinate(label.fallback))
        markers.append(pine_tree(x, y, 1.1))
    return markers


def _stop_marker(index: int, coordinate: Coordinate, viewport: _Viewport) -> str:
    x, y = viewport.screen(project_coordinate(coordinate))
    return (
        '<g class="poster-stop">'
        f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4.7" />'
        f'<text x="{x:.2f}" y="{y + 1.7:.2f}">{index}</text>'
        '</g>'
    )


def _highlight_marker(coordinate: Coordinate, viewport: _Viewport) -> str:
    x, y = viewport.screen(project_coordinate(coordinate))
    return (
        f'<path class="poster-highlight" d="M {x:.2f} {y - 3.3:.2f} '
        f'L {x + 3.3:.2f} {y:.2f} L {x:.2f} {y + 3.3:.2f} '
        f'L {x - 3.3:.2f} {y:.2f} Z" />'
    )


def _highlight_callouts(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    callouts: list[str] = []
    for highlight in dataset.highlights:
        if highlight.name not in ICONIC_HIGHLIGHTS:
            continue
        x, y = viewport.screen(project_coordinate(highlight.coordinate))
        name = html.escape(highlight.name)
        callouts.extend(
            [
                f'<circle class="poster-callout-halo" cx="{x:.2f}" cy="{y:.2f}" r="5.7" data-callout="{name}" />',
                f'<circle class="poster-callout-dot" cx="{x:.2f}" cy="{y:.2f}" r="1.25" data-callout="{name}" />',
            ]
        )
    return callouts


def _useful_city_names(dataset: TripDataset) -> set[str]:
    useful = {"los angeles", "las vegas", "san francisco", "page"}
    useful.update(normalize_name(stop.name) for stop in dataset.stops)
    return useful


def _city_markers(dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport) -> list[str]:
    markers = []
    useful = _useful_city_names(dataset)
    for feature in geodata.places:
        name = str(feature.properties.get("NAME") or feature.properties.get("name") or "")
        if normalize_name(name) not in useful:
            continue
        x, y = viewport.screen(project_coordinate(feature.parts[0][0]))
        markers.append(f'<circle class="poster-city" cx="{x:.2f}" cy="{y:.2f}" r="1.7" data-city="{html.escape(name)}" />')
    return markers


def _find_stop_coordinate(dataset: TripDataset, names: tuple[str, ...], fallback: Coordinate) -> Coordinate:
    normalized = tuple(normalize_name(name) for name in names)
    for stop in dataset.stops:
        stop_name = normalize_name(stop.name)
        if any(name in stop_name or stop_name in name for name in normalized):
            return stop.coordinate
    return fallback


def _major_stop_labels(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    definitions = (
        ("Los Angeles", ("Los Angeles",), Coordinate(-118.2437, 34.0522), 8, 11, "start"),
        ("Grand Canyon", ("Grand Canyon",), Coordinate(-112.1129, 36.1069), 8, -8, "start"),
        ("Monument Valley", ("Monument Valley",), Coordinate(-110.0985, 36.9980), 8, -8, "start"),
        ("Las Vegas", ("Las Vegas",), Coordinate(-115.1398, 36.1699), 8, 10, "start"),
        ("San Francisco", ("San Francisco",), Coordinate(-122.4194, 37.7749), 12, -16, "start"),
        ("Big Sur", ("Big Sur", "Big Sur / Morro Bay", "Morro Bay"), Coordinate(-121.8081, 36.2704), -8, 12, "end"),
    )
    labels = ['<g id="major-stop-labels">']
    for label, names, fallback, dx, dy, anchor in definitions:
        coordinate = _find_stop_coordinate(dataset, names, fallback)
        x, y = viewport.screen(project_coordinate(coordinate))
        x = min(max(x + dx, 8), viewport.width - 8)
        y = min(max(y + dy, 10), viewport.height - 8)
        labels.append(
            f'<text class="major-stop-label" x="{x:.2f}" y="{y:.2f}" '
            f'text-anchor="{anchor}" data-major-stop="{html.escape(label)}">{html.escape(label)}</text>'
        )
    labels.append("</g>")
    return labels


def _secondary_stop_labels(dataset: TripDataset, viewport: _Viewport) -> list[str]:
    labels = ['<g id="secondary-stop-labels">']
    secondary_names = tuple(normalize_name(name) for name in SECONDARY_STOP_NAMES)
    for stop in dataset.stops:
        stop_name = normalize_name(stop.name)
        if not any(name in stop_name or stop_name in name for name in secondary_names):
            continue
        x, y = viewport.screen(project_coordinate(stop.coordinate))
        x = min(max(x + 7, 8), viewport.width - 8)
        y = min(max(y - 9, 10), viewport.height - 8)
        labels.append(
            f'<text class="secondary-stop-label" x="{x:.2f}" y="{y:.2f}" '
            f'text-anchor="start" data-secondary-stop="{html.escape(stop.name)}">{html.escape(stop.name)}</text>'
        )
    labels.append("</g>")
    return labels


def _state_labels(viewport: _Viewport) -> list[str]:
    definitions = (
        ("California", Coordinate(-119.7, 37.2)),
        ("Nevada", Coordinate(-116.2, 38.8)),
        ("Arizona", Coordinate(-112.5, 34.7)),
        ("Utah", Coordinate(-111.7, 39.2)),
    )
    labels = ['<g id="state-labels">']
    for label, coordinate in definitions:
        x, y = viewport.screen(project_coordinate(coordinate))
        x = min(max(x, 16), viewport.width - 16)
        y = min(max(y, 18), viewport.height - 16)
        labels.append(
            f'<text class="state-label" x="{x:.2f}" y="{y:.2f}" '
            f'text-anchor="middle" data-state-label="{label}">{label}</text>'
        )
    labels.append("</g>")
    return labels


def _poster_label_class(kind: str) -> str:
    return {
        "stop": "poster-stop-label",
        "national_park": "poster-national-park-label",
        "highlight": "poster-highlight-label",
    }[kind]


def _clean_label_text(text: str) -> str:
    normalized = normalize_name(text)
    canonical = (
        ("bryce canyon", "Bryce Canyon National Park"),
        ("grand canyon south rim", "Grand Canyon South Rim"),
        ("parco nazionale del grand canyon", "Grand Canyon South Rim"),
        ("yosemite", "Yosemite National Park"),
        ("sequoia national", "Sequoia National Park"),
        ("parco nazionale di sequoia", "Sequoia National Park"),
        ("zion", "Zion National Park"),
        ("death valley", "Death Valley"),
        ("valle della morte", "Death Valley"),
        ("monument valley", "Monument Valley"),
        ("joshua tree", "Joshua Tree National Park"),
    )
    for needle, label in canonical:
        if needle in normalized:
            return label
    cleaned = re.sub(
        r",\s*(California|Nevada|Arizona|Utah)(?:,\s*Stati Uniti)?$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r",\s*Stati Uniti$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def _label_rank(text: str, kind: str) -> str:
    if kind == "highlight":
        return "secondary"
    if text in {"Yosemite National Park", "San Francisco", "Los Angeles", "Las Vegas"}:
        return "primary"
    if kind in {"stop", "national_park"}:
        return "primary"
    return "secondary"


def _poster_label_candidates(dataset: TripDataset, geodata: NaturalEarthData):  # type: ignore[no-untyped-def]
    deduped = {}
    for candidate in _label_candidates(dataset, geodata):
        cleaned_text = _clean_label_text(candidate.text)
        if not cleaned_text:
            continue
        cleaned = type(candidate)(
            cleaned_text,
            candidate.coordinate,
            candidate.kind,
            candidate.priority,
            candidate.default_dx,
            candidate.default_dy,
            candidate.anchor,
        )
        key = cleaned_text
        if key not in deduped or cleaned.priority > deduped[key].priority:
            deduped[key] = cleaned
    return sorted(deduped.values(), key=lambda value: (-value.priority, value.text))


def _poster_text_box(text: str, x: float, y: float, css_class: str, anchor: str) -> _Box:
    size = {
        "poster-national-park-label": 5.6,
        "poster-stop-label": 5.2,
        "poster-highlight-label": 4.6,
    }[css_class]
    width = max(9, len(text) * size * 0.55)
    height = size + 2.2
    if anchor == "end":
        x1 = x - width
    elif anchor == "middle":
        x1 = x - width / 2
    else:
        x1 = x
    return _Box(x1 - 1.5, y - height + 1, x1 + width + 1.5, y + 1.5)


def _poster_marker_box(coordinate: Coordinate, viewport: _Viewport, radius: float, padding: float) -> _Box:
    x, y = viewport.screen(project_coordinate(coordinate))
    value = radius + padding
    return _Box(x - value, y - value, x + value, y + value)


def _poster_offsets(candidate, override_dx: float, override_dy: float) -> list[tuple[float, float]]:  # type: ignore[no-untyped-def]
    scale = 0.32
    defaults = {
        "stop": (0, -9),
        "national_park": (4, -5),
        "highlight": (5, 8),
    }
    first = (override_dx * scale, override_dy * scale) if override_dx or override_dy else defaults[candidate.kind]
    offsets = [
        first,
        defaults[candidate.kind],
        (12, -9),
        (14, 10),
        (-14, -9),
        (-16, 10),
        (24, -14),
        (27, 14),
        (-27, -14),
        (-30, 14),
        (0, -21),
        (0, 23),
        (38, -18),
        (-42, -18),
        (42, 20),
        (-46, 20),
    ]
    for radius in (52, 70, 92, 118, 148):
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


def _place_poster_labels(dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport):  # type: ignore[no-untyped-def]
    occupied = [_poster_marker_box(stop.coordinate, viewport, 5, 4) for stop in dataset.stops]
    occupied.extend(_poster_marker_box(highlight.coordinate, viewport, 3.5, 4) for highlight in dataset.highlights)
    occupied.extend(_poster_marker_box(feature.parts[0][0], viewport, 2, 3) for feature in geodata.places)
    placed = []
    overrides = dataset.label_overrides or {}
    major_stop_names = tuple(normalize_name(name) for name in MAJOR_STOP_NAMES)
    secondary_stop_names = tuple(normalize_name(name) for name in SECONDARY_STOP_NAMES)
    for candidate in _poster_label_candidates(dataset, geodata):
        candidate_name = normalize_name(candidate.text)
        if candidate.kind == "stop" and any(name in candidate_name or candidate_name in name for name in major_stop_names):
            continue
        if candidate.kind == "stop" and any(
            name in candidate_name or candidate_name in name for name in secondary_stop_names
        ):
            continue
        origin = viewport.screen(project_coordinate(candidate.coordinate))
        override = overrides.get(candidate.text)
        anchor = override.anchor if override else candidate.anchor
        override_dx = override.dx if override else 0
        override_dy = override.dy if override else 0
        manual_displacement = bool(override_dx or override_dy)
        fallback = None
        for dx, dy in _poster_offsets(candidate, override_dx, override_dy):
            x = origin[0] + dx
            y = origin[1] + dy
            css_class = _poster_label_class(candidate.kind)
            box = _poster_text_box(candidate.text, x, y, css_class, anchor)
            leader = manual_displacement and candidate.kind == "highlight" and candidate.text in {
                "Golden Gate Bridge",
                "Alcatraz",
                "Half Dome",
            }
            label = type(
                "_PosterPlacedLabel",
                (),
                {
                    "candidate": candidate,
                    "x": x,
                    "y": y,
                    "anchor": anchor,
                    "box": box,
                    "leader_start": origin if leader else None,
                    "leader_end": (x, y - 1.5) if leader else None,
                },
            )()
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


def _poster_label_svg(label) -> str:  # type: ignore[no-untyped-def]
    text = html.escape(label.candidate.text)
    rank = _label_rank(label.candidate.text, label.candidate.kind)
    return (
        f'<text class="{_poster_label_class(label.candidate.kind)}" x="{label.x:.2f}" y="{label.y:.2f}" '
        f'text-anchor="{label.anchor}" data-label="{text}" data-priority="{label.candidate.priority}" '
        f'data-label-rank="{rank}" data-box="{label.box.data()}">{text}</text>'
    )


def _leader_svg(label) -> str:  # type: ignore[no-untyped-def]
    if label.leader_start is None or label.leader_end is None:
        return ""
    return (
        f'<line class="poster-label-leader" x1="{label.leader_start[0]:.2f}" y1="{label.leader_start[1]:.2f}" '
        f'x2="{label.leader_end[0]:.2f}" y2="{label.leader_end[1]:.2f}" />'
    )


def _text(x: float, y: float, css_class: str, value: str) -> str:
    return f'<text class="{css_class}" x="{x:.2f}" y="{y:.2f}">{html.escape(value)}</text>'


def _timeline_date(date: str) -> str:
    return f"{date[8:10]}/{date[5:7]}" if len(date) >= 10 else date


def _sidebar(geodata: NaturalEarthData | None = None) -> list[str]:
    mini = mini_usa(
        geodata.states if geodata is not None else (),
        SIDEBAR_X + 8,
        230,
        20,
    )
    ribbon = quote_ribbon(
        SIDEBAR_X + 8,
        390,
        102,
        "Not all those who wander are lost.",
        "— J.R.R. Tolkien",
    )
    return [
        '<g id="poster-sidebar">',
        f'<rect class="sidebar-panel" x="{SIDEBAR_X}" y="{SIDEBAR_Y}" width="{SIDEBAR_WIDTH}" height="{SIDEBAR_HEIGHT}" />',
        _text(SIDEBAR_X + 8, SIDEBAR_Y + 16, "sidebar-kicker", "EXPEDITION MAP"),
        _text(SIDEBAR_X + 8, SIDEBAR_Y + 32, "poster-title", "USA WESTERN PARKS"),
        _text(SIDEBAR_X + 8, SIDEBAR_Y + 45, "poster-title", "EXPEDITION 2026"),
        f'<text class="sidebar-subtitle" x="{SIDEBAR_X + 8:.2f}" y="{SIDEBAR_Y + 61:.2f}">California &#8226; Nevada &#8226; Arizona &#8226; Utah</text>',
        _text(SIDEBAR_X + 8, SIDEBAR_Y + 75, "sidebar-date", "7-28 October 2026"),
        '<g id="expedition-summary">',
        _text(SIDEBAR_X + 8, 102, "section-title", "Expedition Summary"),
        _text(SIDEBAR_X + 8, 119, "stat-value", "22 giorni"),
        _text(SIDEBAR_X + 8, 134, "stat-value", "circa 5000 km"),
        _text(SIDEBAR_X + 8, 149, "stat-value", "4 stati"),
        _text(SIDEBAR_X + 8, 164, "stat-value", "21 pernottamenti"),
        _text(SIDEBAR_X + 8, 178, "summary-detail", "8 National Parks +"),
        _text(SIDEBAR_X + 8, 184, "summary-detail", "Monument Valley Tribal Park"),
        '</g>',
        '<g id="national-parks-summary">',
        _text(SIDEBAR_X + 8, 194, "section-title", "National Parks"),
        _text(SIDEBAR_X + 8, 210, "sidebar-body", "8 National Parks"),
        _text(SIDEBAR_X + 8, 222, "sidebar-body", "+ Monument Valley Tribal Park"),
        '</g>',
        mini,
        '<g id="route-overview">',
        _text(SIDEBAR_X + 8, 252, "section-title", "Route Overview"),
        f'<line class="legend-route" x1="{SIDEBAR_X + 8}" y1="268" x2="{SIDEBAR_X + 30}" y2="268" />',
        _text(SIDEBAR_X + 36, 270, "legend-label", "Expedition route"),
        f'<circle class="legend-stop" cx="{SIDEBAR_X + 15}" cy="286" r="4.5" />',
        _text(SIDEBAR_X + 36, 289, "legend-label", "Numbered overnight stops"),
        f'<path class="legend-park" d="M {SIDEBAR_X + 15} 303 L {SIDEBAR_X + 19} 310 L {SIDEBAR_X + 11} 310 Z" />',
        _text(SIDEBAR_X + 36, 309, "legend-label", "Parks and monuments"),
        '</g>',
        ribbon,
        '</g>',
    ]


def _timeline(dataset: TripDataset) -> list[str]:
    entries = dataset.timeline or tuple(
        entry
        for index, entry in enumerate(
            (type("_Timeline", (), {"date": stop.date or "", "stop": stop.name})() for stop in dataset.stops),
            start=1,
        )
        if index in {1, 4, 8, 12, 14, 16}
    )
    lines = [
        '<g id="poster-timeline">',
        _text(SIDEBAR_X + 8, 324, "section-title", "Timeline"),
    ]
    y = 336
    for entry in entries:
        date = _timeline_date(entry.date)
        lines.append(_text(SIDEBAR_X + 8, y, "timeline-date", date))
        lines.append(_text(SIDEBAR_X + 27, y, "timeline-stop", entry.stop))
        y += 5.25
    lines.append('</g>')
    return lines


_LANDMARK_COORDS: dict[str, Coordinate] = {
    "half_dome": Coordinate(-119.5332, 37.7459),
    "yosemite_falls": Coordinate(-119.5965, 37.7566),
    "golden_gate": Coordinate(-122.4783, 37.8199),
    "grand_canyon": Coordinate(-112.1129, 36.1069),
    "antelope_canyon": Coordinate(-111.3743, 36.8619),
    "bryce": Coordinate(-112.1871, 37.5930),
    "zion": Coordinate(-112.9479, 37.2982),
    "monument_valley": Coordinate(-110.1734, 36.9980),
    "bixby_bridge": Coordinate(-121.9015, 36.3717),
    "horseshoe_bend": Coordinate(-111.5104, 36.8791),
    "sequoia": Coordinate(-118.5658, 36.4864),
    "las_vegas": Coordinate(-115.1398, 36.1699),
    "death_valley": Coordinate(-116.8656, 36.4632),
}

# Medallion anchors (cx, cy in map-local coords) for each key, placed around margins
# so they don't clutter the route.  Only keys that appear in `photos` are rendered.
_MEDALLION_ANCHORS: dict[str, tuple[float, float]] = {
    "golden_gate":    (22, 30),
    "half_dome":      (22, 80),
    "grand_canyon":   (22, 160),
    "antelope_canyon":(22, 230),
    "monument_valley":(22, 300),
    "horseshoe_bend": (22, 360),
    "bixby_bridge":   (420, 30),
    "zion":           (420, 100),
    "bryce":          (420, 170),
    "sequoia":        (420, 240),
    "death_valley":   (420, 310),
    "las_vegas":      (420, 370),
    "yosemite_falls": (22, 130),
}

_MEDALLION_RADIUS = 16.0


def _photo_medallions(
    dataset: TripDataset,
    viewport: _Viewport,
    photos: dict[str, str],
) -> list[str]:
    result = []
    for key, data_uri in photos.items():
        coord = _LANDMARK_COORDS.get(key)
        anchor = _MEDALLION_ANCHORS.get(key)
        if coord is None or anchor is None:
            continue
        target_x, target_y = viewport.screen(project_coordinate(coord))
        label = key.replace("_", " ").title()
        result.append(
            photo_medallion(
                anchor[0], anchor[1], _MEDALLION_RADIUS,
                data_uri, label,
                target=(target_x, target_y),
            )
        )
    return result


def _photo_strip_group(photos: dict[str, str]) -> list[str]:
    """Build the 'I momenti imperdibili' strip group for the bottom of the map area.

    Returns an empty list when no photos are provided so the strip is omitted entirely.
    """
    if not photos:
        return []
    entries: list[tuple[str, str]] = []
    for key in _STRIP_KEY_ORDER:
        if key in photos and len(entries) < 6:
            entries.append((photos[key], _STRIP_CAPTIONS.get(key, key.replace("_", " ").title())))
    if not entries:
        return []
    title = (
        f'<text class="strip-section-title" x="{_STRIP_X:.1f}" y="{_STRIP_Y - 3:.1f}" '
        'text-anchor="start" font-family="\'Cinzel\',Georgia,serif" '
        'font-size="3.5px" fill="#7b4e2d" letter-spacing="1px">'
        'I MOMENTI IMPERDIBILI</text>'
    )
    strip = photo_strip(entries, _STRIP_X, _STRIP_Y, _STRIP_WIDTH, _STRIP_HEIGHT)
    return [title, strip]


_STRIP_KEY_ORDER = (
    "yosemite_falls",
    "sequoia",
    "bixby_bridge",
    "zion",
    "grand_canyon",
    "golden_gate",
    "half_dome",
    "bryce",
    "antelope_canyon",
    "monument_valley",
    "horseshoe_bend",
    "death_valley",
)

_STRIP_CAPTIONS: dict[str, str] = {
    "yosemite_falls": "Yosemite Falls",
    "sequoia": "Giant Sequoias",
    "bixby_bridge": "Bixby Bridge",
    "zion": "Zion",
    "grand_canyon": "Grand Canyon",
    "golden_gate": "Golden Gate Bridge",
    "half_dome": "Half Dome",
    "bryce": "Bryce Canyon",
    "antelope_canyon": "Antelope Canyon",
    "monument_valley": "Monument Valley",
    "horseshoe_bend": "Horseshoe Bend",
    "death_valley": "Death Valley",
    "las_vegas": "Las Vegas",
}

# Photo strip band — sits in the lower margin of the map area (below the route)
_STRIP_X = 14.0
_STRIP_Y = 378.0
_STRIP_WIDTH = 430.0
_STRIP_HEIGHT = 34.0


def render_poster_map(dataset: TripDataset, geodata: NaturalEarthData, photos: dict[str, str] | None = None) -> str:
    if photos is None:
        photos = {}
    viewport = _poster_viewport(dataset, geodata)
    labels = _place_poster_labels(dataset, geodata, viewport)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="594mm" height="420mm" viewBox="0 0 594 420" data-phase="3" data-projection="EPSG:5070">',
        paper_defs(),
        '<title>USA WESTERN PARKS EXPEDITION 2026</title>',
        '<desc>California - Nevada - Arizona - Utah; 7-28 October 2026; 22 giorni; circa 5000 km; 4 stati; 8 National Parks + Monument Valley Tribal Park; 21 pernottamenti.</desc>',
        '<style>',
        font_style_block(FONTS_DIR),
        '.poster-background{fill:#efe5cf}.poster-paper-grain{fill:#d6c5a6;opacity:.16}.map-frame{fill:#f5eddc;stroke:#5a4934;stroke-width:.7}.sidebar-panel{fill:#f7efdd;stroke:#5a4934;stroke-width:.7}',
        '.poster-country{color:#e7dbc5;stroke:#d1c1a5;stroke-width:.45}.poster-state{stroke:#6e604e;stroke-width:.55}.poster-coastline{stroke:#7eabc0;stroke-width:.7}.poster-lake{color:#d8e8ec;stroke:#8db2bf;stroke-width:.35}.poster-river{stroke:#8db2bf;stroke-width:.35}',
        '.poster-route{stroke:#a9402e;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}.poster-stop circle,.legend-stop{fill:#f0c84b;stroke:#33291b;stroke-width:.65}.poster-stop text{font-family:Georgia,Times New Roman,serif;font-size:4.8px;font-weight:bold;text-anchor:middle;fill:#1f1a13}',
        '.poster-highlight{fill:#2d2720}.poster-national-park,.legend-park{fill:#56865a;stroke:#2d5636;stroke-width:.45}.poster-city{fill:#40382d;opacity:.85}.poster-label-leader{stroke:#6b6256;stroke-width:.28;stroke-dasharray:1.5 1.3}',
        '.poster-callout-halo{fill:none;stroke:#a9402e;stroke-width:.55;opacity:.62}.poster-callout-dot{fill:#a9402e;stroke:#f5eddc;stroke-width:.35;opacity:.9}',
        '.poster-stop-label,.poster-highlight-label,.poster-national-park-label{font-family:Georgia,Times New Roman,serif;font-size:5px;fill:#241f19}.poster-national-park-label{font-size:5.6px;font-weight:bold;fill:#315c39}.poster-highlight-label{font-size:4.6px}.poster-stop-label{font-size:5.2px;font-weight:bold}',
        '.major-stop-label{font-family:Georgia,Times New Roman,serif;font-size:6.2px;font-weight:bold;fill:#211b14;paint-order:stroke;stroke:#f5eddc;stroke-width:1.6px}.secondary-stop-label{font-family:Georgia,Times New Roman,serif;font-size:4.5px;fill:#4b4032;opacity:.68;paint-order:stroke;stroke:#f5eddc;stroke-width:.9px}.state-label{font-family:Georgia,Times New Roman,serif;font-size:8px;letter-spacing:1.2px;fill:#7c6b54;opacity:.58;text-transform:uppercase}',
        '.sidebar-kicker,.section-title{font-family:Gill Sans,Trebuchet MS,Arial,sans-serif;font-size:4.5px;letter-spacing:1.05px;fill:#7b4e2d}.poster-title{font-family:\'Cinzel\',Georgia,serif;font-size:9.5px;font-weight:bold;fill:#211b14}.sidebar-subtitle,.sidebar-date,.legend-label,.sidebar-body,.summary-detail{font-family:Gill Sans,Trebuchet MS,Arial,sans-serif;font-size:4.5px;fill:#332a20}.summary-detail{font-size:4.5px;fill:#5b4d3d}.timeline-stop{font-family:Gill Sans,Trebuchet MS,Arial,sans-serif;font-size:4.1px;fill:#332a20}.stat-value{font-family:Georgia,Times New Roman,serif;font-size:7.2px;font-weight:bold;fill:#a9402e}.stat-label,.timeline-date{font-family:Gill Sans,Trebuchet MS,Arial,sans-serif;font-size:4px;fill:#5b4d3d}.legend-route{stroke:#a9402e;stroke-width:1.6}',
        '.compass-letter{font-family:Georgia,serif;font-size:4px;fill:#5a4934}',
        '.medallion-leader{stroke:#5a4934;stroke-width:0.4;stroke-dasharray:1.5 1.2}.medallion-label{font-family:\'EB Garamond\',Georgia,serif;font-size:4px;fill:#3a2c18}',
        '.strip-caption{font-family:\'EB Garamond\',Georgia,serif;font-size:3.2px;fill:#3a2c18}',
        '.quote-text{font-family:\'EB Garamond\',Georgia,serif;font-size:5px;fill:#f5eddc;font-style:italic}.quote-attr{font-family:\'EB Garamond\',Georgia,serif;font-size:3.2px;fill:#f0e2c8}',
        '.mini-usa path{fill:#d8b483;stroke:#7c6b54;stroke-width:0.3}.mini-usa-state{fill:#d8b483;stroke:#7c6b54;stroke-width:0.3}',
        '</style>',
        '<rect class="poster-background" width="594" height="420" />',
        paper_overlay(),
        '<rect class="poster-paper-grain" x="4" y="4" width="586" height="412" />',
        f'<rect class="map-frame" x="{MAP_X}" y="{MAP_Y}" width="{MAP_WIDTH}" height="{MAP_HEIGHT}" />',
        f'<g id="poster-map" data-map-share="75" data-map-width="{MAP_WIDTH}" data-outer-margin="{OUTER_MARGIN}" data-scale-polish="{MAP_SCALE_POLISH:.2f}" transform="translate({MAP_X} {MAP_Y})">',
        terrain_tints(),
        '<g id="poster-terrain">',
        *(_feature_path(feature, viewport, "poster-country", fill="currentColor") for feature in geodata.countries),
        '</g>',
        '<g id="poster-water">',
        *(_feature_path(feature, viewport, "poster-lake", fill="currentColor") for feature in geodata.lakes),
        *(_feature_path(feature, viewport, "poster-river") for feature in geodata.rivers),
        *(_feature_path(feature, viewport, "poster-coastline") for feature in geodata.coastlines),
        '</g>',
        '<g id="poster-state-boundaries">',
        *(_feature_path(feature, viewport, "poster-state") for feature in geodata.states),
        '</g>',
        *_state_labels(viewport),
        compass_rose(MAP_WIDTH - 30, 34, 12),
        '<g id="poster-route-layer">',
        *_route_paths(dataset, viewport),
        '</g>',
        '<g id="poster-city-layer">',
        *_city_markers(dataset, geodata, viewport),
        '</g>',
        '<g id="poster-national-parks">',
        *_park_markers(dataset, viewport),
        '</g>',
        '<g id="poster-highlights">',
        *(_highlight_marker(highlight.coordinate, viewport) for highlight in dataset.highlights),
        '</g>',
        '<g id="poster-highlight-callouts">',
        *_highlight_callouts(dataset, viewport),
        '</g>',
        '<g id="poster-stops">',
        *(_stop_marker(stop.index, stop.coordinate, viewport) for stop in dataset.stops),
        '</g>',
        '<g id="poster-label-leaders">',
        *(_leader_svg(label) for label in labels if label.leader_start is not None),
        '</g>',
        '<g id="poster-labels">',
        *(_poster_label_svg(label) for label in labels),
        '</g>',
        *_major_stop_labels(dataset, viewport),
        *_secondary_stop_labels(dataset, viewport),
        '<g id="poster-photo-medallions">',
        *_photo_medallions(dataset, viewport, photos),
        '</g>',
        *_photo_strip_group(photos),
        '</g>',
        *_sidebar(geodata),
        *_timeline(dataset),
        '</svg>',
    ]
    return "\n".join(lines)


def _pdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_text(value: str, x: float, y: float, size: float = 10, font: str = "F1") -> str:
    px = x * 842 / POSTER_WIDTH
    py = 595 - y * 595 / POSTER_HEIGHT
    return f"BT /{font} {size:.2f} Tf {px:.2f} {py:.2f} Td ({_pdf_escape(value)}) Tj ET"


def _pdf_rect(x: float, y: float, width: float, height: float, fill: str) -> str:
    px = x * 842 / POSTER_WIDTH
    py = 595 - (y + height) * 595 / POSTER_HEIGHT
    pw = width * 842 / POSTER_WIDTH
    ph = height * 595 / POSTER_HEIGHT
    return f"{fill} {px:.2f} {py:.2f} {pw:.2f} {ph:.2f} re f"


def _pdf_point(x: float, y: float) -> tuple[float, float]:
    return x * 842 / POSTER_WIDTH, 595 - y * 595 / POSTER_HEIGHT


def _pdf_path(parts: tuple[tuple[Coordinate, ...], ...], viewport: _Viewport) -> str:
    commands: list[str] = []
    for part in project_parts(parts):
        if not part:
            continue
        x, y = viewport.screen(part[0])
        px, py = _pdf_point(MAP_X + x, MAP_Y + y)
        commands.append(f"{px:.2f} {py:.2f} m")
        for point in part[1:]:
            x, y = viewport.screen(point)
            px, py = _pdf_point(MAP_X + x, MAP_Y + y)
            commands.append(f"{px:.2f} {py:.2f} l")
    return " ".join(commands)


def _write_pdf(path: Path, dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport) -> None:
    commands = [
        _pdf_rect(0, 0, POSTER_WIDTH, POSTER_HEIGHT, "0.937 0.898 0.812 rg"),
        _pdf_rect(MAP_X, MAP_Y, MAP_WIDTH, MAP_HEIGHT, "0.961 0.929 0.863 rg"),
        _pdf_rect(SIDEBAR_X, SIDEBAR_Y, SIDEBAR_WIDTH, SIDEBAR_HEIGHT, "0.969 0.937 0.863 rg"),
        "0.82 0.76 0.65 RG 0.4 w",
    ]
    commands.extend(f"{_pdf_path(feature.parts, viewport)} f" for feature in geodata.countries)
    commands.append("0.55 0.70 0.75 RG 0.35 w")
    commands.extend(f"{_pdf_path(feature.parts, viewport)} S" for feature in (*geodata.lakes, *geodata.rivers, *geodata.coastlines))
    commands.append("0.43 0.38 0.31 RG 0.45 w")
    commands.extend(f"{_pdf_path(feature.parts, viewport)} S" for feature in geodata.states)
    commands.append("0.66 0.25 0.18 RG 1.3 w")
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            commands.append(f"{_pdf_path((item.placemark.coordinates,), viewport)} S")
    commands.append("0.94 0.78 0.29 rg 0.2 0.16 0.1 RG 0.5 w")
    for stop in dataset.stops:
        x, y = viewport.screen(project_coordinate(stop.coordinate))
        px, py = _pdf_point(MAP_X + x, MAP_Y + y)
        r = 5.6
        commands.append(f"{px - r:.2f} {py - r:.2f} {r * 2:.2f} {r * 2:.2f} re B")
    for label, coordinate in (
        ("California", Coordinate(-119.7, 37.2)),
        ("Nevada", Coordinate(-116.2, 38.8)),
        ("Arizona", Coordinate(-112.5, 34.7)),
        ("Utah", Coordinate(-111.7, 39.2)),
    ):
        x, y = viewport.screen(project_coordinate(coordinate))
        x = min(max(x, 16), viewport.width - 16)
        y = min(max(y, 18), viewport.height - 16)
        commands.append(_pdf_text(label.upper(), MAP_X + x - 14, MAP_Y + y, 7, "F2"))
    for label, names, fallback, dx, dy, _ in (
        ("Los Angeles", ("Los Angeles",), Coordinate(-118.2437, 34.0522), 8, 11, "start"),
        ("Grand Canyon", ("Grand Canyon",), Coordinate(-112.1129, 36.1069), 8, -8, "start"),
        ("Monument Valley", ("Monument Valley",), Coordinate(-110.0985, 36.9980), 8, -8, "start"),
        ("Las Vegas", ("Las Vegas",), Coordinate(-115.1398, 36.1699), 8, 10, "start"),
        ("San Francisco", ("San Francisco",), Coordinate(-122.4194, 37.7749), 12, -16, "start"),
        ("Big Sur", ("Big Sur", "Big Sur / Morro Bay", "Morro Bay"), Coordinate(-121.8081, 36.2704), -8, 12, "end"),
    ):
        coordinate = _find_stop_coordinate(dataset, names, fallback)
        x, y = viewport.screen(project_coordinate(coordinate))
        x = min(max(x + dx, 8), viewport.width - 8)
        y = min(max(y + dy, 10), viewport.height - 8)
        commands.append(_pdf_text(label, MAP_X + x, MAP_Y + y, 6.5, "F2"))
    commands.extend(
        [
            _pdf_text("EXPEDITION MAP", SIDEBAR_X + 8, SIDEBAR_Y + 16, 8, "F2"),
            _pdf_text("USA WESTERN PARKS", SIDEBAR_X + 8, SIDEBAR_Y + 32, 13, "F2"),
            _pdf_text("EXPEDITION 2026", SIDEBAR_X + 8, SIDEBAR_Y + 45, 13, "F2"),
            _pdf_text("California - Nevada - Arizona - Utah", SIDEBAR_X + 8, SIDEBAR_Y + 61, 7, "F1"),
            _pdf_text("7-28 October 2026", SIDEBAR_X + 8, SIDEBAR_Y + 75, 8, "F1"),
            _pdf_text("Expedition Summary", SIDEBAR_X + 8, 102, 8, "F2"),
            _pdf_text("22 giorni", SIDEBAR_X + 8, 119, 9, "F2"),
            _pdf_text("circa 5000 km", SIDEBAR_X + 8, 134, 9, "F2"),
            _pdf_text("4 stati", SIDEBAR_X + 8, 149, 9, "F2"),
            _pdf_text("21 pernottamenti", SIDEBAR_X + 8, 164, 9, "F2"),
            _pdf_text("8 National Parks +", SIDEBAR_X + 8, 178, 6.4, "F1"),
            _pdf_text("Monument Valley Tribal Park", SIDEBAR_X + 8, 184, 6.4, "F1"),
            _pdf_text("National Parks", SIDEBAR_X + 8, 194, 8, "F2"),
            _pdf_text("8 National Parks", SIDEBAR_X + 8, 210, 7, "F1"),
            _pdf_text("+ Monument Valley Tribal Park", SIDEBAR_X + 8, 222, 7, "F1"),
            _pdf_text("Route Overview", SIDEBAR_X + 8, 252, 8, "F2"),
            _pdf_text("Expedition route", SIDEBAR_X + 36, 270, 7, "F1"),
            _pdf_text("Numbered overnight stops", SIDEBAR_X + 36, 289, 7, "F1"),
            _pdf_text("Parks and monuments", SIDEBAR_X + 36, 309, 7, "F1"),
            _pdf_text("Timeline", SIDEBAR_X + 8, 324, 8, "F2"),
        ]
    )
    y = 336
    for entry in dataset.timeline:
        commands.append(_pdf_text(f"{_timeline_date(entry.date)}  {entry.stop}", SIDEBAR_X + 8, y, 5, "F1"))
        y += 5.25
    content = "\n".join(commands).encode("ascii", errors="ignore")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold >>",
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


def _poster_pixel(point: tuple[float, float], scale: int) -> tuple[float, float]:
    return point[0] * scale, point[1] * scale


def _draw_projected_parts(
    image: bytearray,
    width: int,
    height: int,
    parts: tuple[tuple[Coordinate, ...], ...],
    viewport: _Viewport,
    color: tuple[int, int, int],
    thickness: int,
    scale: int,
) -> None:
    for part in project_parts(parts):
        for start, end in zip(part, part[1:]):
            sx, sy = viewport.screen(start)
            ex, ey = viewport.screen(end)
            _draw_line(
                image,
                width,
                height,
                _poster_pixel((MAP_X + sx, MAP_Y + sy), scale),
                _poster_pixel((MAP_X + ex, MAP_Y + ey), scale),
                color,
                thickness,
            )


def _write_png(path: Path, dataset: TripDataset, geodata: NaturalEarthData, viewport: _Viewport) -> None:
    scale = 2
    width, height = POSTER_WIDTH * scale, POSTER_HEIGHT * scale
    image = bytearray(bytes((239, 229, 207)) * width * height)
    for y in range(MAP_Y * scale, (MAP_Y + MAP_HEIGHT) * scale):
        for x in range(MAP_X * scale, (MAP_X + MAP_WIDTH) * scale):
            _set_pixel(image, width, height, x, y, (245, 237, 220))
    for y in range(SIDEBAR_Y * scale, (SIDEBAR_Y + SIDEBAR_HEIGHT) * scale):
        for x in range(SIDEBAR_X * scale, (SIDEBAR_X + SIDEBAR_WIDTH) * scale):
            _set_pixel(image, width, height, x, y, (247, 239, 221))
    for feature in geodata.countries:
        _draw_projected_parts(image, width, height, feature.parts, viewport, (205, 190, 165), 1, scale)
    for feature in (*geodata.lakes, *geodata.rivers, *geodata.coastlines):
        _draw_projected_parts(image, width, height, feature.parts, viewport, (126, 171, 192), 1, scale)
    for feature in geodata.states:
        _draw_projected_parts(image, width, height, feature.parts, viewport, (85, 74, 61), 1, scale)
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            _draw_projected_parts(image, width, height, (item.placemark.coordinates,), viewport, (169, 64, 46), 3, scale)
    for highlight in dataset.highlights:
        cx, cy = viewport.screen(project_coordinate(highlight.coordinate))
        _draw_circle(image, width, height, _poster_pixel((MAP_X + cx, MAP_Y + cy), scale), 4, (45, 39, 32))
    for stop in dataset.stops:
        cx, cy = viewport.screen(project_coordinate(stop.coordinate))
        center = _poster_pixel((MAP_X + cx, MAP_Y + cy), scale)
        _draw_circle(image, width, height, center, 7, (240, 200, 75))
        _draw_number(image, width, height, str(stop.index), center, (31, 26, 19))
    _draw_text(image, width, height, "USA WESTERN PARKS", _poster_pixel((SIDEBAR_X + 8, SIDEBAR_Y + 24), scale), (33, 27, 20))
    _draw_text(image, width, height, "EXPEDITION 2026", _poster_pixel((SIDEBAR_X + 8, SIDEBAR_Y + 40), scale), (33, 27, 20))
    _draw_text(image, width, height, "7-28 OCTOBER 2026", _poster_pixel((SIDEBAR_X + 8, SIDEBAR_Y + 68), scale), (51, 42, 32))
    _draw_text(image, width, height, "EXPEDITION SUMMARY", _poster_pixel((SIDEBAR_X + 8, 100), scale), (51, 42, 32))
    _draw_text(image, width, height, "22 GIORNI", _poster_pixel((SIDEBAR_X + 8, 118), scale), (169, 64, 46))
    _draw_text(image, width, height, "CIRCA 5000 KM", _poster_pixel((SIDEBAR_X + 8, 134), scale), (169, 64, 46))
    _draw_text(image, width, height, "4 STATI", _poster_pixel((SIDEBAR_X + 8, 150), scale), (169, 64, 46))
    _draw_text(image, width, height, "21 PERNOTTAMENTI", _poster_pixel((SIDEBAR_X + 8, 166), scale), (169, 64, 46))
    _draw_text(image, width, height, "8 NATIONAL PARKS +", _poster_pixel((SIDEBAR_X + 8, 178), scale), (91, 77, 61))
    _draw_text(image, width, height, "MONUMENT VALLEY TRIBAL PARK", _poster_pixel((SIDEBAR_X + 8, 184), scale), (91, 77, 61))
    _draw_text(image, width, height, "NATIONAL PARKS", _poster_pixel((SIDEBAR_X + 8, 194), scale), (51, 42, 32))
    _draw_text(image, width, height, "8 NATIONAL PARKS", _poster_pixel((SIDEBAR_X + 8, 212), scale), (169, 64, 46))
    _draw_text(image, width, height, "MONUMENT VALLEY", _poster_pixel((SIDEBAR_X + 8, 228), scale), (169, 64, 46))
    _draw_text(image, width, height, "ROUTE OVERVIEW", _poster_pixel((SIDEBAR_X + 8, 254), scale), (51, 42, 32))
    _draw_text(image, width, height, "TIMELINE", _poster_pixel((SIDEBAR_X + 8, 330), scale), (51, 42, 32))
    timeline = dataset.timeline
    y = 336
    for entry in timeline:
        label = f"{_timeline_date(entry.date)} {entry.stop}" if entry.date else entry.stop
        _draw_text(image, width, height, label[:20], _poster_pixel((SIDEBAR_X + 8, y), scale), (51, 42, 32))
        y += 10
    raw = b"".join(b"\x00" + image[row * width * 3 : (row + 1) * width * 3] for row in range(height))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(raw, 9))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def write_poster_map(
    dataset: TripDataset,
    geodata: NaturalEarthData,
    output_dir: Path | str,
    photos: dict[str, str] | None = None,
) -> tuple[Path, Path, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    svg_path = output / "map-poster.svg"
    pdf_path = output / "map-poster.pdf"
    png_path = output / "map-poster.png"
    viewport = _poster_viewport(dataset, geodata)
    svg_path.write_text(render_poster_map(dataset, geodata, photos=photos), encoding="utf-8")
    _write_pdf(pdf_path, dataset, geodata, viewport)
    _write_png(png_path, dataset, geodata, viewport)
    return svg_path, pdf_path, png_path


def write_poster_browser(
    dataset: TripDataset,
    geodata: NaturalEarthData,
    output_dir: Path | str,
    *,
    browser: Path,
    runner: Runner | None = None,
    photos: dict[str, str] | None = None,
) -> tuple[Path, Path, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    svg_path = output / "map-poster.svg"
    png_path = output / "map-poster.png"
    pdf_path = output / "map-poster.pdf"
    svg_path.write_text(render_poster_map(dataset, geodata, photos=photos), encoding="utf-8")
    kwargs: dict = {} if runner is None else {"runner": runner}
    render_svg_to_png(svg_path, png_path, browser=browser, **kwargs)
    render_svg_to_pdf(svg_path, pdf_path, browser=browser, **kwargs)
    return svg_path, png_path, pdf_path
