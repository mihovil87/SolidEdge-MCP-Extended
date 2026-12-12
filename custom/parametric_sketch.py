"""Native Ordered rectangle profiles for the additive Solid Edge server."""
import math
import re
from typing import Literal

from pywintypes import com_error
from win32com.client import gencache
from solidedge_mcp.backends.constants import ProfileValidationConstants as Validation
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.managers import doc_manager, query_manager, sketch_manager

from extension import identity, live, writable

END_FLAGS = Validation.igProfileClosed | Validation.igProfileSingle | Validation.igProfileNoSelfIntersect
PLANES = {"XY": 2, "YZ": 0, "XZ": 1}
RELATION_TYPES = {
    768508992: "keypoint coincidence",
    -280074960: "horizontal",
    -83892864: "vertical",
    -902087584: "fix",
}


def items(collection):
    return [collection.Item(index) for index in range(1, collection.Count + 1)]


def plane_index(doc, plane):
    if isinstance(plane, int):
        if 1 <= plane <= doc.RefPlanes.Count:
            return plane
        raise ValueError("Reference plane index is outside the document's RefPlanes collection")
    axis = PLANES[plane]
    zero = (0.0, 0.0, 0.0)
    for index, item in enumerate(items(doc.RefPlanes), 1):
        ref = gencache.EnsureDispatch(item)
        if abs(abs(ref.GetNormal(zero)[axis]) - 1) < 1e-8 and abs(ref.GetRootPoint(zero)[axis]) < 1e-8:
            return index
    raise ValueError(f"No origin reference plane matches {plane}")


def build_rectangle(profile, variables, width, height, names):
    x, y = width / 2, height / 2
    corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
    lines = [profile.Lines2d.AddBy2Points(*a, *b)
             for a, b in zip(corners, corners[1:] + corners[:1])]
    relations = profile.Relations2d
    for first, second in zip(lines, lines[1:] + lines[:1]):
        relations.AddKeypoint(first, 1, second, 0)
    for line in lines[::2]:
        relations.AddHorizontal(line)
    for line in lines[1::2]:
        relations.AddVertical(line)

    diagonal = profile.Lines2d.AddBy2Points(*corners[0], *corners[2])
    origin = profile.Points2d.Add(0.0, 0.0)
    profile.ToggleConstruction(diagonal)
    profile.ToggleConstruction(origin)
    relations.AddFix(origin)
    relations.AddKeypoint(diagonal, 0, lines[0], 0)
    relations.AddKeypoint(diagonal, 1, lines[2], 0)
    relations.AddKeypoint(diagonal, 2, origin, 0)

    for name, line, size in zip(names, lines, (width, height)):
        dimension = profile.Dimensions.AddLength(line)
        if not dimension.Constraint:
            dimension.Constraint = True
        variables.PutName(dimension, name)
        if (not dimension.Constraint or variables.GetDisplayName(dimension) != name
                or not math.isclose(dimension.Value, size, rel_tol=1e-8)):
            raise RuntimeError(f"Driving dimension {name} did not verify")
    return profile.End(END_FLAGS)


def se_create_parametric_rectangle(
    target_token: str, width: float, height: float,
    width_variable: str, height_variable: str,
    plane: Literal["XY", "YZ", "XZ"] | int = "XY",
) -> dict:
    """Create and queue a centred Ordered rectangle. Sizes are metres. Plane is XY/YZ/XZ or a 1-based reference plane index."""
    doc = writable(target_token)
    if any(not math.isfinite(value) or value <= 0 for value in (width, height)):
        raise ValueError("Width and height must be positive finite lengths")
    names = (width_variable, height_variable)
    if (any(not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) for name in names)
            or width_variable.casefold() == height_variable.casefold()):
        raise ValueError("Supply two distinct variable identifiers")

    index = plane_index(doc, plane)
    variables = doc.Variables
    if any(query_manager._find_variable(variables, name) is not None for name in names):
        raise ValueError("A requested variable already exists")
    manager_doc = doc_manager.get_active_document()
    if identity(manager_doc) != identity(doc):
        raise ValueError("Tyler's sketch manager and the live target disagree")

    count = doc.ProfileSets.Count
    fields = ("active_sketch", "active_profile", "active_plane_index", "active_refaxis")
    previous = {field: getattr(sketch_manager, field) for field in fields}
    code = None
    created_set = None
    try:
        writable(target_token)
        result = sketch_manager.create_sketch_on_plane_index(index)
        if "error" in result:
            raise RuntimeError(result["error"])
        created_set = sketch_manager.active_sketch
        profile = sketch_manager.active_profile
        code = build_rectangle(profile, variables, width, height, names)
        if code != 0:
            raise RuntimeError(f"Profile validation failed with code {code}")
        writable(target_token)
        sketch_manager.accumulated_profiles.append(profile)
        return dict(status="created", validation_code=code, plane_index=index,
                    profile_set_index=count + 1, sketch_id=result["sketch_id"],
                    width_variable=width_variable, height_variable=height_variable)
    except Exception as exc:
        result = error_result(exc)
        result["validation_code"] = code
        try:
            if (created_set is not None and doc.ProfileSets.Count == count + 1
                    and identity(doc.ProfileSets.Item(count + 1)) == identity(created_set)):
                created_set.Delete()
            result["profile_set_rolled_back"] = doc.ProfileSets.Count == count
        except Exception as cleanup:
            result["cleanup_error"] = error_result(cleanup)
        finally:
            for field, value in previous.items():
                setattr(sketch_manager, field, value)
        return result


