"""Guarded native construction geometry and positional relations."""

import math
from typing import Literal

from pydantic import BaseModel
from win32com.client import gencache

from extension import identity
from native_sketch import added_item, collection_snapshot, live_target, owned_profile
from parametric_sketch import items, read_profile_geometry, related_objects
from profile_selection import Index, collection_item
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.managers import sketch_manager

_FIX = -902087584
_COINCIDENCE = 768508992
_TOLERANCE = 1e-8


class Keypoint(BaseModel):
    kind: Literal["line", "point"]
    index: Index
    keypoint: Literal[0, 1, 2]


def _coordinates(value):
    if len(value) != 2 or not all(math.isfinite(x) for x in value):
        raise ValueError("Expected finite local XY coordinates in metres")
    return tuple(value)


def _near(first, second):
    return math.dist(_coordinates(first), _coordinates(second)) <= _TOLERANCE


def _line_ends(obj):
    return obj.GetStartPoint(), obj.GetEndPoint()


def _keypoint(profile, pointer):
    if pointer.kind == "point":
        if pointer.keypoint != 0:
            raise ValueError("A Point2d has keypoint 0 only")
        obj = collection_item(profile.Points2d, pointer.index, "Point")
        return obj, gencache.EnsureDispatch(obj).GetPoint()
    obj = collection_item(profile.Lines2d, pointer.index, "Line")
    a, b = _line_ends(gencache.EnsureDispatch(obj))
    point = tuple((x + y) / 2 for x, y in zip(a, b)) if pointer.keypoint == 2 else (a, b)[pointer.keypoint]
    return obj, point


def _participant_keys(relation):
    return [(identity(obj), keypoint) for obj, keypoint in related_objects(gencache.EnsureDispatch(relation))]


def _verify_fix(relations, point_key):
    return any(relation.Type == _FIX and [key for key, _ in _participant_keys(relation)] == [point_key]
               for relation in relations)


def _same_participants(first, second):
    return len(first) == len(second) and all(first.count(entry) == second.count(entry) for entry in first)


def _unchanged_geometry(before, after):
    for kind, fields in (("lines", ("start", "end")), ("points", ("coordinates",))):
        if len(after[kind]) < len(before[kind]):
            return False
        for old, new in zip(before[kind], after[kind]):
            if old["construction"] != new["construction"] or any(
                    not _near(old[field], new[field]) for field in fields):
                return False
    return True


