from __future__ import annotations

import html as _html
from itertools import count as _count
from pathlib import Path

from .assets_fetch import font_face_css

_CLIP_IDS = _count(1)


def paper_defs() -> str:
    return (
        "<defs>"
        '<filter id="paper-grain" x="0" y="0" width="100%" height="100%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" '
        'stitchTiles="stitch" result="noise"/>'
        '<feColorMatrix in="noise" type="saturate" values="0"/>'
        '<feComponentTransfer><feFuncA type="linear" slope="0.06"/></feComponentTransfer>'
        '<feComposite operator="over" in2="SourceGraphic"/>'
        "</filter>"
        '<radialGradient id="paper-vignette" cx="50%" cy="48%" r="72%">'
        '<stop offset="60%" stop-color="#000000" stop-opacity="0"/>'
        '<stop offset="100%" stop-color="#3a2c18" stop-opacity="0.18"/>'
        "</radialGradient>"
        "</defs>"
    )


def paper_overlay() -> str:
    return (
        '<rect x="0" y="0" width="594" height="420" filter="url(#paper-grain)" '
        'fill="#efe5cf"/>'
        '<rect x="0" y="0" width="594" height="420" fill="url(#paper-vignette)"/>'
        '<rect x="10" y="10" width="574" height="400" fill="none" '
        'stroke="#5a4934" stroke-width="0.8"/>'
        '<rect x="13" y="13" width="568" height="394" fill="none" '
        'stroke="#5a4934" stroke-width="0.4"/>'
    )


def compass_rose(cx: float, cy: float, r: float) -> str:
    inner = r * 0.32
    points = []
    for angle_deg, char, dx, dy in ((0, "N", 0, -r - 3), (90, "E", r + 3, 0),
                                    (180, "S", 0, r + 6), (270, "W", -r - 3, 0)):
        points.append(f'<text class="compass-letter" x="{cx + dx:.1f}" '
                      f'y="{cy + dy:.1f}" text-anchor="middle">{char}</text>')
    star = (
        f'M {cx:.1f} {cy - r:.1f} L {cx + inner:.1f} {cy - inner:.1f} '
        f'L {cx + r:.1f} {cy:.1f} L {cx + inner:.1f} {cy + inner:.1f} '
        f'L {cx:.1f} {cy + r:.1f} L {cx - inner:.1f} {cy + inner:.1f} '
        f'L {cx - r:.1f} {cy:.1f} L {cx - inner:.1f} {cy - inner:.1f} Z'
    )
    return (
        '<g class="compass-rose">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r + 4:.1f}" fill="none" '
        'stroke="#7c6b54" stroke-width="0.5"/>'
        f'<path d="{star}" fill="#9c6b3b" stroke="#5a4934" stroke-width="0.4"/>'
        + "".join(points) +
        "</g>"
    )


def pine_tree(cx: float, cy: float, scale: float = 1.0) -> str:
    s = scale
    trunk = (f'<rect x="{cx - 0.6 * s:.1f}" y="{cy:.1f}" width="{1.2 * s:.1f}" '
             f'height="{1.8 * s:.1f}" fill="#5a3a22"/>')
    foliage = (f'M {cx:.1f} {cy - 6 * s:.1f} L {cx + 3 * s:.1f} {cy:.1f} '
               f'L {cx - 3 * s:.1f} {cy:.1f} Z')
    return (
        '<g class="poster-pine">'
        + trunk +
        f'<path d="{foliage}" fill="#56865a" stroke="#2d5636" stroke-width="0.4"/>'
        "</g>"
    )


def font_style_block(fonts_dir: Path | str) -> str:
    fonts_dir = Path(fonts_dir)
    specs = (
        ("Cinzel", "Cinzel-Bold.woff2", "700"),
        ("EB Garamond", "EBGaramond-Regular.woff2", "400"),
    )
    rules = [
        font_face_css(family, fonts_dir / filename, weight=weight)
        for family, filename, weight in specs
        if (fonts_dir / filename).exists()
    ]
    return "".join(rules)


def photo_strip(
    entries: list[tuple[str, str]],
    x: float,
    y: float,
    width: float,
    height: float,
) -> str:
    if not entries:
        return ""
    gap = 3.0
    count = len(entries)
    cell = (width - gap * (count - 1)) / count
    cells = []
    for index, (data_uri, caption) in enumerate(entries):
        cx = x + index * (cell + gap)
        clip_id = f"strip-clip-{next(_CLIP_IDS)}"
        cells.append(
            f'<clipPath id="{clip_id}"><rect x="{cx:.1f}" y="{y:.1f}" '
            f'width="{cell:.1f}" height="{height - 5:.1f}" rx="1.5"/></clipPath>'
            f'<image href="{data_uri}" x="{cx:.1f}" y="{y:.1f}" width="{cell:.1f}" '
            f'height="{height - 5:.1f}" preserveAspectRatio="xMidYMid slice" '
            f'clip-path="url(#{clip_id})"/>'
            f'<rect x="{cx:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{height - 5:.1f}" '
            'rx="1.5" fill="none" stroke="#5a4934" stroke-width="0.5"/>'
            f'<text class="strip-caption" x="{cx + cell / 2:.1f}" y="{y + height:.1f}" '
            f'text-anchor="middle">{_html.escape(caption)}</text>'
        )
    return '<g class="photo-strip">' + "".join(cells) + "</g>"


def photo_medallion(
    cx: float,
    cy: float,
    r: float,
    data_uri: str,
    label: str,
    target: tuple[float, float] | None = None,
) -> str:
    clip_id = f"medallion-clip-{next(_CLIP_IDS)}"
    connector = ""
    if target is not None:
        connector = (
            f'<line class="medallion-leader" x1="{cx:.1f}" y1="{cy:.1f}" '
            f'x2="{target[0]:.1f}" y2="{target[1]:.1f}"/>'
        )
    return (
        '<g class="photo-medallion">'
        + connector
        + f'<clipPath id="{clip_id}"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}"/></clipPath>'
        f'<image href="{data_uri}" x="{cx - r:.1f}" y="{cy - r:.1f}" '
        f'width="{r * 2:.1f}" height="{r * 2:.1f}" preserveAspectRatio="xMidYMid slice" '
        f'clip-path="url(#{clip_id})"/>'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" '
        'stroke="#5a4934" stroke-width="1.1"/>'
        f'<text class="medallion-label" x="{cx:.1f}" y="{cy + r + 4:.1f}" '
        f'text-anchor="middle">{_html.escape(label)}</text>'
        "</g>"
    )
