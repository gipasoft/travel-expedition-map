from __future__ import annotations

import unittest
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_technical_map import collision_dataset, dataset, geodata
from usa_ovest.config import TimelineEntry
from usa_ovest.dataset import ResolvedHighlight, ResolvedStop, TripDataset
from usa_ovest.models import ClassifiedPlacemark, Coordinate, Placemark
from usa_ovest.poster_map import render_poster_map, write_poster_map


def css_font_size(svg: str, css_class: str) -> float:
    style = re.search(r"<style>(.*?)</style>", svg, re.S)
    assert style is not None
    size = None
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]+)\}", style.group(1)):
        selector_list = [selector.strip() for selector in selectors.split(",")]
        if f".{css_class}" not in selector_list:
            continue
        match = re.search(r"font-size:([0-9.]+)px", body)
        if match:
            size = float(match.group(1))
    assert size is not None, f"missing font-size for {css_class}"
    return size


def poster_dataset() -> TripDataset:
    source = dataset()
    return TripDataset(
        document_name=source.document_name,
        folders=source.folders,
        placemarks=source.placemarks,
        stops=source.stops,
        highlights=source.highlights,
        timeline=(
            TimelineEntry("2026-10-07", "Los Angeles"),
            TimelineEntry("2026-10-11", "Grand Canyon"),
            TimelineEntry("2026-10-17", "Las Vegas"),
            TimelineEntry("2026-10-23", "San Francisco"),
            TimelineEntry("2026-10-28", "Los Angeles"),
        ),
        warnings=source.warnings,
        technical_labels=source.technical_labels,
        label_overrides=source.label_overrides,
    )


def cleanup_dataset() -> TripDataset:
    source = poster_dataset()
    parks = (
        ClassifiedPlacemark(
            Placemark(
                id="bryce-it",
                source_index=101,
                name="Parco nazionale del Bryce Canyon",
                folder="Parchi",
                description=None,
                style_url=None,
                geometry_type="Point",
                coordinates=(Coordinate(-112.1871, 37.5930),),
            ),
            "parco",
            "folder:Parchi",
            None,
        ),
        ClassifiedPlacemark(
            Placemark(
                id="bryce-en",
                source_index=102,
                name="Bryce Canyon National Park, Utah, Stati Uniti",
                folder="Parchi",
                description=None,
                style_url=None,
                geometry_type="Point",
                coordinates=(Coordinate(-112.1871, 37.5930),),
            ),
            "parco",
            "name:Bryce",
            None,
        ),
        ClassifiedPlacemark(
            Placemark(
                id="monument-suffix",
                source_index=103,
                name="Monument Valley, Arizona, Stati Uniti",
                folder="Parchi",
                description=None,
                style_url=None,
                geometry_type="Point",
                coordinates=(Coordinate(-110.0985, 36.9980),),
            ),
            "parco",
            "name:Monument Valley",
            None,
        ),
        ClassifiedPlacemark(
            Placemark(
                id="death-valley-suffix",
                source_index=104,
                name="Death Valley, California, Stati Uniti",
                folder="Parchi",
                description=None,
                style_url=None,
                geometry_type="Point",
                coordinates=(Coordinate(-116.8258, 36.5323),),
            ),
            "parco",
            "name:Death Valley",
            None,
        ),
    )
    return TripDataset(
        document_name=source.document_name,
        folders=source.folders,
        placemarks=(*source.placemarks, *parks),
        stops=source.stops,
        highlights=source.highlights,
        timeline=(
            TimelineEntry("2026-10-07", "Los Angeles"),
            TimelineEntry("2026-10-09", "Joshua Tree"),
            TimelineEntry("2026-10-11", "Grand Canyon"),
            TimelineEntry("2026-10-13", "Monument Valley"),
            TimelineEntry("2026-10-14", "Page"),
            TimelineEntry("2026-10-15", "Bryce"),
            TimelineEntry("2026-10-16", "Zion"),
            TimelineEntry("2026-10-17", "Las Vegas"),
            TimelineEntry("2026-10-18", "Death Valley"),
            TimelineEntry("2026-10-20", "Yosemite"),
            TimelineEntry("2026-10-22", "Sequoia"),
            TimelineEntry("2026-10-23", "San Francisco"),
            TimelineEntry("2026-10-26", "Big Sur / Morro Bay"),
            TimelineEntry("2026-10-27", "Los Angeles"),
        ),
        warnings=source.warnings,
        technical_labels=source.technical_labels,
        label_overrides=source.label_overrides,
    )


