from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class PhotoEntry:
    key: str
    landmark: str
    url: str
    license: str
    attribution: str
    filename: str


def load_photo_manifest(path: Path | str) -> tuple[PhotoEntry, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return tuple(PhotoEntry(**record) for record in data)


Downloader = Callable[[str, Path], None]

_USER_AGENT = "travel-expedition-map/1.0 (personal trip poster; contact: gparmeggiani@gmail.com)"


def _default_downloader(url: str, destination: Path) -> None:
    request = Request(url, headers={"User-Agent": _USER_AGENT})
    with urlopen(request, timeout=60) as response:
        destination.write_bytes(response.read())


def download_photos(
    entries: tuple[PhotoEntry, ...],
    cache_dir: Path | str,
    downloader: Downloader = _default_downloader,
) -> dict[str, Path]:
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for entry in entries:
        destination = cache / entry.filename
        if not destination.exists():
            downloader(entry.url, destination)
        paths[entry.key] = destination
    return paths
