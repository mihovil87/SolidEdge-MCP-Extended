"""Opt-in native Ordered Sketch creation and explicit Sketch profile access."""

from typing import Literal

from win32com.client import gencache

from extension import identity, writable
from parametric_sketch import items, read_profile_constraints, read_profile_geometry
from profile_selection import Index, _plane_index, collection_item
from sketch_dimension import run_dimension_action
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.managers import doc_manager, sketch_manager


def ordered_part(doc):
    if doc.Type != 1 or doc.ModelingMode != 2:
        raise ValueError("An active Ordered Part is required")
    return doc


def live_target(token):
    doc = writable(token)
    if identity(doc) != identity(doc_manager.get_active_document(allow_cached=False)):
        raise ValueError("The live document and sketch manager disagree")
    return doc


def collection_snapshot(collection):
    return [identity(obj) for obj in items(collection)]


def added_item(collection, before, label):
    """Require one new native identity while all original items remain."""
    peers = items(collection)
    keys = [identity(obj) for obj in peers]
    new = [(i, obj) for i, (obj, key) in enumerate(zip(peers, keys), 1) if key not in before]
    if (len(new) != 1 or len(keys) != len(before) + 1
            or any(keys.count(key) != 1 for key in before)):
        raise ValueError(f"{label} did not add exactly one identifiable native item")
    return new[0]


def owned_profile(doc, sketch_index, profile_index, sketch_name, profile_name):
    ordered_part(doc)
    sketches = doc.Sketches
    sketch = collection_item(sketches, sketch_index, "Sketch")
    sketch_key = identity(sketch)
    document_key = identity(doc)
    peers = items(sketches)
    if (identity(sketches.Parent) != document_key
            or identity(sketch.Parent) not in (document_key, identity(sketches))):
        raise ValueError("Native Sketch does not belong to the live Part")
    if (not sketch_name or sketch.Name != sketch_name
            or sum(peer.Name == sketch_name for peer in peers) != 1
            or sum(identity(peer) == sketch_key for peer in peers) != 1):
        raise ValueError("Native Sketch identity or expected name is ambiguous")

    profiles = sketch.Profiles
    profile = collection_item(profiles, profile_index, "Sketch profile")
    if (identity(profiles.Parent) != sketch_key
            or identity(profile.Parent) not in (sketch_key, identity(profiles))):
        raise ValueError("Native profile does not belong to the selected Sketch")
    peers = items(profiles)
    profile_key = identity(profile)
    if sum(identity(peer) == profile_key for peer in peers) != 1:
        raise ValueError("Native profile identity is ambiguous")
    if profile_name is not None and (not profile_name or profile.Name != profile_name):
        raise ValueError("Native profile name does not match the expected name")
    if len(peers) > 1 and (profile_name is None or sum(peer.Name == profile_name for peer in peers) != 1):
        raise ValueError("A multi-profile Sketch requires a unique expected profile name")
    return sketch, profile


def bind_native_profile(sketch, profile, plane):
    profile_key = identity(profile)
    queued = [item for item in sketch_manager.accumulated_profiles if identity(item) == profile_key]
    if len(queued) > 1:
        raise ValueError("The native profile is already queued more than once")
    previous = sketch_manager.active_profile
    same = previous is not None and identity(previous) == profile_key
    sketch_manager.active_sketch = sketch
    sketch_manager.active_profile = queued[0] if queued else previous if same else profile
    sketch_manager.active_plane_index = plane
    if not same:
        sketch_manager.active_refaxis = None


