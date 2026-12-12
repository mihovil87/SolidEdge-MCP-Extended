"""One read-only SE2021 Part traversal. No connection, activation or selection changes.

All native objects stay on the calling thread and expire with the call. The adapter
accepts typed automation results only. Native return shapes and sense conventions
still require supervised live qualification.
"""

import math

from geometry_selection import Cylinder, Entity, Plane, _angle, _criteria, resolve
from solidedge_mcp.backends.constants import FaceQueryConstants
from solidedge_mcp.backends.constants import GNTTypePropertyConstants as G
from solidedge_mcp.backends.query._base import MAX_PAGE_LIMIT, bool_array, r8_array

ALL = FaceQueryConstants.igQueryAll


class Unsupported(Exception):
    """Missing, contradictory or unqualified measurement."""


class Stale(Exception):
    """Target or state changed."""


def _require(condition, reason):
    if not condition:
        raise Unsupported(reason)


def _array(value, n):
    _require(isinstance(value, (tuple, list)) and len(value) == n, "array_shape")
    return tuple(value)


def _number(value):
    _require(type(value) in (float, int) and math.isfinite(value), "nonfinite_or_missing")
    return value


def _vector(value, n=3):
    return tuple(_number(x) for x in _array(value, n))


def _boolean(value):
    _require(type(value) is bool, "boolean_shape")
    return value


def _normal(face, normal):
    # A trimmed planar face can have a hole at the middle of its UV range.
    lo, hi = _array(face.GetParamRange(r8_array(2), r8_array(2)), 2)
    u, v = _vector(lo, 2)
    x, y = _vector(hi, 2)
    _require(u < x and v < y, "parameter_range")
    samples = [
        (u + a * (x - u), v + b * (y - v))
        # Include the four axial locations. A central bore and four corner
        # bores can trim all five original candidates from the same face.
        for a, b in (
            (0.5, 0.5),
            (0.25, 0.25), (0.25, 0.75), (0.75, 0.25), (0.75, 0.75),
            (0.25, 0.5), (0.75, 0.5), (0.5, 0.25), (0.5, 0.75),
        )
    ]
    params = _vector([p for pair in samples for p in pair], 2 * len(samples))
    echoed, mask = _array(
        face.GetParamOnFace(len(samples), list(params), bool_array(len(samples))), 2
    )
    _require(_vector(echoed, len(params)) == params, "changed_parameters")
    valid = [_boolean(flag) for flag in _array(mask, len(samples))]
    _require(any(valid), "no_verified_sample")
    uv = samples[valid.index(True)]
    echoed, measured = _array(face.GetNormal(1, list(uv), r8_array(3)), 2)
    _require(_vector(echoed, 2) == uv, "changed_normal_sample")
    measured = _vector(measured)
    expected = tuple(-p for p in normal) if _boolean(face.IsParamReversed) else normal
    # Consistency gate only. Never change the caller's angular tolerance.
    _require(_angle(expected, measured, oriented=True) <= 1e-8, "face_sense")
    return measured


def _face(face):
    geom = face.Geometry
    kind = geom.Type
    if kind == G.igPlane:
        point, normal = _array(geom.GetPlaneData(r8_array(3), r8_array(3)), 2)
        return dict(kind="plane", point=_vector(point), normal=_normal(face, _vector(normal))), (
            "GetPlaneData/IsParamReversed/GetParamOnFace/GetNormal"
        )
    if kind == G.igCylinder:
        point, axis, radius = _array(geom.GetCylinderData(r8_array(3), r8_array(3)), 3)
        return dict(
            kind="cylinder", point=_vector(point), axis=_vector(axis), radius=_number(radius)
        ), "GetCylinderData"
    raise Unsupported("surface_type")


def _edge(edge):
    geom = edge.Geometry
    kind = geom.Type
    _require(kind in (G.igLine, G.igCircle), "curve_type")
    closed = _boolean(edge.IsClosed)
    _require(not closed or kind == G.igCircle, "trim_or_closure")
    low, high = _vector(edge.GetParamExtents(), 2)
    _require(low < high, "parameter_extents")
    length = edge.GetLengthAtParam(low, high)
    if isinstance(length, (list, tuple)):
        (length,) = _array(length, 1)
    _require(_number(length) > 0, "edge_length")
    if not closed:
        ends = [
            _vector(vertex.GetPointData(r8_array(3)))
            for vertex in (edge.StartVertex, edge.EndVertex)
        ]
    if kind == G.igLine:
        return dict(kind="line", endpoints=ends, length=length), (
            "Vertex.GetPointData/GetParamExtents/GetLengthAtParam"
        )
    center, axis, radius = _array(geom.GetCircleData(r8_array(3), r8_array(3)), 3)
    if not closed:
        return dict(
            kind="arc",
            center=_vector(center),
            axis=_vector(axis),
            radius=_number(radius),
            endpoints=ends,
            length=length,
        ), "GetCircleData/IsClosed/Vertex.GetPointData/GetLengthAtParam"
    _require(math.isclose(length, math.tau * _number(radius), rel_tol=1e-10), "circumference")
    return dict(kind="circle", center=_vector(center), axis=_vector(axis), radius=radius), (
        "GetCircleData/IsClosed/GetParamExtents/GetLengthAtParam"
    )