def iconic_highlight_dataset() -> TripDataset:
    source = collision_dataset()
    return TripDataset(
        document_name=source.document_name,
        folders=source.folders,
        placemarks=source.placemarks,
        stops=source.stops,
        highlights=(
            ResolvedHighlight("Golden Gate Bridge", Coordinate(-122.4783, 37.8199), "config", None),
            ResolvedHighlight("Alcatraz", Coordinate(-122.4230, 37.8267), "config", None),
            ResolvedHighlight("Bixby Bridge", Coordinate(-121.9018, 36.3714), "config", None),
            ResolvedHighlight("McWay Falls", Coordinate(-121.6724, 36.1583), "config", None),
            ResolvedHighlight("Horseshoe Bend", Coordinate(-111.5104, 36.8792), "config", None),
            ResolvedHighlight("Antelope Canyon", Coordinate(-111.3743, 36.8619), "config", None),
            ResolvedHighlight("Sphere Las Vegas", Coordinate(-115.1776, 36.1205), "config", None),
            ResolvedHighlight("Half Dome", Coordinate(-119.5332, 37.7459), "config", None),
            ResolvedHighlight("General Sherman Tree", Coordinate(-118.7519, 36.5817), "config", None),
        ),
        timeline=source.timeline,
        warnings=source.warnings,
        technical_labels=source.technical_labels,
        label_overrides=source.label_overrides,
    )


def bridgeport_dataset() -> TripDataset:
    source = collision_dataset()
    stops = tuple(
        ResolvedStop(11, "Bridgeport / Lee Vining", Coordinate(-119.1208, 38.2550), "config", None, None)
        if stop.index == 11
        else stop
        for stop in source.stops
    )
    return TripDataset(
        document_name=source.document_name,
        folders=source.folders,
        placemarks=source.placemarks,
        stops=stops,
        highlights=source.highlights,
        timeline=source.timeline,
        warnings=source.warnings,
        technical_labels=source.technical_labels,
        label_overrides=source.label_overrides,
    )


