from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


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
