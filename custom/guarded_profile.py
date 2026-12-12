"""Owner and queue safeguards shared by Ordered profile creators."""

from win32com.client import gencache
from extension import identity
from native_sketch import live_target
from parametric_sketch import plane_index
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.managers import query_manager, sketch_manager


def create_guarded_profile(target_token, plane, names, build, verify):
    doc = live_target(target_token)
    index = plane_index(doc, plane)
    variables = doc.Variables
    if any(query_manager._find_variable(variables, name) is not None for name in names):
        raise ValueError("A requested variable already exists")
    if sketch_manager.accumulated_profiles:
        raise ValueError("Consume or clear the existing profile queue first")
    count = doc.ProfileSets.Count
    previous = {
        k: getattr(sketch_manager, k)
        for k in (
            "active_sketch",
            "active_profile",
            "active_plane_index",
            "active_refaxis",
        )
    }
    code = None
    live_target(target_token)
    try:
        result = sketch_manager.create_sketch_on_plane_index(index)
        if "error" in result:
            raise RuntimeError(result["error"])
        live_target(target_token)
        if doc.ProfileSets.Count != count + 1 or identity(
            doc.ProfileSets.Item(count + 1)
        ) != identity(sketch_manager.active_sketch):
            raise RuntimeError("Unexpected profile set identity")
        profile = gencache.EnsureDispatch(sketch_manager.active_profile)
        code = build(profile, variables)
        if code != 0:
            raise RuntimeError(f"Profile validation failed with code {code}")
        details = verify(doc, profile)
        live_target(target_token)
        sketch_manager.accumulated_profiles.append(profile)
        return dict(
            status="created",
            validation_code=code,
            plane_index=index,
            profile_set_index=count + 1,
            sketch_id=result["sketch_id"],
            **details,
        )
    except Exception as exc:
        for key, value in previous.items():
            setattr(sketch_manager, key, value)
        return dict(error_result(exc), validation_code=code, recovery_required=True)
