from __future__ import annotations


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
