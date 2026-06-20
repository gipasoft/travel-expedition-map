from __future__ import annotations

from dataclasses import dataclass
from math import cos, log, radians, sin, sqrt

from .models import Coordinate


_A = 6378137.0
_E2 = 0.00669438002290
_E = sqrt(_E2)
_LAT_1 = radians(29.5)
_LAT_2 = radians(45.5)
_LAT_0 = radians(23.0)
_LON_0 = radians(-96.0)


@dataclass(frozen=True)
class ProjectedCoordinate:
    x: float
    y: float
    source: Coordinate


def _m(latitude: float) -> float:
    return cos(latitude) / sqrt(1 - _E2 * sin(latitude) ** 2)


def _q(latitude: float) -> float:
    sine = sin(latitude)
    return (1 - _E2) * (
        sine / (1 - _E2 * sine**2)
        - (1 / (2 * _E)) * log((1 - _E * sine) / (1 + _E * sine))
    )


_M1 = _m(_LAT_1)
_M2 = _m(_LAT_2)
_Q1 = _q(_LAT_1)
_Q2 = _q(_LAT_2)
_Q0 = _q(_LAT_0)
_N = (_M1**2 - _M2**2) / (_Q2 - _Q1)
_C = _M1**2 + _N * _Q1
_RHO_0 = _A * sqrt(_C - _N * _Q0) / _N


def project_coordinate(coordinate: Coordinate) -> ProjectedCoordinate:
    latitude = radians(coordinate.latitude)
    longitude = radians(coordinate.longitude)
    rho = _A * sqrt(_C - _N * _q(latitude)) / _N
    theta = _N * (longitude - _LON_0)
    return ProjectedCoordinate(
        x=rho * sin(theta),
        y=_RHO_0 - rho * cos(theta),
        source=coordinate,
    )


def project_parts(
    parts: tuple[tuple[Coordinate, ...], ...],
) -> tuple[tuple[ProjectedCoordinate, ...], ...]:
    return tuple(tuple(project_coordinate(coordinate) for coordinate in part) for part in parts)
