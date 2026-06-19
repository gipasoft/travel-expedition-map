from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


KML_HEADER = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Test trip</name>
"""
KML_FOOTER = "</Document></kml>"


def write_kmz(tmp_path: Path, body: str, entry_name: str = "doc.kml") -> Path:
    path = tmp_path / "trip.kmz"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(entry_name, KML_HEADER + body + KML_FOOTER)
    return path


def write_empty_zip(tmp_path: Path) -> Path:
    path = tmp_path / "empty.kmz"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("readme.txt", "not a KML file")
    return path


def sample_body() -> str:
    return """
    <Folder><name>Hotel</name>
      <Placemark>
        <name>Test Hotel</name><description>One night</description>
        <styleUrl>#hotel</styleUrl>
        <Point><coordinates>-118.2500,34.0500,12</coordinates></Point>
      </Placemark>
    </Folder>
    <Folder><name>Route</name>
      <Placemark><name>Day 1</name><LineString><coordinates>
        -118.25,34.05,0 -116.32,34.13,0
      </coordinates></LineString></Placemark>
    </Folder>
    """