def _key(obj, identity):
    _require(obj is not None, "missing_object")
    key = identity(obj)
    _require(key is not None, "missing_identity")
    return key


def _scope(token, context, identity):
    issued, owner, doc = context()
    if issued != token or owner is None or doc is None or _key(doc, identity) != owner:
        raise Stale
    if doc.Type != 1 or doc.ModelingMode != 2:
        raise Stale
    models = doc.Models
    if models.Count != 1:
        raise Stale
    body = models.Item(1).Body
    if body.Valid is not True or body.IsSolid is not True:
        raise Stale
    counter = body.UpdatesCounter
    _require(type(counter) is int, "update_counter")
    return body, (owner, _key(body, identity), counter, _boolean(doc.Dirty))


def _items(collection):
    count = collection.Count
    _require(type(count) is int and 0 <= count <= MAX_PAGE_LIMIT, "inventory_size")
    items = [collection.Item(i + 1) for i in range(count)]
    if collection.Count != count:
        raise Stale
    return items


def _inventory(items, identity):
    # COM IUnknown proxies support equality but need not be hashable.
    keys = []
    for item in items:
        key = _key(item, identity)
        _require(key not in keys, "duplicate_inventory_identity")
        keys.append(key)
    return keys


def _paths(body, domain, identity):
    faces = _items(body.Faces(ALL))
    _require(faces, "empty_body")
    _inventory(faces, identity)
    if domain == "face":
        return faces, [[[i]] for i in range(len(faces))]
    edges = _items(body.Edges(ALL))
    keys = _inventory(edges, identity)
    paths = [[] for _ in edges]
    for i, face in enumerate(faces):
        for j, ref in enumerate(_items(face.Edges)):
            key = _key(ref, identity)
            try:
                index = keys.index(key)
            except ValueError as exc:
                raise Unsupported("foreign_edge") from exc
            paths[index].append([i, j])
    _require(all(paths), "unmapped_body_edge")
    return edges, paths


def read_selection(request, context, identity):
    """context returns the existing (token, IUnknown, active document) on each call."""
    try:
        req, spec, _, _ = _criteria(request)
    except (ValueError, ArithmeticError):
        return dict(status="invalid_request", matches=[])
    domain = "face" if isinstance(spec, Plane | Cylinder) else "edge"
    stage = "scope"
    try:
        body, before = _scope(req.target_token, context, identity)
        stage = "inventory"
        objects, paths = _paths(body, domain, identity)
        entities = []
        for item, refs in zip(objects, paths, strict=True):
            stage = f"{domain}:{refs[0]}"
            shape, method = (_face if domain == "face" else _edge)(item)
            entities.append(Entity(paths=refs, geometry=shape, method=method))
        stage = "recheck"
        _, after = _scope(req.target_token, context, identity)
        if before != after:
            raise Stale
        snapshot = dict(
            target_token=req.target_token,
            body_index=0,
            body_count=1,
            ordered_solid=True,
            frame="part",
            domain=domain,
            expected_count=len(objects),
            entities=entities,
            coverage="complete",
        )
        return resolve(req.model_dump(), snapshot)
    except Stale:
        return dict(status="stale_target", matches=[], stage=stage)
    except Unsupported as exc:
        return dict(status="unsupported_readback", matches=[], stage=stage, reason=str(exc))
    except (AttributeError, TypeError, ArithmeticError, ValueError):
        return dict(status="unsupported_readback", matches=[], stage=stage)
    except Exception as exc:
        return dict(
            status="native_failure", matches=[], stage=stage, hresult=getattr(exc, "hresult", None)
        )


def read_active_selection(request):
    """Use only the already attached extension worker and its existing identity."""
    import extension

    def context():
        token, owner = extension._token, extension._target
        if owner is None or token != request.get("target_token"):
            raise Stale
        doc = extension.live()
        if extension._token != token or extension._target != owner:
            raise Stale
        return token, owner, doc

    return read_selection(request, context, extension.identity)
