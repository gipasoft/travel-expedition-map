from __future__ import annotations

import base64
import html
from pathlib import Path
import struct
import zlib

from .dataset import TripDataset
from .models import Coordinate
from .technical_map import _TEXT_GLYPHS


DEFAULT_BACKGROUND = Path(__file__).resolve().parent.parent / "assets/basemap/mappa-senza-percorso.png"


_CONTROL_POINTS: tuple[tuple[Coordinate, tuple[float, float]], ...] = (
    (Coordinate(-118.2437, 34.0522), (790, 750)),  # Los Angeles
    (Coordinate(-116.3131, 34.1347), (940, 690)),  # Joshua Tree
    (Coordinate(-114.0530, 35.1894), (840, 425)),  # Kingman
    (Coordinate(-112.1129, 36.1069), (1230, 330)),  # Grand Canyon
    (Coordinate(-110.0985, 36.9980), (1365, 330)),  # Monument Valley
    (Coordinate(-111.5104, 36.8792), (1320, 325)),  # Page / Horseshoe Bend
    (Coordinate(-112.1871, 37.5930), (1450, 405)),  # Bryce Canyon
    (Coordinate(-113.0263, 37.2982), (1415, 475)),  # Zion
    (Coordinate(-115.1398, 36.1699), (1090, 355)),  # Las Vegas
    (Coordinate(-116.8258, 36.5323), (1095, 545)),  # Death Valley
    (Coordinate(-119.1208, 38.2550), (665, 305)),  # Bridgeport / Lee Vining
    (Coordinate(-119.5383, 37.8651), (745, 575)),  # Yosemite
    (Coordinate(-118.7519, 36.5817), (725, 685)),  # Sequoia
    (Coordinate(-122.4194, 37.7749), (420, 395)),  # San Francisco
    (Coordinate(-121.9018, 36.3714), (520, 575)),  # Bixby / Big Sur
    (Coordinate(-120.8499, 35.3658), (570, 645)),  # Morro Bay
)


def _png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()[:24]
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"{path} is not a PNG file")
    return struct.unpack(">II", data[16:24])


def _image_data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _screen(coordinate: Coordinate) -> tuple[float, float]:
    weighted_x = 0.0
    weighted_y = 0.0
    total = 0.0
    for control, point in _CONTROL_POINTS:
        dx = (coordinate.longitude - control.longitude) * 0.81
        dy = coordinate.latitude - control.latitude
        distance_squared = dx * dx + dy * dy
        if distance_squared < 1e-8:
            return point
        weight = 1 / (distance_squared * distance_squared)
        weighted_x += point[0] * weight
        weighted_y += point[1] * weight
        total += weight
    return weighted_x / total, weighted_y / total


def _route_paths(dataset: TripDataset) -> list[str]:
    commands = []
    for index, stop in enumerate(sorted(dataset.stops, key=lambda value: value.index)):
        x, y = _screen(stop.coordinate)
        command = "M" if index == 0 else "L"
        commands.append(f"{command} {x:.1f} {y:.1f}")
    d = " ".join(commands)
    return [
        f'<path class="background-route-casing" d="{d}" />',
        f'<path class="background-route-line" d="{d}" />',
    ]


def _stop_markers(dataset: TripDataset) -> list[str]:
    markers: list[str] = []
    for stop in dataset.stops:
        x, y = _screen(stop.coordinate)
        name = html.escape(stop.name)
        markers.append(
            '<g class="background-stop" '
            f'data-stop-index="{stop.index}" data-stop-name="{name}" '
            f'transform="translate({x:.1f} {y:.1f})">'
            '<circle r="12" />'
            f'<text y="4">{stop.index}</text>'
            '</g>'
        )
    return markers


