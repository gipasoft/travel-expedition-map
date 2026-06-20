from __future__ import annotations

from pathlib import Path
import struct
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


def write_shapefile_zip(
    tmp_path: Path,
    stem: str,
    records: list[tuple[dict[str, str], list[list[tuple[float, float]]]]],
    shape_type: int = 5,
) -> Path:
    shp = tmp_path / f"{stem}.shp"
    dbf = tmp_path / f"{stem}.dbf"
    _write_test_shp(shp, records, shape_type)
    _write_test_dbf(dbf, [attributes for attributes, _ in records])
    archive_path = tmp_path / f"{stem}.zip"
    with ZipFile(archive_path, "w", ZIP_DEFLATED) as archive:
        archive.write(shp, shp.name)
        archive.write(dbf, dbf.name)
    return archive_path


def _write_test_shp(
    path: Path,
    records: list[tuple[dict[str, str], list[list[tuple[float, float]]]]],
    shape_type: int,
) -> None:
    bounds = [
        coordinate
        for _, parts in records
        for part in parts
        for coordinate in part
    ] or [(0.0, 0.0)]
    xmin = min(lon for lon, _ in bounds)
    ymin = min(lat for _, lat in bounds)
    xmax = max(lon for lon, _ in bounds)
    ymax = max(lat for _, lat in bounds)
    record_bodies: list[bytes] = []
    for _, parts in records:
        if not parts:
            body = struct.pack("<i", 0)
        elif shape_type == 1:
            lon, lat = parts[0][0]
            body = struct.pack("<idd", shape_type, lon, lat)
        else:
            coordinates = [coordinate for part in parts for coordinate in part]
            part_offsets = []
            offset = 0
            for part in parts:
                part_offsets.append(offset)
                offset += len(part)
            bxmin = min(lon for lon, _ in coordinates)
            bymin = min(lat for _, lat in coordinates)
            bxmax = max(lon for lon, _ in coordinates)
            bymax = max(lat for _, lat in coordinates)
            body = struct.pack(
                "<iddddii",
                shape_type,
                bxmin,
                bymin,
                bxmax,
                bymax,
                len(parts),
                len(coordinates),
            )
            body += b"".join(struct.pack("<i", value) for value in part_offsets)
            body += b"".join(struct.pack("<dd", lon, lat) for lon, lat in coordinates)
        record_bodies.append(body)
    file_length_words = 50 + sum(4 + len(body) // 2 for body in record_bodies)
    header = struct.pack(
        ">iiiiiii",
        9994,
        0,
        0,
        0,
        0,
        0,
        file_length_words,
    )
    header += struct.pack("<ii", 1000, shape_type)
    header += struct.pack("<dddddddd", xmin, ymin, xmax, ymax, 0, 0, 0, 0)
    with path.open("wb") as handle:
        handle.write(header)
        for index, body in enumerate(record_bodies, start=1):
            handle.write(struct.pack(">ii", index, len(body) // 2))
            handle.write(body)


def _write_test_dbf(path: Path, records: list[dict[str, str]]) -> None:
    fields = [("NAME", 32), ("ADM0_A3", 8), ("REGION", 16)]
    header_length = 32 + 32 * len(fields) + 1
    record_length = 1 + sum(length for _, length in fields)
    header = bytearray(32)
    header[0] = 0x03
    header[1:4] = bytes((26, 1, 1))
    header[4:8] = len(records).to_bytes(4, "little")
    header[8:10] = header_length.to_bytes(2, "little")
    header[10:12] = record_length.to_bytes(2, "little")
    descriptors = bytearray()
    for name, length in fields:
        descriptor = bytearray(32)
        encoded_name = name.encode("ascii")
        descriptor[: len(encoded_name)] = encoded_name
        descriptor[11] = ord("C")
        descriptor[16] = length
        descriptors.extend(descriptor)
    rows = bytearray()
    for record in records:
        rows.extend(b" ")
        for name, length in fields:
            rows.extend(record.get(name, "").encode("ascii")[:length].ljust(length))
    path.write_bytes(bytes(header) + bytes(descriptors) + b"\r" + bytes(rows) + b"\x1a")
