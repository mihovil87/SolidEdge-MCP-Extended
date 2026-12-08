"""Rebind the MCP sketch context to an existing native Ordered Part profile."""

from typing import Annotated

from pydantic import Field

from extension import identity, writable
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.managers import doc_manager, sketch_manager


Index = Annotated[int, Field(strict=True, ge=1)]


def collection_item(collection, index, label):
    if type(index) is not int or not 1 <= index <= collection.Count:
        raise ValueError(f"{label} index must select an existing 1-based item")
    return collection.Item(index)


def _selection(doc, set_index, profile_index, set_name, profile_name):
    sets = doc.ProfileSets
    profile_set = collection_item(sets, set_index, "Profile set")
    if not set_name or profile_set.Name != set_name:
        raise ValueError("The native profile set name does not match the expected name")
    set_key = identity(profile_set)
    peers = [sets.Item(i) for i in range(1, sets.Count + 1)]
    if (sum(identity(peer) == set_key for peer in peers) != 1
            or sum(peer.Name == set_name for peer in peers) != 1):
        raise ValueError("The native profile set identity or name is ambiguous")
    profiles = profile_set.Profiles
    profile = collection_item(profiles, profile_index, "Profile")
    if (identity(sets.Parent) != identity(doc)
            or identity(profiles.Parent) != set_key or identity(profile.Parent) != set_key):
        raise ValueError("Native profile ownership does not match the live Ordered Part")

    profile_key = identity(profile)
    if sum(identity(profiles.Item(i)) == profile_key for i in range(1, profiles.Count + 1)) != 1:
        raise ValueError("The native profile identity is ambiguous")
    name = profile.Name
    if profile_name is not None and (not profile_name or name != profile_name):
        raise ValueError("The native profile name does not match the expected name")
    if profiles.Count > 1 and (profile_name is None or sum(
            profiles.Item(i).Name == profile_name for i in range(1, profiles.Count + 1)) != 1):
        raise ValueError("A multi-profile set requires a unique expected profile name")
    return profile_set, profile, name


def _plane_index(doc, profile):
    plane = profile.Plane
    if plane is None:
        return None
    key = identity(plane)
    planes = doc.RefPlanes
    matches = [i for i in range(1, planes.Count + 1) if identity(planes.Item(i)) == key]
    return matches[0] if len(matches) == 1 else None


def se_select_existing_profile(
    target_token: str,
    profile_set_index: Index,
    profile_index: Index,
    expected_profile_set_name: str,
    expected_profile_name: str | None = None,
) -> dict:
    """Select an existing profile in the live writable Ordered Part.

    Indices are one-based. A multi-profile set requires the unique native
    profile name. This changes MCP sketch context only. It neither validates
    the profile with End nor verifies that native edits will be accepted.
    """
    try:
        doc = writable(target_token)
        document_key = identity(doc)
        if identity(doc_manager.get_active_document(allow_cached=False)) != document_key:
            raise ValueError("The live document and sketch manager disagree")

        selectors = (profile_set_index, profile_index, expected_profile_set_name, expected_profile_name)
        profile_set, profile, name = _selection(doc, *selectors)
        profile_key = identity(profile)

        # Preserve the exact queued proxy when it is already present. Legacy
        # close_sketch identifies an already queued profile by Python identity.
        queued = [item for item in sketch_manager.accumulated_profiles if identity(item) == profile_key]
        if len(queued) > 1:
            raise ValueError("The native profile is already queued more than once")
        previous = sketch_manager.active_profile
        same_active = previous is not None and identity(previous) == profile_key
        if same_active:
            profile = previous
        if queued:
            profile = queued[0]

        fresh = writable(target_token)
        if identity(fresh) != document_key:
            raise ValueError("The live document changed during profile selection")
        latest_set, latest_profile, latest_name = _selection(fresh, *selectors)
        if (identity(latest_set) != identity(profile_set)
                or identity(latest_profile) != profile_key or latest_name != name):
            raise ValueError("The native profile changed during selection")
        plane_index = _plane_index(fresh, latest_profile)

        sketch_manager.active_sketch = latest_set
        sketch_manager.active_profile = profile
        sketch_manager.active_plane_index = plane_index
        if not same_active:
            sketch_manager.active_refaxis = None
        return {
            "status": "selected",
            "profile_set_index": profile_set_index,
            "profile_set_name": expected_profile_set_name,
            "profile_index": profile_index,
            "profile_name": name,
            "plane_index": plane_index,
            "already_queued": bool(queued),
            "accumulated_profiles": len(sketch_manager.accumulated_profiles),
            "native_editability_verified": False,
        }
    except Exception as exc:
        return error_result(exc, status="rejected", stage="select_existing_profile")
