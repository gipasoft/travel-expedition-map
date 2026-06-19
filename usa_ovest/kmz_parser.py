from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from .models import Coordinate, ParsedKml, Placemark


class KmzParseError(ValueError):
    """Raised when a KMZ cannot be converted into supported placemarks."""


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _direct_child(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    return next((child for child in element if _local_name(child.tag) == name), None)


def _child_text(element: ElementTree.Element, name: str) -> str | None:
    child = _direct_child(element, name)
    if child is None or child.text is None:
        return None
    value = child.text.strip()
    return value or None


def _parse_coordinates(text: str | None, placemark_name: str) -> tuple[Coordinate, ...]:
    if not text or not text.strip():
        raise KmzParseError(f"placemark {placemark_name!r} has empty coordinates")

    coordinates: list[Coordinate] = []
    for raw_tuple in text.split():
        parts = [part.strip() for part in raw_tuple.split(",")]
        if len(parts) < 2:
            raise KmzParseError(f"placemark {placemark_name!r} has malformed coordinates")
        try:
            longitude = float(parts[0])
            latitude = float(parts[1])
            altitude = float(parts[2]) if len(parts) > 2 and parts[2] else None
        except ValueError as error:
            raise KmzParseError(
                f"placemark {placemark_name!r} has non-numeric coordinates"
            ) from error
        if not -180 <= longitude <= 180:
            raise KmzParseError(f"placemark {placemark_name!r} longitude is out of range")
        if not -90 <= latitude <= 90:
            raise KmzParseError(f"placemark {placemark_name!r} latitude is out of range")
        coordinates.append(Coordinate(longitude, latitude, altitude))
    return tuple(coordinates)


def _parse_placemark(
    element: ElementTree.Element,
    folder: str | None,
    source_index: int,
) -> Placemark:
    name = _child_text(element, "name") or f"Placemark {source_index}"
    geometry_children = [
        child
        for child in element
        if _local_name(child.tag) in {"Point", "LineString", "Polygon", "MultiGeometry"}
    ]
    if len(geometry_children) != 1:
        raise KmzParseError(f"placemark {name!r} must contain exactly one geometry")

    geometry = geometry_children[0]
    geometry_type = _local_name(geometry.tag)
    if geometry_type not in {"Point", "LineString"}:
        raise KmzParseError(f"placemark {name!r} has unsupported geometry {geometry_type}")
    coordinate_element = _direct_child(geometry, "coordinates")
    coordinates = _parse_coordinates(
        coordinate_element.text if coordinate_element is not None else None,
        name,
    )
    if geometry_type == "Point" and len(coordinates) != 1:
        raise KmzParseError(f"point placemark {name!r} must contain one coordinate")
    if geometry_type == "LineString" and len(coordinates) < 2:
        raise KmzParseError(f"line placemark {name!r} must contain at least two coordinates")

    return Placemark(
        id=f"pm-{source_index:03d}",
        source_index=source_index,
        name=name,
        folder=folder,
        description=_child_text(element, "description"),
        style_url=_child_text(element, "styleUrl"),
        geometry_type=geometry_type,
        coordinates=coordinates,
    )


def _select_kml_entry(archive: ZipFile) -> str:
    entries = [name for name in archive.namelist() if name.lower().endswith(".kml")]
    if not entries:
        raise KmzParseError("KMZ archive does not contain a KML file")
    doc_entries = [name for name in entries if Path(name).name.lower() == "doc.kml"]
    if doc_entries:
        return doc_entries[0]
    if len(entries) == 1:
        return entries[0]
    raise KmzParseError("KMZ archive contains multiple KML files and no doc.kml")


def parse_kmz(path: Path | str) -> ParsedKml:
    source = Path(path)
    try:
        with ZipFile(source) as archive:
            kml_bytes = archive.read(_select_kml_entry(archive))
    except (FileNotFoundError, BadZipFile, OSError) as error:
        raise KmzParseError(f"cannot read KMZ {source}: {error}") from error

    try:
        root = ElementTree.fromstring(kml_bytes)
    except ElementTree.ParseError as error:
        raise KmzParseError(f"KML XML is malformed: {error}") from error

    document = next((item for item in root.iter() if _local_name(item.tag) == "Document"), None)
    if document is None:
        raise KmzParseError("KML does not contain a Document")

    folders: list[str] = []
    placemarks: list[Placemark] = []

    def walk(container: ElementTree.Element, active_folder: str | None = None) -> None:
        for child in container:
            child_type = _local_name(child.tag)
            if child_type == "Folder":
                folder_name = _child_text(child, "name") or "Unnamed folder"
                folders.append(folder_name)
                walk(child, folder_name)
            elif child_type == "Placemark":
                placemarks.append(_parse_placemark(child, active_folder, len(placemarks) + 1))

    walk(document)
    return ParsedKml(
        document_name=_child_text(document, "name"),
        folders=tuple(folders),
        placemarks=tuple(placemarks),
    )
