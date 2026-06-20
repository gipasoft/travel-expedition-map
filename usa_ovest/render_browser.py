from __future__ import annotations

import os
from pathlib import Path


def _default_candidates() -> tuple[Path, ...]:
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    return (
        Path(program_files) / "Google/Chrome/Application/chrome.exe",
        Path(program_files_x86) / "Google/Chrome/Application/chrome.exe",
        Path(program_files) / "Microsoft/Edge/Application/msedge.exe",
        Path(program_files_x86) / "Microsoft/Edge/Application/msedge.exe",
    )


def find_browser(candidates: tuple[Path, ...] | None = None) -> Path | None:
    for candidate in candidates if candidates is not None else _default_candidates():
        if candidate.exists():
            return candidate
    return None


POSTER_PX: tuple[int, int] = (2246, 1588)


def png_wrapper_html(svg_markup: str) -> str:
    width, height = POSTER_PX
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<style>html,body{margin:0;padding:0;background:transparent}"
        f"svg{{width:{width}px;height:{height}px;display:block}}</style></head>"
        f"<body>{svg_markup}</body></html>"
    )


def pdf_wrapper_html(svg_markup: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<style>@page{size:594mm 420mm;margin:0}"
        "html,body{margin:0;padding:0}"
        "svg{width:594mm;height:420mm;display:block}</style></head>"
        f"<body>{svg_markup}</body></html>"
    )


def _file_uri(path: Path) -> str:
    return path.resolve().as_uri()


def png_command(browser: Path, html: Path, out: Path, scale: int = 2) -> list[str]:
    width, height = POSTER_PX
    return [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--default-background-color=00000000",
        f"--force-device-scale-factor={scale}",
        f"--window-size={width},{height}",
        f"--screenshot={out}",
        _file_uri(html),
    ]


def pdf_command(browser: Path, html: Path, out: Path) -> list[str]:
    return [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={out}",
        _file_uri(html),
    ]