class PosterMapTests(unittest.TestCase):
    def test_render_poster_map_has_a2_layout_sidebar_and_editorial_hierarchy(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        self.assertIn('width="594mm"', svg)
        self.assertIn('height="420mm"', svg)
        self.assertIn('data-phase="3"', svg)
        self.assertIn('data-projection="EPSG:5070"', svg)
        self.assertIn('id="poster-map"', svg)
        self.assertIn('data-map-share="75"', svg)
        self.assertIn('data-map-width="452"', svg)
        self.assertIn('data-outer-margin="8"', svg)
        self.assertIn('id="poster-sidebar"', svg)
        self.assertIn("Expedition Summary", svg)
        self.assertIn("National Parks", svg)
        self.assertIn("Route Overview", svg)
        self.assertIn("USA WESTERN PARKS EXPEDITION 2026", svg)
        self.assertIn("California &#8226; Nevada &#8226; Arizona &#8226; Utah", svg)
        self.assertIn("7-28 October 2026", svg)
        self.assertIn("22 giorni", svg)
        self.assertIn("circa 5000 km", svg)
        self.assertIn("4 stati", svg)
        self.assertIn("8 National Parks + Monument Valley Tribal Park", svg)
        self.assertIn("21 pernottamenti", svg)
        self.assertIn('id="poster-timeline"', svg)
        self.assertIn("Grand Canyon", svg)
        self.assertIn("San Francisco", svg)
        self.assertEqual(svg.count('class="poster-route"'), 3)
        self.assertEqual(svg.count('class="poster-stop"'), 16)
        self.assertEqual(svg.count('class="poster-highlight"'), 9)
        self.assertLessEqual(svg.count('class="poster-label-leader"'), 9)
        self.assertNotIn('class="poster-city-label"', svg)

    def test_revision_adds_major_stop_and_state_labels(self) -> None:
        svg = render_poster_map(collision_dataset(), geodata())
        for label in (
            "Los Angeles",
            "Grand Canyon",
            "Monument Valley",
            "Las Vegas",
            "San Francisco",
            "Big Sur",
        ):
            self.assertIn(f'data-major-stop="{label}"', svg)
        self.assertIn('data-label="Yosemite National Park"', svg)
        self.assertNotIn('data-major-stop="Yosemite"', svg)
        for label in ("California", "Nevada", "Arizona", "Utah"):
            self.assertIn(f'data-state-label="{label}"', svg)
        self.assertIn('class="major-stop-label"', svg)
        self.assertIn('class="state-label"', svg)
        for label in ("San Francisco", "Los Angeles", "Grand Canyon", "Las Vegas"):
            self.assertNotIn(f'data-label="{label}"', svg)
        self.assertNotIn("monospace", svg.lower())
        self.assertNotIn("pixel", svg.lower())

    def test_phase_31_uses_european_timeline_dates_and_all_main_entries(self) -> None:
        svg = render_poster_map(cleanup_dataset(), geodata())
        for expected in (
            "07/10",
            "09/10",
            "11/10",
            "13/10",
            "14/10",
            "15/10",
            "16/10",
            "17/10",
            "18/10",
            "20/10",
            "22/10",
            "23/10",
            "26/10",
            "27/10",
        ):
            self.assertIn(f">{expected}<", svg)
        self.assertNotIn(">10/07<", svg)
        self.assertIn(">Big Sur / Morro Bay<", svg)

    def test_phase_31_cleans_duplicate_and_suffixed_park_labels(self) -> None:
        svg = render_poster_map(cleanup_dataset(), geodata())
        self.assertEqual(svg.count('data-label="Bryce Canyon National Park"'), 1)
        self.assertIn('data-label="Monument Valley"', svg)
        self.assertIn('data-label="Death Valley"', svg)
        for unwanted in (
            "Parco nazionale del Bryce Canyon",
            "Bryce Canyon National Park, Utah, Stati Uniti",
            "Monument Valley, Arizona, Stati Uniti",
            "Death Valley, California, Stati Uniti",
            "California, Stati Uniti",
            "Utah, Stati Uniti",
            "Arizona, Stati Uniti",
        ):
            self.assertNotIn(unwanted, svg)

    def test_phase_31_prioritizes_yosemite_and_san_francisco_area(self) -> None:
        svg = render_poster_map(collision_dataset(), geodata())
        self.assertIn('data-major-stop="San Francisco"', svg)
        self.assertEqual(svg.count('data-label="Yosemite National Park"'), 1)
        self.assertNotIn('data-major-stop="Yosemite"', svg)
        self.assertIn('data-priority="95"', svg)
        self.assertIn('data-label-rank="secondary"', svg)
        self.assertLessEqual(svg.count('class="poster-label-leader"'), 6)

    def test_poster_label_layout_stays_inside_map_without_overlaps(self) -> None:
        svg = render_poster_map(collision_dataset(), geodata())
        boxes = [
            tuple(float(value) for value in match)
            for match in re.findall(
                r'data-box="([0-9.\-]+),([0-9.\-]+),([0-9.\-]+),([0-9.\-]+)"',
                svg,
            )
        ]
        for index, left in enumerate(boxes):
            self.assertGreaterEqual(left[0], 0)
            self.assertGreaterEqual(left[1], 0)
            self.assertLessEqual(left[2], 452)
            self.assertLessEqual(left[3], 404)
            for right in boxes[index + 1 :]:
                overlaps = (
                    left[0] < right[2]
                    and left[2] > right[0]
                    and left[1] < right[3]
                    and left[3] > right[1]
                )
                self.assertFalse(overlaps, f"poster label boxes overlap: {left} vs {right}")

    def test_final_polish_scales_map_and_deemphasizes_bridgeport(self) -> None:
        svg = render_poster_map(bridgeport_dataset(), geodata())
        self.assertIn('data-scale-polish="1.05"', svg)
        self.assertIn('data-secondary-stop="Bridgeport / Lee Vining"', svg)
        self.assertIn('class="secondary-stop-label"', svg)
        self.assertNotIn('data-major-stop="Bridgeport / Lee Vining"', svg)

    def test_final_polish_adds_parks_total_to_expedition_summary(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        summary = svg.split('<g id="expedition-summary">', 1)[1].split("</g>", 1)[0]
        self.assertIn("8 National Parks +", summary)
        self.assertIn("Monument Valley Tribal Park", summary)

    def test_final_polish_highlight_callouts_are_iconic_but_subtle(self) -> None:
        svg = render_poster_map(iconic_highlight_dataset(), geodata())
        for label in (
            "Golden Gate Bridge",
            "Bixby Bridge",
            "Half Dome",
            "Horseshoe Bend",
            "Antelope Canyon",
            "Sphere Las Vegas",
        ):
            self.assertIn(f'data-label="{label}"', svg)
            self.assertIn(f'data-callout="{label}"', svg)
        self.assertIn('class="poster-callout-dot"', svg)
        self.assertIn('class="poster-callout-halo"', svg)
        self.assertNotIn('data-callout="Alcatraz"', svg)

    def test_phase_three_baseline_has_no_print_readability_warnings(self) -> None:
        svg = render_poster_map(cleanup_dataset(), geodata())
        self.assertGreaterEqual(css_font_size(svg, "sidebar-kicker"), 4.5)
        self.assertGreaterEqual(css_font_size(svg, "section-title"), 4.5)
        self.assertGreaterEqual(css_font_size(svg, "summary-detail"), 4.5)
        self.assertGreaterEqual(css_font_size(svg, "timeline-date"), 4.0)
        self.assertGreaterEqual(css_font_size(svg, "timeline-stop"), 4.1)
        self.assertGreaterEqual(css_font_size(svg, "secondary-stop-label"), 4.5)
        summary = svg.split('<g id="expedition-summary">', 1)[1].split("</g>", 1)[0]
        self.assertIn(">8 National Parks +<", summary)
        self.assertIn(">Monument Valley Tribal Park<", summary)

    def test_write_poster_map_creates_svg_pdf_png(self) -> None:
        with TemporaryDirectory() as directory:
            paths = write_poster_map(poster_dataset(), geodata(), Path(directory))
            signatures = {path.name: path.read_bytes()[:8] for path in paths}
        self.assertEqual([path.name for path in paths], ["map-poster.svg", "map-poster.pdf", "map-poster.png"])
        self.assertTrue(signatures["map-poster.svg"].startswith(b"<?xml"))
        self.assertTrue(signatures["map-poster.pdf"].startswith(b"%PDF"))
        self.assertEqual(signatures["map-poster.png"], b"\x89PNG\r\n\x1a\n")

    def test_poster_has_paper_texture_and_frame(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        self.assertIn("feTurbulence", svg)
        self.assertIn("url(#paper-vignette)", svg)

    def test_poster_has_compass_and_pine_parks(self) -> None:
        svg = render_poster_map(cleanup_dataset(), geodata())
        self.assertIn('class="compass-rose"', svg)
        self.assertIn('class="poster-pine"', svg)

    def test_poster_title_uses_display_font_class(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        self.assertIn('class="poster-title"', svg)

    def test_render_accepts_photos_and_emits_medallions(self) -> None:
        photos = {"half_dome": "data:image/png;base64,AAA"}
        svg = render_poster_map(poster_dataset(), geodata(), photos=photos)
        self.assertIn('class="photo-medallion"', svg)
        self.assertIn("data:image/png;base64,AAA", svg)

    def test_render_without_photos_has_no_medallions(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        self.assertNotIn('class="photo-medallion"', svg)

    def test_photo_strip_present_with_photos(self) -> None:
        photos = {k: "data:image/png;base64,A" for k in
                  ("half_dome", "bryce", "grand_canyon")}
        svg = render_poster_map(poster_dataset(), geodata(), photos=photos)
        self.assertIn('class="photo-strip"', svg)

    def test_photo_strip_absent_without_photos(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        self.assertNotIn('class="photo-strip"', svg)

    def test_poster_has_terrain_and_quote(self) -> None:
        svg = render_poster_map(poster_dataset(), geodata())
        self.assertIn('class="terrain-tints"', svg)
        self.assertIn('class="quote-ribbon"', svg)


if __name__ == "__main__":
    unittest.main()
