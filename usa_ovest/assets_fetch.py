from __future__ import annotations

import base64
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


_IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def image_data_uri(path: Path | str) -> str:
    path = Path(path)
    mime = _IMAGE_MIME.get(path.suffix.lower(), "image/jpeg")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def font_face_css(
    family: str,
    path: Path | str,
    *,
    weight: str = "400",
    style: str = "normal",
) -> str:
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return (
        "@font-face{"
        f"font-family:'{family}';font-style:{style};font-weight:{weight};"
        f"src:url(data:font/woff2;base64,{encoded}) format('woff2');"
        "}"
    )


def build_photo_data_uris(
    manifest_path: Path | str,
    cache_dir: Path | str,
    downloader: Downloader = _default_downloader,
) -> dict[str, str]:
    entries = load_photo_manifest(manifest_path)
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    uris: dict[str, str] = {}
    for entry in entries:
        destination = cache / entry.filename
        try:
            if not destination.exists():
                downloader(entry.url, destination)
            uris[entry.key] = image_data_uri(destination)
        except OSError:
            continue
    return uris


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
