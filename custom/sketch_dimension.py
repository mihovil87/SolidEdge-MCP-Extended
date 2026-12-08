"""Native dimensions on an existing Ordered Part profile."""

import math
import re
from typing import Literal

from pywintypes import com_error
from win32com.client import gencache

from extension import identity, writable
from parametric_sketch import items
from profile_selection import Index, collection_item
from solidedge_mcp.backends.constants import VariableNameBy, seVariableTypeConstants
from solidedge_mcp.backends.errors import error_result, raw_com_hresult
from solidedge_mcp.backends.value_units import dimension_units, units_of
from solidedge_mcp.managers import doc_manager, sketch_manager


# SE2021 fwksupp.tlb, DimTypeConstants and DimStatusConstants.
_LENGTH_TYPES = {1, 12}
_DIMENSION_STATUS = {
    1: "detached", 2: "error", 3: "driving", 4: "driven",
    5: "one_end_detached", 6: "non_drivable_pmi",
}
_BAD_INDEX = {0x8002000B, 0x80070057}
_VARIABLE_TYPES = (
    seVariableTypeConstants.seVariableType_UserDefined,
    seVariableTypeConstants.seVariableType_Dimension,
    seVariableTypeConstants.seVariableType_Simulation,
    seVariableTypeConstants.seVariableType_Text,
)


def _profile(doc, set_index, profile_index):
    if doc.Type != 1 or doc.ModelingMode != 2:
        raise ValueError("An active Ordered Part is required")
    profile_set = collection_item(doc.ProfileSets, set_index, "Profile set")
    return collection_item(profile_set.Profiles, profile_index, "Profile")


def _write_target(token, set_index, profile_index, resolve_profile):
    doc = writable(token)
    if identity(doc_manager.get_active_document(allow_cached=False)) != identity(doc):
        raise ValueError("The live document and sketch manager disagree")
    profile = resolve_profile(doc, set_index, profile_index)
    active = sketch_manager.active_profile
    if active is None or identity(active) != identity(profile):
        raise ValueError("The selected profile is not the retained active profile")
    return doc, profile


def _related_keys(dim):
    """Get related graphic object identities, with a read-only index fallback."""
    count = dim.GetRelatedCount()
    if type(count) is not int or count < 0:
        raise ValueError("Invalid native dimension attachment count")
    try:
        objects = [dim.GetRelated(index)[0] for index in range(1, count + 1)]
    except com_error as exc:
        if raw_com_hresult(exc) not in _BAD_INDEX:
            raise
        objects = [dim.GetRelated(index)[0] for index in range(count)]
    else:
        # A binding can return a null object for the out-of-range last index.
        if any(obj is None for obj in objects):
            objects = [dim.GetRelated(index)[0] for index in range(count)]
    if any(obj is None for obj in objects):
        raise ValueError("Native dimension attachment could not be resolved")
    return [identity(obj) for obj in objects]


def _inventory(dimensions):
    # PyIUnknown supports native identity comparison but is not hashable.
    entries = []
    keys = []
    for dim in items(dimensions):
        key = identity(dim)
        if key in keys:
            raise ValueError("Native dimension collection contains ambiguous identities")
        keys.append(key)
        entries.append((key, gencache.EnsureDispatch(dim)))
    return entries


def _variable(dim, variables):
    name = variables.GetDisplayName(dim)
    if not isinstance(name, str) or not name:
        raise ValueError("Native dimension has no resolvable variable display name")
    variable = variables.Item(name)
    if variable is None or identity(variable) != identity(dim):
        raise ValueError("Variable lookup does not resolve to the native dimension")
    return {"name": name, "formula": variable.Formula, "value": _finite(variable.Value),
            **units_of(variable)}