def inspect_profile(profile_set_index, protrusion_index, model_index):
    doc = live()
    if doc.Type != 1:
        raise ValueError("An active part document is required")
    if min(profile_set_index, protrusion_index, model_index) < 0 or model_index == 0:
        raise ValueError("Selection indices must be positive, or zero to omit a selector")
    if profile_set_index and protrusion_index:
        raise ValueError("Select a profile set or an Ordered protrusion")
    if protrusion_index:
        profile = doc.Models.Item(model_index).ExtrudedProtrusions.Item(protrusion_index).Profile
    elif profile_set_index:
        profile = doc.ProfileSets.Item(profile_set_index).Profiles.Item(1)
    else:
        if identity(doc_manager.get_active_document()) != identity(doc):
            raise ValueError("The live document and sketch manager disagree")
        profile = sketch_manager.active_profile
    if profile is None:
        raise ValueError("No matching profile in the live part")
    return doc, gencache.EnsureDispatch(profile)


def se_get_sketch_geometry(profile_set_index: int = 0, protrusion_index: int = 0,
                           model_index: int = 1) -> dict:
    """Inspect lines, points and circles in local sketch metres. Select the active profile, a 1-based profile set, or a 1-based protrusion."""
    _, profile = inspect_profile(profile_set_index, protrusion_index, model_index)
    return read_profile_geometry(profile, include_circles=True)


def read_profile_geometry(profile, *, include_circles=False):
    lines = []
    for index, obj in enumerate(items(profile.Lines2d), 1):
        line = gencache.EnsureDispatch(obj)
        lines.append(dict(index=index, start=list(line.GetStartPoint()), end=list(line.GetEndPoint()),
                          construction=bool(profile.IsConstructionElement(line))))
    points = []
    for index, obj in enumerate(items(profile.Points2d), 1):
        point = gencache.EnsureDispatch(obj)
        points.append(dict(index=index, coordinates=list(point.GetPoint()),
                           construction=bool(profile.IsConstructionElement(point))))
    result = dict(units="m", coordinate_system="sketch", lines=lines, points=points)
    if include_circles:
        result["circles"] = []
        for index, obj in enumerate(items(profile.Circles2d), 1):
            circle = gencache.EnsureDispatch(obj)
            result["circles"].append(dict(index=index, center=list(circle.GetCenterPoint()),
                                          radius=circle.Radius,
                                          construction=bool(profile.IsConstructionElement(circle))))
    return result


def related_objects(relation):
    count = relation.GetRelatedObjectCount()
    try:
        objects = [relation.GetRelatedObject(i) for i in range(1, count + 1)]
        if all(entity is not None for entity, _ in objects):
            return objects
    except com_error as exc:
        # Some interfaces use zero-based participant indices.
        if exc.hresult not in (-2147352565, -2147024809, -2147352567, -2147467259):
            raise
    return [relation.GetRelatedObject(i) for i in range(count)]


def se_get_sketch_constraints(profile_set_index: int = 0, protrusion_index: int = 0,
                              model_index: int = 1) -> dict:
    """Read native geometric relations and driving dimensions of the selected profile."""
    doc, profile = inspect_profile(profile_set_index, protrusion_index, model_index)
    return read_profile_constraints(doc, profile, include_circles=True)


def read_profile_constraints(doc, profile, *, include_circles=False):
    collections = [("line", profile.Lines2d), ("point", profile.Points2d)]
    if include_circles:
        collections.append(("circle", profile.Circles2d))
    elements = [(identity(obj), kind, index)
                for kind, collection in collections
                for index, obj in enumerate(items(collection), 1)]
    relations = []
    for obj in items(profile.Relations2d):
        relation = gencache.EnsureDispatch(obj)
        code = int(relation.Type)
        related = []
        for entity, keypoint in related_objects(relation):
            key = identity(entity)
            match = next(((kind, index) for candidate, kind, index in elements
                          if key == candidate), ("other", None))
            related.append(dict(element=match[0], index=match[1], keypoint=keypoint))
        relations.append(dict(type=RELATION_TYPES.get(code, "other"), type_code=code, related=related))

    dimensions = []
    for dim in items(profile.Dimensions):
        dimensions.append(dict(name=doc.Variables.GetDisplayName(dim), driving=bool(dim.Constraint),
                               value_m=dim.Value, type_code=int(dim.DimensionType)))
    return dict(relations=relations, dimensions=dimensions, degrees_of_freedom=None,
                degrees_of_freedom_status="No numerical solver DOF exposed by the profile interface")
