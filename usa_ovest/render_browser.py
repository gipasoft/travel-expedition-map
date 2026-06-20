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