def render_background_poster(
    dataset: TripDataset,
    background_path: Path | str = DEFAULT_BACKGROUND,
) -> str:
    background = Path(background_path)
    width, height = _png_size(background)
    data_uri = _image_data_uri(background)
    return "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            (
                f'<svg id="background-route-poster" xmlns="http://www.w3.org/2000/svg" '
                f'width="{width}px" height="{height}px" viewBox="0 0 {width} {height}" '
                'data-background="mappa-senza-percorso.png">'
            ),
            '<title>USA Southwest & California route overlay</title>',
            '<style>',
            '.background-route-casing{fill:none;stroke:#f7e7c6;stroke-width:11;stroke-linecap:round;stroke-linejoin:round;opacity:.86}',
            '.background-route-line{fill:none;stroke:#9f2f22;stroke-width:6;stroke-linecap:round;stroke-linejoin:round;opacity:.96}',
            '.background-stop circle{fill:#f0c84b;stroke:#251b11;stroke-width:2.2}',
            '.background-stop text{font-family:Georgia,Times New Roman,serif;font-size:13px;font-weight:bold;text-anchor:middle;fill:#21180f}',
            '</style>',
            f'<image href="{data_uri}" x="0" y="0" width="{width}" height="{height}" preserveAspectRatio="none" />',
            '<g id="background-route-overlay">',
            *_route_paths(dataset),
            '</g>',
            '<g id="background-stops-overlay">',
            *_stop_markers(dataset),
            '</g>',
            '</svg>',
        ]
    )


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def _read_png_rgba(path: Path) -> tuple[int, int, bytearray]:
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"{path} is not a PNG file")
    offset = 8
    width = height = 0
    idat = bytearray()
    color_type = None
    while offset < len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        kind = data[offset + 4 : offset + 8]
        payload = data[offset + 8 : offset + 8 + length]
        offset += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, color_type, compression, png_filter, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
            if (bit_depth, color_type, compression, png_filter, interlace) != (8, 6, 0, 0, 0):
                raise ValueError(f"{path} must be an 8-bit non-interlaced RGBA PNG")
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
    if color_type != 6:
        raise ValueError(f"{path} must be an RGBA PNG")
    decompressed = zlib.decompress(bytes(idat))
    stride = width * 4
    image = bytearray(width * height * 4)
    source = 0
    previous = bytearray(stride)
    for row in range(height):
        filter_type = decompressed[source]
        source += 1
        scanline = bytearray(decompressed[source : source + stride])
        source += stride
        for index in range(stride):
            left = scanline[index - 4] if index >= 4 else 0
            up = previous[index]
            up_left = previous[index - 4] if index >= 4 else 0
            if filter_type == 1:
                scanline[index] = (scanline[index] + left) & 0xFF
            elif filter_type == 2:
                scanline[index] = (scanline[index] + up) & 0xFF
            elif filter_type == 3:
                scanline[index] = (scanline[index] + ((left + up) // 2)) & 0xFF
            elif filter_type == 4:
                predictor = left + up - up_left
                options = (abs(predictor - left), abs(predictor - up), abs(predictor - up_left))
                paeth = (left, up, up_left)[options.index(min(options))]
                scanline[index] = (scanline[index] + paeth) & 0xFF
            elif filter_type != 0:
                raise ValueError(f"unsupported PNG filter {filter_type}")
        start = row * stride
        image[start : start + stride] = scanline
        previous = scanline
    return width, height, image


def _blend_pixel(image: bytearray, width: int, height: int, x: int, y: int, color: tuple[int, int, int, int]) -> None:
    if x < 0 or y < 0 or x >= width or y >= height:
        return
    offset = (y * width + x) * 4
    alpha = color[3] / 255
    inverse = 1 - alpha
    image[offset] = int(color[0] * alpha + image[offset] * inverse)
    image[offset + 1] = int(color[1] * alpha + image[offset + 1] * inverse)
    image[offset + 2] = int(color[2] * alpha + image[offset + 2] * inverse)
    image[offset + 3] = 255


def _draw_disc(
    image: bytearray,
    width: int,
    height: int,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, int, int, int],
) -> None:
    left = int(cx - radius)
    right = int(cx + radius) + 1
    top = int(cy - radius)
    bottom = int(cy + radius) + 1
    limit = radius * radius
    for y in range(top, bottom):
        for x in range(left, right):
            if (x - cx) * (x - cx) + (y - cy) * (y - cy) <= limit:
                _blend_pixel(image, width, height, x, y, color)


def _draw_segment(
    image: bytearray,
    width: int,
    height: int,
    start: tuple[float, float],
    end: tuple[float, float],
    thickness: float,
    color: tuple[int, int, int, int],
) -> None:
    distance = max(abs(end[0] - start[0]), abs(end[1] - start[1]), 1)
    steps = int(distance)
    for step in range(steps + 1):
        t = step / steps
        x = start[0] + (end[0] - start[0]) * t
        y = start[1] + (end[1] - start[1]) * t
        _draw_disc(image, width, height, x, y, thickness / 2, color)


def _draw_text_rgba(
    image: bytearray,
    width: int,
    height: int,
    text: str,
    center: tuple[float, float],
    color: tuple[int, int, int, int],
) -> None:
    scale = 2
    glyph_width = 3 * scale
    normalized = text.upper()
    total_width = len(normalized) * glyph_width + max(0, len(normalized) - 1) * scale
    x0 = round(center[0] - total_width / 2)
    y0 = round(center[1] - 5 * scale / 2)
    for index, character in enumerate(normalized):
        pattern = _TEXT_GLYPHS.get(character, _TEXT_GLYPHS[" "])
        x_base = x0 + index * (glyph_width + scale)
        for row_index, row in enumerate(pattern):
            for col_index, value in enumerate(row):
                if value != "1":
                    continue
                for ox in range(scale):
                    for oy in range(scale):
                        _blend_pixel(
                            image,
                            width,
                            height,
                            x_base + col_index * scale + ox,
                            y0 + row_index * scale + oy,
                            color,
                        )


def _draw_overlay_png(image: bytearray, width: int, height: int, dataset: TripDataset) -> None:
    points = [
        _screen(stop.coordinate)
        for stop in sorted(dataset.stops, key=lambda value: value.index)
    ]
    for start, end in zip(points, points[1:]):
        _draw_segment(image, width, height, start, end, 11, (247, 231, 198, 220))
    for start, end in zip(points, points[1:]):
        _draw_segment(image, width, height, start, end, 6, (159, 47, 34, 245))
    for stop in dataset.stops:
        x, y = _screen(stop.coordinate)
        _draw_disc(image, width, height, x, y, 13, (37, 27, 17, 230))
        _draw_disc(image, width, height, x, y, 10, (240, 200, 75, 245))
        _draw_text_rgba(image, width, height, str(stop.index), (x, y), (33, 24, 14, 255))


def _write_overlay_png(path: Path, background: Path, dataset: TripDataset) -> None:
    width, height, image = _read_png_rgba(background)
    _draw_overlay_png(image, width, height, dataset)
    stride = width * 4
    raw = b"".join(b"\x00" + image[row * stride : (row + 1) * stride] for row in range(height))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(raw, 9))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _write_fallback_pdf(path: Path) -> None:
    content = b"BT /F1 18 Tf 72 520 Td (Background poster SVG is the print master.) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 474] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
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


def write_background_poster(
    dataset: TripDataset,
    output_dir: Path | str,
    background_path: Path | str = DEFAULT_BACKGROUND,
) -> tuple[Path, Path, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    svg_path = output / "map-background-poster.svg"
    pdf_path = output / "map-background-poster.pdf"
    png_path = output / "map-background-poster.png"
    background = Path(background_path)
    _png_size(background)
    svg_path.write_text(render_background_poster(dataset, background), encoding="utf-8")
    _write_fallback_pdf(pdf_path)
    _write_overlay_png(png_path, background, dataset)
    return svg_path, pdf_path, png_path