def _finite(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Native dimension measurement is unavailable")
    return value


def _dimension_key(dim):
    key = dim.Key
    if callable(key):
        key = key()
    if not isinstance(key, str) or not key:
        raise ValueError("Native dimension key is unavailable")
    return key


def _describe(dim, index, variables, lines):
    out = {"index": index, "key": None, "dimension_type": None, "value": None,
           "constraint": None, "driving": None, "status_code": None,
           "dimension_status": None, "line_indices": None, "variable": None}
    readers = (
        ("key", lambda: _dimension_key(dim)),
        ("dimension_type", lambda: dim.DimensionType),
        ("value", lambda: _finite(dim.Value)),
        ("constraint", lambda: dim.Constraint),
        ("status_code", lambda: dim.StatusOfDimension),
        ("line_indices", lambda: _line_indices(dim, lines)),
        ("variable", lambda: _variable(dim, variables)),
    )
    errors = {}
    for field, read in readers:
        try:
            out[field] = read()
        except Exception as exc:
            errors[field] = error_result(exc)
    out.update(dimension_units(dim))
    out["dimension_status"] = _DIMENSION_STATUS.get(out["status_code"])
    if out["constraint"] is True and out["status_code"] == 3:
        out["driving"] = True
    elif out["constraint"] is False or out["status_code"] in (4, 6):
        out["driving"] = False
    if errors:
        out["readback_errors"] = errors
    return out


def _line_indices(dim, lines):
    related = _related_keys(dim)
    return [index for index, key in enumerate(lines, 1) if key in related]


def _check_name(variables, name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
        raise ValueError("Use a variable identifier starting with a letter or underscore")
    for kind in _VARIABLE_TYPES:
        matches = variables.Query(name, VariableNameBy.seVariableNameByBoth, kind, True)
        if matches is None:
            raise ValueError("Cannot verify that the variable name is available")
        if matches.Count:
            raise ValueError(f"Variable name {name!r} is already in use")


def sketch_dimension(
    action: Literal["inspect", "add_length"],
    profile_set_index: Index,
    profile_index: Index = 1,
    line_index: Index | None = None,
    target_token: str | None = None,
    variable_name: str | None = None,
) -> dict:
    """Inspect native dimensions or add a driving length on a retained Ordered Part profile.

    All native collection indices are one-based. add_length requires the live
    document token and the index of a nonconstruction line. The line's current
    length in metres is preserved; use manage_variable for subsequent changes.
    inspect accepts an explicit profile even when no active profile is retained.
    """
    return run_dimension_action(action, profile_set_index, profile_index, line_index,
                                target_token, variable_name, _profile)


def run_dimension_action(action, set_index, profile_index, line_index,
                         target_token, variable_name, resolve_profile):
    """Share the native dimension checks across explicit profile owners."""
    stage = "preflight"
    dimension = None
    created = False
    try:
        if action == "inspect":
            if line_index is not None or target_token is not None or variable_name is not None:
                raise ValueError("Inspect takes only the profile set and profile indices")
            doc = doc_manager.get_active_document(allow_cached=False)
            profile = resolve_profile(doc, set_index, profile_index)
        elif action == "add_length":
            doc, profile = _write_target(target_token, set_index, profile_index, resolve_profile)
        else:
            raise ValueError("Unsupported sketch dimension action")
        variables = doc.Variables
        dimensions = gencache.EnsureDispatch(profile.Dimensions)
        lines = [identity(line) for line in items(profile.Lines2d)]
        before = _inventory(dimensions)
        if action == "inspect":
            result = [_describe(dim, i, variables, lines) for i, (_, dim) in enumerate(before, 1)]
            return {"status": "inspected", "dimensions": result, "count": len(result)}

        line = collection_item(profile.Lines2d, line_index, "Line")
        line_key = identity(line)
        if lines.count(line_key) != 1 or lines[line_index - 1] != line_key:
            raise ValueError("Selected line identity is ambiguous or has changed")
        length = _finite(line.Length)
        if length <= 0 or profile.IsConstructionElement(line):
            raise ValueError("Select a nonconstruction line with positive length")
        for _, dim in before:
            if dim.DimensionType in _LENGTH_TYPES:
                related = _related_keys(dim)
                if not related or line_key in related:
                    raise ValueError("Existing native length dimension makes the target ambiguous")
        if variable_name is not None:
            _check_name(variables, variable_name)

        def recheck_target():
            _, current = _write_target(target_token, set_index, profile_index, resolve_profile)
            current_line = collection_item(current.Lines2d, line_index, "Line")
            if identity(current) != identity(profile) or identity(current_line) != line_key:
                raise ValueError("The native profile or line changed")

        recheck_target()
        stage = "add_length"
        created = None
        returned = dimensions.AddLength(line)
        stage = "verify_creation"
        after = _inventory(dimensions)
        old_keys = [key for key, _ in before]
        after_keys = [key for key, _ in after]
        new_items = [(i, key, dim) for i, (key, dim) in enumerate(after, 1) if key not in old_keys]
        if len(new_items) != 1 or any(key not in after_keys for key in old_keys):
            raise ValueError("AddLength did not produce exactly one identifiable collection addition")
        index, new_key, dim = new_items[0]
        created = True
        if type(returned) not in (int, float) and identity(returned) != new_key:
            raise ValueError("AddLength return does not match the added dimension")
        related = _related_keys(dim)
        if dim.DimensionType not in _LENGTH_TYPES or not related or any(key != line_key for key in related):
            raise ValueError("The added native length could not be associated with the selected line")

        stage = "verify_driving"
        recheck_target()
        if dim.Constraint is False:
            dim.Constraint = True
        dimension = _describe(dim, index, variables, lines)
        if (dimension["driving"] is not True or dimension["value"] is None
                or dimension.get("units") != "distance"
                or not math.isclose(dimension["value"], length, rel_tol=1e-8, abs_tol=1e-9)
                or not math.isclose(_finite(line.Length), length, rel_tol=1e-8, abs_tol=1e-9)):
            raise ValueError("Native driving state and unchanged line length could not be verified")

        if variable_name is not None:
            stage = "name_variable"
            recheck_target()
            _check_name(variables, variable_name)
            variables.PutName(dim, variable_name)
        stage = "readback"
        recheck_target()
        dimension = _describe(dim, index, variables, lines)
        if (dimension.get("readback_errors") or not dimension["key"]
                or dimension["driving"] is not True or dimension["line_indices"] != [line_index]
                or dimension["variable"] is None
                or dimension.get("units") != "distance"
                or dimension["value"] is None
                or not math.isclose(dimension["value"], length, rel_tol=1e-8, abs_tol=1e-9)
                or (variable_name is not None and dimension["variable"]["name"] != variable_name)):
            raise ValueError("Native dimension and associated variable readback did not verify")
        return {"status": "created", "dimension": dimension}
    except Exception as exc:
        modified = stage != "preflight"
        return error_result(exc, status="partial" if modified else "rejected", stage=stage,
                            may_have_modified=modified, dimension_added=created, dimension=dimension)