def se_sketch_position(
    action: Literal["add_construction_line", "add_fixed_origin", "coincide"],
    target_token: str,
    sketch_index: Index,
    profile_index: Index,
    expected_sketch_name: str,
    expected_profile_name: str | None = None,
    start: tuple[float, float] | None = None,
    end: tuple[float, float] | None = None,
    first: Keypoint | None = None,
    second: Keypoint | None = None,
) -> dict:
    """Create native positioning geometry in the retained Ordered Sketch profile.

    Start/end use local metres. The fixed datum is a construction point at
    (0, 0). Coincidence uses one-based element indices and native keypoints
    (line start/end/midpoint: 0/1/2, point: 0). Points must already coincide.
    A partial native write is reported without retry or cleanup.
    """
    stage = "preflight"
    evidence = {}
    try:
        selectors = (sketch_index, profile_index, expected_sketch_name, expected_profile_name)
        doc = live_target(target_token)
        _, native = owned_profile(doc, *selectors)
        active = sketch_manager.active_profile
        if active is None or identity(active) != identity(native):
            raise ValueError("Select the explicit native Sketch profile before positioning")
        doc_key, profile_key = identity(doc), identity(native)
        profile = gencache.EnsureDispatch(native)

        def recheck():
            fresh = live_target(target_token)
            _, current = owned_profile(fresh, *selectors)
            retained = sketch_manager.active_profile
            if (identity(fresh) != doc_key or identity(current) != profile_key
                    or retained is None or identity(retained) != profile_key):
                raise ValueError("The live Sketch identity changed")

        if action == "add_construction_line":
            if start is None or end is None or first is not None or second is not None:
                raise ValueError("Construction line takes only start and end")
            start, end = _coordinates(start), _coordinates(end)
            if _near(start, end):
                raise ValueError("Construction line length is too small")
            if any((_near(start, a) and _near(end, b)) or (_near(start, b) and _near(end, a))
                   for a, b in (_line_ends(gencache.EnsureDispatch(line)) for line in items(profile.Lines2d))):
                raise ValueError("A line with these endpoints already exists")
        elif action == "add_fixed_origin":
            if any(value is not None for value in (start, end, first, second)):
                raise ValueError("The fixed origin needs no coordinates or keypoint arguments")
            if any(_near((0, 0), gencache.EnsureDispatch(p).GetPoint()) for p in items(profile.Points2d)):
                raise ValueError("A point already exists at the native sketch origin")
            if any(relation.Type == _FIX for relation in items(profile.Relations2d)):
                raise ValueError("A native fix relation already exists in this profile")
        elif action == "coincide":
            if first is None or second is None or start is not None or end is not None:
                raise ValueError("Coincidence requires two explicit keypoint selectors")
            obj1, xy1 = _keypoint(profile, first)
            obj2, xy2 = _keypoint(profile, second)
            key1, key2 = identity(obj1), identity(obj2)
            if key1 == key2 or not _near(xy1, xy2):
                raise ValueError("Choose distinct elements whose selected keypoints already coincide")
            participants = [(key1, first.keypoint), (key2, second.keypoint)]
            if any(relation.Type == _COINCIDENCE and _same_participants(_participant_keys(relation), participants)
                   for relation in items(profile.Relations2d)):
                raise ValueError("The native coincidence already exists")
        else:
            raise ValueError("Unsupported native positioning action")

        original_geometry = read_profile_geometry(profile)
        original_relations = collection_snapshot(profile.Relations2d)
        original_dimensions = collection_snapshot(profile.Dimensions)
        initial = (profile.Lines2d.Count, profile.Points2d.Count,
                   profile.Relations2d.Count, profile.Dimensions.Count)
        recheck()
        if action == "add_construction_line":
            collection = profile.Lines2d
            previous = collection_snapshot(collection)
            stage = "add_line"
            line = collection.AddBy2Points(*start, *end)
            index, present = added_item(collection, previous, "Lines2d.AddBy2Points")
            evidence["line_index"] = index
            if identity(line) != identity(present):
                raise ValueError("The added native line identity could not be verified")
            recheck()
            stage = "flag_construction"
            profile.ToggleConstruction(line)
            a, b = _line_ends(gencache.EnsureDispatch(line))
            if profile.IsConstructionElement(line) is not True or not _near(start, a) or not _near(end, b):
                raise ValueError("Native construction line readback did not verify")
            expected = (initial[0] + 1, *initial[1:])
        elif action == "add_fixed_origin":
            points = profile.Points2d
            previous = collection_snapshot(points)
            stage = "add_origin"
            point = points.Add(0.0, 0.0)
            index, present = added_item(points, previous, "Points2d.Add")
            evidence["point_index"] = index
            key = identity(point)
            if key != identity(present):
                raise ValueError("The native origin point identity could not be verified")
            recheck()
            stage = "flag_construction"
            profile.ToggleConstruction(point)
            if profile.IsConstructionElement(point) is not True:
                raise ValueError("Origin construction flag could not be verified")
            recheck()
            relations = profile.Relations2d
            previous = collection_snapshot(relations)
            stage = "fix_origin"
            relations.AddFix(point)
            index, relation = added_item(relations, previous, "Relations2d.AddFix")
            evidence["relation_index"] = index
            if (not _verify_fix([relation], key) or profile.IsConstructionElement(point) is not True
                    or not _near(gencache.EnsureDispatch(point).GetPoint(), (0, 0))):
                raise ValueError("Native fixed origin could not be verified")
            expected = (initial[0], initial[1] + 1, initial[2] + 1, initial[3])
        else:
            relations = profile.Relations2d
            previous = collection_snapshot(relations)
            stage = "add_coincidence"
            relations.AddKeypoint(obj1, first.keypoint, obj2, second.keypoint)
            index, relation = added_item(relations, previous, "Relations2d.AddKeypoint")
            evidence["relation_index"] = index
            if relation.Type != _COINCIDENCE or not _same_participants(_participant_keys(relation), participants):
                raise ValueError("Native coincidence objects or keypoints could not be verified")
            expected = (initial[0], initial[1], initial[2] + 1, initial[3])

        stage = "verify"
        recheck()
        counts = (profile.Lines2d.Count, profile.Points2d.Count,
                  profile.Relations2d.Count, profile.Dimensions.Count)
        current_relations = collection_snapshot(profile.Relations2d)
        current_dimensions = collection_snapshot(profile.Dimensions)
        if (counts != expected or not _unchanged_geometry(original_geometry, read_profile_geometry(profile))
                or any(current_relations.count(key) != 1 for key in original_relations)
                or current_dimensions != original_dimensions):
            raise ValueError("Native positioning changed existing geometry or inventory unexpectedly")
        return {"status": "created", "action": action, **evidence,
                "line_count": counts[0], "point_count": counts[1],
                "relation_count": counts[2], "dimension_count": counts[3]}
    except Exception as exc:
        partial = stage != "preflight"
        return error_result(exc, status="partial" if partial else "rejected", stage=stage,
                            may_have_modified=partial, **evidence)
