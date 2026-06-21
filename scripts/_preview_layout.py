"""Throwaway preview: render the 3-column expedition poster to PNG for review."""
from __future__ import annotations

from pathlib import Path

from usa_ovest.assets_fetch import build_photo_data_uris, image_data_uri
from usa_ovest.classification import classify_placemarks
from usa_ovest.config import load_config
from usa_ovest.dataset import build_dataset
from usa_ovest.geodata import load_natural_earth
from usa_ovest.kmz_parser import parse_kmz
from usa_ovest.poster_layout import render_expedition_poster
from usa_ovest.render_browser import find_browser, render_svg_to_png

ROOT = Path(__file__).resolve().parent.parent
KMZ = Path(r"C:\Users\giorg\Downloads\USA Ovest - Ottobre 2026.kmz")
CACHE = ROOT / "data/cache/natural-earth"

parsed = parse_kmz(KMZ)
config = load_config(ROOT / "config/trip.json")
classified = classify_placemarks(parsed.placemarks, config)
dataset = build_dataset(parsed, classified, config)
geodata = load_natural_earth({
    "states": CACHE / "ne_50m_admin_1_states_provinces.zip",
    "coastlines": CACHE / "ne_50m_coastline.zip",
    "lakes": CACHE / "ne_50m_lakes.zip",
    "rivers": CACHE / "ne_50m_rivers_lake_centerlines.zip",
    "countries": CACHE / "ne_50m_admin_0_countries.zip",
    "places": CACHE / "ne_50m_populated_places.zip",
})
photos = build_photo_data_uris(ROOT / "assets/photos/manifest.json", ROOT / "assets/photos")
print("photos:", len(photos))

out = ROOT / "output"
out.mkdir(exist_ok=True)
base_uri = image_data_uri(ROOT / "assets/basemap/painted-southwest.png")
svg = render_expedition_poster(dataset, geodata, photos=photos, base_image_uri=base_uri)
svg_path = out / "poster-v2.svg"
svg_path.write_text(svg, encoding="utf-8")
browser = find_browser()
render_svg_to_png(svg_path, out / "poster-v2.png", browser=browser, scale=2)
print("wrote", out / "poster-v2.png")
