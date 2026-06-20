from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from usa_ovest.render_browser import (
    POSTER_PX,
    find_browser,
    png_command,
    pdf_command,
    png_wrapper_html,
    pdf_wrapper_html,
    render_svg_to_png,
    render_svg_to_pdf,
)


class FindBrowserTests(unittest.TestCase):
    def test_returns_first_existing_candidate(self) -> None:
        missing = Path("Z:/nope/msedge.exe")
        present = Path(__file__)  # any real file stands in for a browser exe
        self.assertEqual(find_browser((missing, present)), present)

    def test_returns_none_when_no_candidate_exists(self) -> None:
        self.assertIsNone(find_browser((Path("Z:/a.exe"), Path("Z:/b.exe"))))


class WrapperAndCommandTests(unittest.TestCase):
    def test_png_wrapper_inlines_svg_and_sets_pixel_size(self) -> None:
        html = png_wrapper_html("<svg id='poster'></svg>")
        self.assertIn("<svg id='poster'></svg>", html)
        self.assertIn(f"{POSTER_PX[0]}px", html)
        self.assertIn(f"{POSTER_PX[1]}px", html)
        self.assertIn("margin:0", html.replace(" ", ""))

    def test_pdf_wrapper_sets_a2_page(self) -> None:
        html = pdf_wrapper_html("<svg id='poster'></svg>")
        self.assertIn("<svg id='poster'></svg>", html)
        self.assertIn("size:594mm420mm", html.replace(" ", ""))

    def test_png_command_has_headless_screenshot_and_scale(self) -> None:
        cmd = png_command(Path("chrome.exe"), Path("w.html"), Path("o.png"), scale=2)
        self.assertEqual(cmd[0], "chrome.exe")
        self.assertIn("--headless=new", cmd)
        self.assertIn("--screenshot=o.png", cmd)
        self.assertIn("--force-device-scale-factor=2", cmd)
        self.assertIn(f"--window-size={POSTER_PX[0]},{POSTER_PX[1]}", cmd)
        self.assertTrue(cmd[-1].startswith("file://"))

    def test_pdf_command_prints_to_pdf(self) -> None:
        cmd = pdf_command(Path("chrome.exe"), Path("w.html"), Path("o.pdf"))
        self.assertIn("--print-to-pdf=o.pdf", cmd)
        self.assertIn("--no-pdf-header-footer", cmd)


class RenderOrchestrationTests(unittest.TestCase):
    def test_render_png_invokes_runner_with_screenshot_target(self) -> None:
        calls: list[list[str]] = []
        with TemporaryDirectory() as tmp:
            svg = Path(tmp) / "poster.svg"
            svg.write_text("<svg id='poster'></svg>", encoding="utf-8")
            out = Path(tmp) / "poster.png"
            result = render_svg_to_png(
                svg, out, browser=Path("chrome.exe"), runner=calls.append
            )
            self.assertEqual(result, out)
            self.assertEqual(len(calls), 1)
            # Check that the runner was called with a command containing the resolved output path
            cmd = calls[0]
            resolved_out = out.resolve()
            self.assertTrue(
                any(arg.startswith("--screenshot=") and str(resolved_out) in arg for arg in cmd),
                f"Expected --screenshot with {resolved_out} in {cmd}"
            )

    def test_render_pdf_invokes_runner_with_pdf_target(self) -> None:
        calls: list[list[str]] = []
        with TemporaryDirectory() as tmp:
            svg = Path(tmp) / "poster.svg"
            svg.write_text("<svg id='poster'></svg>", encoding="utf-8")
            out = Path(tmp) / "poster.pdf"
            result = render_svg_to_pdf(
                svg, out, browser=Path("chrome.exe"), runner=calls.append
            )
            self.assertEqual(result, out)
            self.assertEqual(len(calls), 1)
            # Check that the runner was called with a command containing the resolved output path
            cmd = calls[0]
            resolved_out = out.resolve()
            self.assertTrue(
                any(arg.startswith("--print-to-pdf=") and str(resolved_out) in arg for arg in cmd),
                f"Expected --print-to-pdf with {resolved_out} in {cmd}"
            )
