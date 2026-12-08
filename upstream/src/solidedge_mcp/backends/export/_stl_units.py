"""Infer STL units from mesh extents and the exported solid bounds in metres."""

from __future__ import annotations

import math
import re
import struct
from typing import Any

Box = tuple[tuple[float, float, float], tuple[float, float, float]]

#: File units per metre, for the units Solid Edge can export an STL in.
_UNITS_PER_METRE: dict[str, float] = {
    "mm": 1000.0,
    "cm": 100.0,
    "m": 1.0,
    "inch": 1.0 / 0.0254,
    "ft": 1.0 / 0.3048,
}
#: How far a mesh extent may sit from the solid's, as a fraction of the
#: largest extent. The candidate units differ by a factor of 2.5 or more.
_TOLERANCE = 0.02

_HEADER = 80
_TRIANGLE = struct.Struct("<12fH")
_VERTEX_LINE = re.compile(rb"^(\s*vertex\s+)(\S+)\s+(\S+)\s+(\S+)(\s*)$", re.IGNORECASE)


def _binary_triangle_count(data: bytes) -> int | None:
    """Triangle count if ``data`` is a binary STL, else None."""
    if len(data) < _HEADER + 4:
        return None
    (count,) = struct.unpack_from("<I", data, _HEADER)
    if _HEADER + 4 + count * _TRIANGLE.size != len(data):
        return None
    return int(count)


def _extents(points: Any) -> Box | None:
    low = [float("inf")] * 3
    high = [float("-inf")] * 3
    seen = False
    for x, y, z in points:
        if not all(math.isfinite(value) for value in (x, y, z)):
            return None
        seen = True
        for axis, value in enumerate((x, y, z)):
            low[axis] = min(low[axis], value)
            high[axis] = max(high[axis], value)
    if not seen:
        return None
    return (low[0], low[1], low[2]), (high[0], high[1], high[2])


def _binary_points(data: bytes) -> Any:
    for record in _TRIANGLE.iter_unpack(data[_HEADER + 4 :]):
        yield record[3:6]
        yield record[6:9]
        yield record[9:12]


def _ascii_points(data: bytes) -> Any:
    for line in data.splitlines():
        match = _VERTEX_LINE.match(line)
        if match:
            yield float(match.group(2)), float(match.group(3)), float(match.group(4))


def stl_extents(path: str) -> Box | None:
    """Bounding box of the mesh in ``path``, in the file's own unit."""
    with open(path, "rb") as handle:
        data = handle.read()
    if _binary_triangle_count(data) is not None:
        return _extents(_binary_points(data))
    return _extents(_ascii_points(data))


def detect_unit(mesh: Box, solid_metres: Box) -> str | None:
    """The unit ``mesh`` is in, given the same solid's box in metres, or None."""
    mesh_size = [mesh[1][axis] - mesh[0][axis] for axis in range(3)]
    solid_size = [solid_metres[1][axis] - solid_metres[0][axis] for axis in range(3)]
    largest = max(solid_size)
    if largest <= 0 or any(
        not math.isfinite(size) or size < 0 for size in (*mesh_size, *solid_size)
    ):
        return None
    for unit, per_metre in _UNITS_PER_METRE.items():
        allowed = _TOLERANCE * largest * per_metre
        if all(abs(mesh_size[axis] - solid_size[axis] * per_metre) <= allowed for axis in range(3)):
            return unit
    return None


def verify_stl_units(path: str, solid_metres: Box | None) -> dict[str, Any]:
    """Report the inferred file unit while preserving the original export."""
    if solid_metres is None:
        return {
            "units": "unverified",
            "units_warning": (
                "No solid body to compare the mesh with, so the file's unit was not "
                "checked: Solid Edge writes STL in the unit of its STL export options."
            ),
        }
    try:
        mesh = stl_extents(path)
    except (OSError, ValueError, struct.error) as exc:
        return {"units": "unverified", "units_warning": f"The STL could not be read back: {exc}"}
    unit = detect_unit(mesh, solid_metres) if mesh is not None else None
    if unit is None:
        return {
            "units": "unverified",
            "units_warning": (
                "The mesh matches the solid's size in no known unit, so it was left as written."
            ),
        }
    return {"units": unit}
