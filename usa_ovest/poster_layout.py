"""Three-column expedition poster: itinerary | painted map | synthesis.

This is the reference-matching layout. The central map can use a painted
raster background (``base_image_uri``); the route, numbered stops and photo
medallions are drawn on top. Without a background image a light vector
basemap is drawn instead so the layout can be previewed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import html

from .dataset import TripDataset
from .geodata import NaturalEarthData
from .models import Coordinate
from .poster_design import (
    compass_rose,
    font_style_block,
    mini_usa,
    paper_defs,
    photo_medallion,
    photo_strip,
    quote_ribbon,
)
from .projection import ProjectedCoordinate, project_coordinate, project_parts

# A2 landscape canvas (mm == user units; viewBox 0 0 594 420)
WIDTH = 594
HEIGHT = 420
MARGIN = 10

TITLE_X = MARGIN
TITLE_Y = MARGIN
TITLE_W = WIDTH - 2 * MARGIN
TITLE_H = 42

CONTENT_TOP = TITLE_Y + TITLE_H + 4          # 56
STRIP_H = 60
STRIP_Y = HEIGHT - MARGIN - STRIP_H          # 350
CONTENT_BOTTOM = STRIP_Y - 4                 # 346
CONTENT_H = CONTENT_BOTTOM - CONTENT_TOP

LEFT_X = MARGIN
LEFT_W = 126
MAP_X = LEFT_X + LEFT_W + 4                   # 140
MAP_W = 314
MAP_H = 210                                   # ~1.5 aspect to match painted basemap
MAP_BOTTOM = CONTENT_TOP + MAP_H              # 266
RIGHT_X = MAP_X + MAP_W + 4                   # 458
RIGHT_W = WIDTH - MARGIN - RIGHT_X            # 126

# Control points calibrating lon/lat to the painted basemap, as fractional
# (u, v) positions inside the map box (0,0 = top-left). Tuned by eye against
# the painting so the route sits on the painted geography. An affine fit from
# these handles the painting's rotation/compression of the coastline.
BASEMAP_CONTROL: tuple[tuple[Coordinate, float, float], ...] = (
    (Coordinate(-122.42, 37.77), 0.120, 0.400),   # San Francisco (coast)
    (Coordinate(-120.85, 35.37), 0.190, 0.620),   # Big Sur / Morro Bay (coast)
    (Coordinate(-118.24, 34.05), 0.215, 0.760),   # Los Angeles (coast)
    (Coordinate(-115.14, 36.17), 0.500, 0.560),   # Las Vegas (central desert)
    (Coordinate(-112.11, 36.06), 0.665, 0.575),   # Grand Canyon (red plateau)
    (Coordinate(-112.19, 37.58), 0.720, 0.405),   # Bryce (red plateau, north)
    (Coordinate(-110.17, 36.99), 0.820, 0.440),   # Monument Valley (red plateau)
)

FONTS_DIR = Path(__file__).resolve().parent.parent / "assets/fonts"

# Iconic landmark coordinates (for medallions / overlay anchoring).
LANDMARK_COORDS: dict[str, Coordinate] = {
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

DISPLAY_NAMES: dict[str, str] = {
    "half_dome": "Half Dome",
    "yosemite_falls": "Yosemite Falls",
    "golden_gate": "Golden Gate Bridge",
    "grand_canyon": "Grand Canyon",
    "antelope_canyon": "Antelope Canyon",
    "bryce": "Bryce Canyon",
    "zion": "Zion",
    "monument_valley": "Monument Valley",
    "bixby_bridge": "Bixby Bridge",
    "horseshoe_bend": "Horseshoe Bend",
    "sequoia": "Giant Sequoias",
    "las_vegas": "Las Vegas",
    "death_valley": "Death Valley",
}

# Highlights shown as medallions around the map, with their map anchor key.
MAP_MEDALLIONS = ("golden_gate", "half_dome", "grand_canyon", "monument_valley",
                  "antelope_canyon", "horseshoe_bend")
STRIP_KEYS = ("yosemite_falls", "sequoia", "bixby_bridge", "zion", "grand_canyon", "golden_gate")

NATIONAL_PARKS = ("Yosemite", "Sequoia", "Zion", "Bryce Canyon",
                  "Grand Canyon", "Death Valley", "Joshua Tree")


@dataclass(frozen=True)
class _MapFit:
    """Maps projected coordinates into the central map box (contain, centred)."""

    min_x: float
    min_y: float
    max_x: float
    max_y: float
    scale: float
    off_x: float
    off_y: float

    def screen(self, point: ProjectedCoordinate) -> tuple[float, float]:
        return (
            self.off_x + (point.x - self.min_x) * self.scale,
            self.off_y + (self.max_y - point.y) * self.scale,
        )


def _solve3(matrix: list[list[float]], rhs: list[float]) -> tuple[float, float, float]:
    """Solve a 3x3 linear system with partial pivoting (stdlib only)."""
    m = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        div = m[col][col]
        m[col] = [value / div for value in m[col]]
        for r in range(3):
            if r != col:
                factor = m[r][col]
                m[r] = [a - factor * b for a, b in zip(m[r], m[col])]
    return m[0][3], m[1][3], m[2][3]


def _fit_axis(samples: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    """Least-squares affine value ~ a*lon + b*lat + c (exact when 3 samples)."""
    s_ll = sum(lon * lon for lon, _, _ in samples)
    s_la = sum(lon * lat for lon, lat, _ in samples)
    s_l = sum(lon for lon, _, _ in samples)
    s_aa = sum(lat * lat for _, lat, _ in samples)
    s_a = sum(lat for _, lat, _ in samples)
    n = float(len(samples))
    s_lv = sum(lon * value for lon, _, value in samples)
    s_av = sum(lat * value for _, lat, value in samples)
    s_v = sum(value for _, _, value in samples)
    matrix = [[s_ll, s_la, s_l], [s_la, s_aa, s_a], [s_l, s_a, n]]
    return _solve3(matrix, [s_lv, s_av, s_v])


_AFFINE_U = _fit_axis([(c.longitude, c.latitude, u) for c, u, _ in BASEMAP_CONTROL])
_AFFINE_V = _fit_axis([(c.longitude, c.latitude, v) for c, _, v in BASEMAP_CONTROL])


class _ImageFit:
    """Affine lon/lat -> map-box pixel mapping calibrated to the painted basemap."""

    def screen_coord(self, coord: Coordinate) -> tuple[float, float]:
        au, bu, cu = _AFFINE_U
        av, bv, cv = _AFFINE_V
        u = au * coord.longitude + bu * coord.latitude + cu
        v = av * coord.longitude + bv * coord.latitude + cv
        return MAP_X + u * MAP_W, CONTENT_TOP + v * MAP_H

    def screen(self, point: ProjectedCoordinate) -> tuple[float, float]:
        return self.screen_coord(point.source)


def _trip_points(dataset: TripDataset) -> list[ProjectedCoordinate]:
    points = [project_coordinate(stop.coordinate) for stop in dataset.stops]
    points.extend(project_coordinate(h.coordinate) for h in dataset.highlights)
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            points.extend(project_coordinate(c) for c in item.placemark.coordinates)
    return points


def _map_fit(dataset: TripDataset, pad: float = 0.10) -> _MapFit:
    points = _trip_points(dataset) or [project_coordinate(Coordinate(-122, 34)),
                                        project_coordinate(Coordinate(-110, 38))]
    min_x = min(p.x for p in points)
    max_x = max(p.x for p in points)
    min_y = min(p.y for p in points)
    max_y = max(p.y for p in points)
    span_x = (max_x - min_x) or 1.0
    span_y = (max_y - min_y) or 1.0
    min_x -= span_x * pad
    max_x += span_x * pad
    min_y -= span_y * pad
    max_y += span_y * pad
    span_x = max_x - min_x
    span_y = max_y - min_y
    scale = min(MAP_W / span_x, MAP_H / span_y)
    off_x = MAP_X + (MAP_W - span_x * scale) / 2
    off_y = CONTENT_TOP + (MAP_H - span_y * scale) / 2
    return _MapFit(min_x, min_y, max_x, max_y, scale, off_x, off_y)


def _path_d(parts: tuple[tuple[Coordinate, ...], ...], fit: _MapFit) -> str:
    commands: list[str] = []
    for part in project_parts(parts):
        if not part:
            continue
        x, y = fit.screen(part[0])
        commands.append(f"M {x:.2f} {y:.2f}")
        for point in part[1:]:
            x, y = fit.screen(point)
            commands.append(f"L {x:.2f} {y:.2f}")
    return " ".join(commands)


def _esc(text: str) -> str:
    return html.escape(text)


def _date_ddmm(date: str | None) -> str:
    return f"{date[8:10]}/{date[5:7]}" if date and len(date) >= 10 else ""


# --- layout sections -------------------------------------------------------

def _rule(cx: float, y: float, half: float) -> str:
    """A centred decorative double rule with a small diamond at each end."""
    x1, x2 = cx - half, cx + half
    return (
        f'<line class="rule" x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}"/>'
        f'<path class="rule-diamond" d="M {x1:.1f} {y - 1.3:.1f} l 1.3 1.3 l -1.3 1.3 l -1.3 -1.3 Z"/>'
        f'<path class="rule-diamond" d="M {x2:.1f} {y - 1.3:.1f} l 1.3 1.3 l -1.3 1.3 l -1.3 -1.3 Z"/>'
    )


def _title_band() -> list[str]:
    cx = WIDTH / 2
    return [
        '<g id="title-band">',
        f'<rect x="{TITLE_X}" y="{TITLE_Y}" width="{TITLE_W}" height="{TITLE_H}" '
        'fill="#efe2c6" stroke="#5a4934" stroke-width="0.6"/>',
        f'<rect x="{TITLE_X + 2.2:.1f}" y="{TITLE_Y + 2.2:.1f}" width="{TITLE_W - 4.4:.1f}" '
        f'height="{TITLE_H - 4.4:.1f}" fill="none" stroke="#9c7b4a" stroke-width="0.3"/>',
        f'<text class="title-main" x="{cx:.1f}" y="{TITLE_Y + 20:.1f}" text-anchor="middle">'
        'USA WESTERN PARKS EXPEDITION 2026</text>',
        _rule(cx, TITLE_Y + 27, 90),
        f'<text class="title-sub" x="{cx:.1f}" y="{TITLE_Y + 35:.1f}" text-anchor="middle">'
        'NATURA &#160;&#183;&#160; PARCHI &#160;&#183;&#160; TREKKING &#160;&#183;&#160; 7&#8211;28 OTTOBRE 2026</text>',
        '</g>',
    ]


def _panel(x: float, y: float, w: float, h: float) -> str:
    """Vintage panel with a double frame."""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
        'fill="#f4ead2" stroke="#5a4934" stroke-width="0.6"/>'
        f'<rect x="{x + 2:.1f}" y="{y + 2:.1f}" width="{w - 4:.1f}" height="{h - 4:.1f}" '
        'fill="none" stroke="#9c7b4a" stroke-width="0.3"/>'
    )


def _section_header(x: float, y: float, text: str, width: float) -> str:
    return (
        f'<text class="col-sub" x="{x:.1f}" y="{y:.1f}">{_esc(text)}</text>'
        f'<line class="rule" x1="{x:.1f}" y1="{y + 2.2:.1f}" x2="{x + width:.1f}" y2="{y + 2.2:.1f}"/>'
    )


def _itinerary_column(dataset: TripDataset) -> list[str]:
    lines = [
        '<g id="itinerary-column">',
        _panel(LEFT_X, CONTENT_TOP, LEFT_W, CONTENT_H),
        f'<text class="col-title" x="{LEFT_X + 7:.1f}" y="{CONTENT_TOP + 13:.1f}">'
        'ITINERARIO</text>',
        f'<text class="col-subtitle" x="{LEFT_X + 7:.1f}" y="{CONTENT_TOP + 19:.1f}">'
        'giorno per giorno</text>',
        f'<line class="rule" x1="{LEFT_X + 7:.1f}" y1="{CONTENT_TOP + 23:.1f}" '
        f'x2="{LEFT_X + LEFT_W - 7:.1f}" y2="{CONTENT_TOP + 23:.1f}"/>',
    ]
    entries = dataset.timeline
    top = CONTENT_TOP + 30
    row = (CONTENT_BOTTOM - top - 4) / max(len(entries), 1)
    for i, entry in enumerate(entries):
        y = top + row * i + row / 2
        cx = LEFT_X + 9
        lines.append(
            f'<circle class="itin-num-bg" cx="{cx:.1f}" cy="{y - 1.4:.1f}" r="3.4"/>'
            f'<text class="itin-num" x="{cx:.1f}" y="{y:.1f}" text-anchor="middle">{i + 1}</text>'
        )
        lines.append(
            f'<text class="itin-date" x="{LEFT_X + 16:.1f}" y="{y - 1.6:.1f}">'
            f'{_date_ddmm(entry.date)}</text>'
        )
        lines.append(
            f'<text class="itin-name" x="{LEFT_X + 16:.1f}" y="{y + 2.6:.1f}">'
            f'{_esc(entry.stop)}</text>'
        )
    lines.append('</g>')
    return lines


def _vector_basemap(dataset: TripDataset, geodata: NaturalEarthData, fit: _MapFit) -> list[str]:
    parts = ['<g id="vector-basemap" clip-path="url(#map-clip)">']
    parts.append(
        f'<rect x="{MAP_X}" y="{CONTENT_TOP}" width="{MAP_W}" height="{MAP_H}" fill="#ece0c4"/>'
    )
    for feature in geodata.states:
        parts.append(
            f'<path class="state-outline" d="{_path_d(feature.parts, fit)}" '
            'fill="#e3d5b6" vector-effect="non-scaling-stroke"/>'
        )
    parts.append('</g>')
    return parts


def _center_map(
    dataset: TripDataset,
    geodata: NaturalEarthData,
    photos: dict[str, str],
    base_image_uri: str | None,
) -> list[str]:
    # _ImageFit aligns the route to the painted geography; _MapFit is the
    # projection fallback used for the no-image vector preview.
    fit: _ImageFit | _MapFit = _ImageFit() if base_image_uri else _map_fit(dataset)
    lines = [
        '<g id="center-map">',
        f'<clipPath id="map-clip"><rect x="{MAP_X}" y="{CONTENT_TOP}" '
        f'width="{MAP_W}" height="{MAP_H}"/></clipPath>',
    ]
    if base_image_uri:
        lines.append(
            f'<image href="{base_image_uri}" x="{MAP_X}" y="{CONTENT_TOP}" '
            f'width="{MAP_W}" height="{MAP_H}" preserveAspectRatio="none" '
            'clip-path="url(#map-clip)"/>'
        )
    else:
        lines.extend(_vector_basemap(dataset, geodata, fit))
    # route
    lines.append('<g clip-path="url(#map-clip)">')
    for item in dataset.placemarks:
        if item.placemark.geometry_type == "LineString":
            lines.append(
                f'<path class="map-route" d="{_path_d((item.placemark.coordinates,), fit)}" '
                'fill="none" vector-effect="non-scaling-stroke"/>'
            )
    lines.append('</g>')
    # numbered stops
    for stop in dataset.stops:
        x, y = fit.screen(project_coordinate(stop.coordinate))
        lines.append(
            f'<g class="map-stop"><circle cx="{x:.2f}" cy="{y:.2f}" r="3.5"/>'
            f'<text x="{x:.2f}" y="{y + 1.3:.2f}" text-anchor="middle">{stop.index}</text></g>'
        )
    # frame + compass
    lines.append(
        f'<rect x="{MAP_X}" y="{CONTENT_TOP}" width="{MAP_W}" height="{MAP_H}" '
        'fill="none" stroke="#5a4934" stroke-width="0.6"/>'
    )
    lines.append(compass_rose(MAP_X + MAP_W - 16, CONTENT_TOP + 16, 8))
    # medallions around the map margins
    lines.extend(_map_medallions(fit, photos))
    lines.extend(_center_lower())
    lines.append('</g>')
    return lines


def _center_lower() -> list[str]:
    """Legend + quote band below the painted map, within the centre column."""
    y = MAP_BOTTOM + 6
    lx = MAP_X + 4
    legend = [
        f'<line class="map-route" x1="{lx:.1f}" y1="{y:.1f}" x2="{lx + 14:.1f}" y2="{y:.1f}"/>',
        f'<text class="legend-label" x="{lx + 18:.1f}" y="{y + 1.6:.1f}">percorso</text>',
        f'<circle class="itin-num-bg" cx="{lx + 60:.1f}" cy="{y:.1f}" r="3"/>',
        f'<text class="legend-label" x="{lx + 66:.1f}" y="{y + 1.6:.1f}">tappa con pernottamento</text>',
    ]
    ribbon = quote_ribbon(MAP_X, CONTENT_BOTTOM - 18, MAP_W,
                          "Not all those who wander are lost.", "J.R.R. Tolkien")
    return ['<g id="center-lower">', *legend, ribbon, '</g>']


def _map_medallions(fit: _ImageFit | _MapFit, photos: dict[str, str]) -> list[str]:
    anchors = [
        (MAP_X + 20, CONTENT_TOP + 20), (MAP_X + 20, CONTENT_TOP + 64),
        (MAP_X + MAP_W - 20, CONTENT_TOP + 20), (MAP_X + MAP_W - 20, CONTENT_TOP + 64),
        (MAP_X + 20, MAP_BOTTOM - 20), (MAP_X + MAP_W - 20, MAP_BOTTOM - 20),
    ]
    out: list[str] = []
    slot = 0
    for key in MAP_MEDALLIONS:
        uri = photos.get(key)
        if uri is None or slot >= len(anchors):
            continue
        cx, cy = anchors[slot]
        slot += 1
        target = None
        if key in LANDMARK_COORDS:
            target = fit.screen(project_coordinate(LANDMARK_COORDS[key]))
        out.append(photo_medallion(cx, cy, 11, uri, DISPLAY_NAMES.get(key, key), target=target))
    return out


def _synthesis_column(dataset: TripDataset, geodata: NaturalEarthData) -> list[str]:
    x = RIGHT_X + 8
    rule_w = RIGHT_W - 16
    lines = [
        '<g id="synthesis-column">',
        _panel(RIGHT_X, CONTENT_TOP, RIGHT_W, CONTENT_H),
        f'<text class="col-title" x="{x:.1f}" y="{CONTENT_TOP + 13:.1f}">IL VIAGGIO</text>',
        f'<text class="col-title" x="{x:.1f}" y="{CONTENT_TOP + 22:.1f}">IN SINTESI</text>',
        f'<line class="rule" x1="{x:.1f}" y1="{CONTENT_TOP + 26:.1f}" '
        f'x2="{x + rule_w:.1f}" y2="{CONTENT_TOP + 26:.1f}"/>',
    ]
    stats = [("22", "giorni"), ("~5000", "km"), ("4", "stati"),
             ("21", "pernottamenti"), ("8", "parchi nazionali")]
    y = CONTENT_TOP + 39
    for value, label in stats:
        lines.append(f'<text class="stat-value" x="{x:.1f}" y="{y:.1f}">{value} '
                     f'<tspan class="stat-label">{label}</tspan></text>')
        y += 11.5
    y += 4
    lines.append(_section_header(x, y, "NATIONAL PARKS", rule_w))
    y += 9
    for park in NATIONAL_PARKS:
        lines.append(f'<text class="syn-body" x="{x:.1f}" y="{y:.1f}">&#8226; {_esc(park)}</text>')
        y += 7
    lines.append(f'<text class="syn-body" x="{x:.1f}" y="{y:.1f}">+ Monument Valley Tribal Park</text>')
    y += 14
    lines.append(_section_header(x, y, "STATI VISITATI", rule_w))
    lines.append(mini_usa(geodata.states, x, y + 5, 42))
    lines.append('</g>')
    return lines


def _bottom_strip(photos: dict[str, str]) -> list[str]:
    lines = [
        '<g id="bottom-strip">',
        _panel(MARGIN, STRIP_Y, WIDTH - 2 * MARGIN, STRIP_H),
        f'<text class="col-sub" x="{MARGIN + 6:.1f}" y="{STRIP_Y + 10:.1f}">'
        'I MOMENTI IMPERDIBILI</text>',
    ]
    entries = [(photos[k], DISPLAY_NAMES.get(k, k)) for k in STRIP_KEYS if k in photos]
    if entries:
        lines.append(photo_strip(entries, MARGIN + 6, STRIP_Y + 13, WIDTH - 2 * MARGIN - 12,
                                 STRIP_H - 16))
    lines.append('</g>')
    return lines


def _style() -> str:
    return (
        '<style>'
        + font_style_block(FONTS_DIR)
        + ".title-main{font-family:'Cinzel',Georgia,serif;font-size:18px;font-weight:700;"
        "letter-spacing:2.2px;fill:#241f19}"
        ".title-sub{font-family:'EB Garamond',Georgia,serif;font-size:4.6px;letter-spacing:3px;fill:#7b4e2d}"
        ".col-title{font-family:'Cinzel',Georgia,serif;font-size:7px;font-weight:700;letter-spacing:0.8px;fill:#241f19}"
        ".col-subtitle{font-family:'EB Garamond',Georgia,serif;font-size:4.2px;font-style:italic;fill:#7b4e2d}"
        ".col-sub{font-family:'Cinzel',Georgia,serif;font-size:5px;font-weight:700;fill:#7b4e2d;letter-spacing:0.6px}"
        ".rule{stroke:#9c7b4a;stroke-width:0.4}"
        ".rule-diamond{fill:#9c7b4a}"
        ".itin-num-bg{fill:#f0c84b;stroke:#33291b;stroke-width:0.5}"
        ".itin-num{font-family:'EB Garamond',Georgia,serif;font-size:4px;font-weight:bold;fill:#1f1a13}"
        ".itin-date{font-family:'EB Garamond',Georgia,serif;font-size:4px;fill:#a9402e;font-weight:bold}"
        ".itin-name{font-family:'EB Garamond',Georgia,serif;font-size:5px;fill:#241f19}"
        ".stat-value{font-family:'Cinzel',Georgia,serif;font-size:9px;font-weight:700;fill:#a9402e}"
        ".stat-label{font-family:'EB Garamond',Georgia,serif;font-size:4.5px;fill:#5b4d3d}"
        ".syn-body{font-family:'EB Garamond',Georgia,serif;font-size:4.8px;fill:#332a20}"
        ".map-route{stroke:#a9402e;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}"
        ".map-stop circle{fill:#f0c84b;stroke:#33291b;stroke-width:0.6}"
        ".map-stop text{font-family:'EB Garamond',Georgia,serif;font-size:3.6px;font-weight:bold;fill:#1f1a13}"
        ".state-outline{stroke:#b9a988;stroke-width:0.5}"
        ".compass-letter{font-family:Georgia,serif;font-size:4px;fill:#5a4934}"
        ".medallion-leader{stroke:#5a4934;stroke-width:0.4;stroke-dasharray:1.5 1.2}"
        ".medallion-label{font-family:'EB Garamond',Georgia,serif;font-size:3.4px;fill:#3a2c18}"
        ".mini-usa-state{fill:#d8b483;stroke:#7c6b54;stroke-width:0.3}"
        ".strip-caption{font-family:'EB Garamond',Georgia,serif;font-size:3.2px;fill:#3a2c18}"
        ".legend-label{font-family:'EB Garamond',Georgia,serif;font-size:4px;fill:#332a20}"
        ".quote-text{font-family:'EB Garamond',Georgia,serif;font-size:5px;fill:#f5eddc;font-style:italic}"
        ".quote-attr{font-family:'EB Garamond',Georgia,serif;font-size:3.2px;fill:#f0e2c8}"
        '</style>'
    )


def render_expedition_poster(
    dataset: TripDataset,
    geodata: NaturalEarthData,
    photos: dict[str, str] | None = None,
    base_image_uri: str | None = None,
) -> str:
    photos = photos or {}
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}mm" height="{HEIGHT}mm" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" data-layout="3col">',
        '<title>USA WESTERN PARKS EXPEDITION 2026</title>',
        _style(),
        paper_defs(),
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#efe5cf" '
        'filter="url(#paper-grain)"/>',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="url(#paper-vignette)"/>',
        f'<rect x="6" y="6" width="{WIDTH - 12}" height="{HEIGHT - 12}" fill="none" '
        'stroke="#5a4934" stroke-width="0.8"/>',
        *_title_band(),
        *_itinerary_column(dataset),
        *_center_map(dataset, geodata, photos, base_image_uri),
        *_synthesis_column(dataset, geodata),
        *_bottom_strip(photos),
        '</svg>',
    ]
    return "\n".join(lines)