def se_create_persistent_sketch(target_token: str, plane_index: Index = 1) -> dict:
    """Opt in to a standalone native Sketch with one profile on a reference plane.

    Creates through Sketches.Add and Sketch.Profiles.Add. Selection is local
    to this server. Native save/reopen persistence requires separate verification.
    """
    stage = "preflight"
    out = {}
    try:
        doc = live_target(target_token)
        document_key = identity(doc)
        plane = collection_item(doc.RefPlanes, plane_index, "Reference plane")
        sketches = doc.Sketches
        if identity(sketches.Parent) != document_key:
            raise ValueError("Native Sketches collection does not belong to the live Part")
        before = collection_snapshot(sketches)
        if identity(live_target(target_token)) != document_key:
            raise ValueError("The live document changed")
        stage = "add_sketch"
        returned = sketches.Add()
        stage = "verify_sketch"
        index, sketch = added_item(sketches, before, "Sketches.Add")
        out.update(sketch_index=index, sketch_name=sketch.Name)
        if identity(returned) != identity(sketch):
            raise ValueError("Sketches.Add returned a different native Sketch")
        profiles = sketch.Profiles
        if (identity(sketch.Parent) not in (document_key, identity(sketches))
                or identity(profiles.Parent) != identity(sketch) or profiles.Count != 0):
            raise ValueError("The new Sketch does not own an empty Profiles collection")
        if identity(live_target(target_token)) != document_key:
            raise ValueError("The live document changed before adding the profile")
        stage = "add_profile"
        returned = profiles.Add(plane)
        stage = "verify_profile"
        latest = live_target(target_token)
        if identity(latest) != document_key:
            raise ValueError("The live document changed after adding the profile")
        current, profile = owned_profile(latest, index, 1, out["sketch_name"], None)
        if (identity(current) != identity(sketch) or profiles.Count != 1
                or identity(returned) != identity(profile) or identity(profile.Plane) != identity(plane)):
            raise ValueError("The native Sketch profile or reference plane could not be verified")
        name = profile.Name
        bind_native_profile(current, profile, plane_index)
        return {"status": "created", "owner": "native_sketch", **out, "profile_index": 1,
                "profile_name": name, "plane_index": plane_index,
                "persistence_verified": False}
    except Exception as exc:
        partial = stage != "preflight"
        return error_result(exc, status="partial" if partial else "rejected", stage=stage,
                            may_have_modified=partial, **out)


def se_native_sketch_profile(
    action: Literal["inspect", "select", "inspect_dimensions", "add_length"],
    sketch_index: Index,
    profile_index: Index,
    expected_sketch_name: str,
    expected_profile_name: str | None = None,
    target_token: str | None = None,
    line_index: Index | None = None,
    variable_name: str | None = None,
) -> dict:
    """Inspect or rebind a Sketch-owned profile, or use its native length dimensions.

    All indices are one-based. Selection and length creation require the
    live target token. Add length requires the retained selected profile.
    """
    selectors = (sketch_index, profile_index, expected_sketch_name, expected_profile_name)
    try:
        if action in ("inspect_dimensions", "add_length"):
            return run_dimension_action(
                "inspect" if action == "inspect_dimensions" else action,
                sketch_index, profile_index, line_index, target_token, variable_name,
                lambda doc, _sketch, _profile: owned_profile(doc, *selectors)[1],
            )
        if line_index is not None or variable_name is not None:
            raise ValueError("Line and variable arguments apply only to add_length")
        if action == "select":
            doc = live_target(target_token)
        elif action == "inspect" and target_token is None:
            doc = doc_manager.get_active_document(allow_cached=False)
        else:
            raise ValueError("Use a live token only for selection or a dimension write")
        sketch, profile = owned_profile(doc, *selectors)
        plane = _plane_index(doc, profile)
        result = {
            "status": "inspected", "owner": "native_sketch", "sketch_index": sketch_index,
            "sketch_name": sketch.Name, "profile_index": profile_index, "profile_name": profile.Name,
            "plane_index": plane, "visible": profile.Visible,
            "line_count": profile.Lines2d.Count, "point_count": profile.Points2d.Count,
            "relation_count": profile.Relations2d.Count, "dimension_count": profile.Dimensions.Count,
        }
        typed = gencache.EnsureDispatch(profile)
        result.update(geometry=read_profile_geometry(typed),
                      constraints=read_profile_constraints(doc, typed))
        if action == "select":
            fresh = live_target(target_token)
            current, candidate = owned_profile(fresh, *selectors)
            if (identity(fresh) != identity(doc) or identity(current) != identity(sketch)
                    or identity(candidate) != identity(profile)):
                raise ValueError("The selected Sketch or profile changed")
            bind_native_profile(current, candidate, plane)
            result.update(status="selected", native_editability_verified=False,
                          accumulated_profiles=len(sketch_manager.accumulated_profiles))
        return result
    except Exception as exc:
        return error_result(exc, status="rejected", stage="native_sketch_profile")
