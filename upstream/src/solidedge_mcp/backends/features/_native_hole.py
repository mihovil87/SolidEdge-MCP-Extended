"""Ordered native holes. Keep the optional VARIANT order in sync with Part.tlb."""

import math

import pythoncom

from ..constants import (
    DirectionConstants,
    FaceQueryConstants,
    FeatureStatusConstants,
    HoleTypeConstants,
    ModelingModeConstants,
    ProfileValidationConstants,
)
from ..errors import error_result
from . import _hole_catalog, _hole_layout
from . import _thread_catalog as catalog

# Interior VT_ERROR/DISP_E_PARAMNOTFOUND slots can silently discard later values.
_FIELDS = (
    "CounterboreDiameter",
    "CounterboreDepth",
    "CountersinkDiameter",
    "CountersinkAngle",
    "BottomAngle",
    "TreatmentType",
    "TaperMethod",
    "Taper",
    "ThreadMinorDiameter",
    "ThreadDepthMethod",
    "ThreadDepth",
    "VBottomDimType",
    "TaperDimType",
    "CounterboreProfileLocationType",
    "TaperLValue",
    "TaperRValue",
    "ThreadExternalDiameter",
    "ThreadDescription",
)


def plan(kind, diameter, depth, through, options):
    """Validate mutually exclusive settings before any document mutation."""
    if diameter <= 0 or (depth != 0 if through else depth <= 0):
        raise ValueError("Use positive diameter and finite depth, or zero depth for through_all.")
    if through and kind not in ("regular", "counterbore", "countersink"):
        raise ValueError("Pointed, tapered and tapped holes require finite depth.")
    opts = {k: v for k, v in options.items() if v is not None}

    def positive(key, limit=math.inf):
        v = opts.pop(key, None)
        if v is None or not 0 < v < limit:
            raise ValueError(f"Missing or out-of-range {key}.")
        return float(v)

    native = HoleTypeConstants.igRegularHole
    values = dict(BottomAngle=0.0, TreatmentType=44)
    if kind in ("counterbore", "countersink"):
        outer = positive("recess_diameter")
        if outer <= diameter:
            raise ValueError("recess_diameter must exceed diameter.")
        if kind == "counterbore":
            native = HoleTypeConstants.igCounterboreHole
            height = positive("counterbore_depth")
            values.update(
                CounterboreDiameter=outer,
                CounterboreDepth=height,
                CounterboreProfileLocationType=149,
            )
        else:
            native = HoleTypeConstants.igCountersinkHole
            angle = positive("countersink_angle", 180)
            height = (outer - diameter) / (2 * math.tan(math.radians(angle / 2)))
            values.update(CountersinkDiameter=outer, CountersinkAngle=angle)
        if not through and height >= depth:
            raise ValueError("The recess must be shallower than the finite hole.")
    elif kind == "pointed":
        angle = positive("bottom_angle", 180)
        reference = opts.pop("depth_reference", "shoulder")
        if reference == "tip" and diameter / 2 >= depth * math.tan(math.radians(angle / 2)):
            raise ValueError("Depth to tip must leave a cylindrical portion.")
        values.update(BottomAngle=angle, VBottomDimType={"shoulder": 145, "tip": 146}[reference])
    elif kind == "tapered":
        ref = opts.pop("taper_reference", "top")
        values.update(TreatmentType=38, TaperDimType={"top": 147, "bottom": 148}[ref])
        if "taper_angle" in opts:
            angle = positive("taper_angle", 90)
            slope = math.tan(math.radians(angle))
            values.update(TaperMethod=45, Taper=angle)
        elif "taper_ratio" in opts:
            slope = positive("taper_ratio")
            values.update(TaperMethod=46, Taper=slope)
        else:
            r, length = positive("taper_r"), positive("taper_l")
            slope = r / length
            values.update(TaperMethod=151, TaperRValue=r, TaperLValue=length)
        if ref == "top" and slope * depth >= diameter / 2:
            raise ValueError("Taper closes before the requested depth.")
    elif kind == "tapped":
        desc = opts.pop("thread_description", "").strip()
        length = positive("thread_depth")
        if not desc or length > depth:
            raise ValueError("Supply thread_description and thread_depth no greater than depth.")
        values.update(
            TreatmentType=37,
            ThreadMinorDiameter=positive("thread_minor_diameter", diameter),
            ThreadExternalDiameter=diameter,
            ThreadDescription=desc,
            ThreadDepthMethod=13,
            ThreadDepth=length,
        )
    elif kind != "regular":
        raise ValueError("Unknown hole_type.")
    if opts:
        raise ValueError(f"Unexpected settings for {kind}: {sorted(opts)}")
    return native, values


def verify(data, expected):
    for name, value in expected.items():
        actual = getattr(data, name)
        if isinstance(value, str):
            valid = actual == value
        else:
            valid = math.isclose(actual, value, abs_tol=1e-10)
        if not valid:
            raise RuntimeError(f"{name} readback {actual!r} differs from {value!r}.")


def constrain(doc, profile, x, y):
    """Anchor a chain of orthogonal construction lines at the sketch origin."""
    relations = profile.Relations2d
    marker = profile.Holes2d.Item(1)
    previous = None
    lines = {}
    for axis, offset, ends in (("x", x, (0.0, 0.0, x, 0.0)), ("y", y, (x, 0.0, x, y))):
        if offset == 0:
            continue
        line = profile.Lines2d.AddBy2Points(*ends)
        profile.ToggleConstruction(line)
        if previous is None:
            relations.AddKeypointFix(line, 0)
        else:
            relations.AddKeypoint(previous, 1, line, 0)
        if axis == "x":
            relations.AddHorizontal(line)
        else:
            relations.AddVertical(line)
        previous = lines[axis] = line
    if previous is None:
        relations.AddKeypointFix(marker, 0)
    else:
        relations.AddKeypoint(marker, 0, previous, 1)
    drivers = {}
    for axis, line in lines.items():
        dim = profile.Dimensions.AddLength(line)
        if not dim.Constraint:
            dim.Constraint = True
        if not dim.Constraint:
            raise RuntimeError("Position dimension is not driving.")
        drivers[axis] = doc.Variables.GetDisplayName(dim)
    return drivers


def _check_feature(hole, model, count, before):
    if hole is None:
        raise RuntimeError("Solid Edge returned no Hole.")
    status = hole.Status
    if isinstance(status, tuple):
        status = status[0]
    removed = before - model.Body.Volume
    if (
        status != FeatureStatusConstants.igFeatureOK
        or model.Holes.Count != count + 1
        or not math.isfinite(removed)
        or removed <= 0
    ):
        raise RuntimeError("Expected one healthy native Hole and material removal.")
    return removed


def _set_start_chamfer(data, enabled, limit):
    active, offset, angle = data.GetStartChamfer()
    if enabled is False:
        if active:
            data.SetStartChamfer(0, offset, angle)
        return None
    if offset == angle == 0:
        offset, angle = 0.0004, 45.0
    if not (0 < offset < math.inf and 0 < angle < 90):
        raise ValueError("Invalid native start chamfer.")
    if offset >= limit:
        if enabled is None:
            if active:
                data.SetStartChamfer(0, offset, angle)
            return None
        raise ValueError("Start chamfer exceeds entry depth. Use start_chamfer=false.")
    data.SetStartChamfer(1, offset, angle)
    return dict(offset_m=offset, angle_deg=angle)


def _set_neck_chamfer(data, enabled, shoulder, remaining):
    active, offset, angle = data.GetNeckChamfer()
    if enabled is False:
        if active:
            data.SetNeckChamfer(0, offset, angle)
        return None
    if offset == angle == 0:
        offset, angle = 0.0004, 60.0
    if not (0 < offset < math.inf and 0 < angle < 90):
        raise ValueError("Invalid native neck chamfer.")
    # SE measures setback radially and the angle from the bore axis.
    if offset >= shoulder or offset / math.tan(math.radians(angle)) >= remaining:
        if enabled is True:
            raise ValueError("Neck chamfer exceeds the shoulder or remaining bore depth.")
        if active:
            data.SetNeckChamfer(0, offset, angle)
        return None
    data.SetNeckChamfer(1, offset, angle)
    return dict(offset_m=offset, angle_deg=angle)


def _verify_chamfer(actual, expected, label):
    enabled, offset, angle = actual
    if bool(enabled) != bool(expected) or (
        expected
        and not (
            math.isclose(offset, expected["offset_m"], abs_tol=1e-10)
            and math.isclose(angle, expected["angle_deg"], abs_tol=1e-8)
        )
    ):
        raise RuntimeError(f"{label} chamfer changed during regeneration.")


def _centers(positions, x, y):
    if positions is None:
        return [(x, y)]
    if x or y or len(positions) < 2:
        raise ValueError("Provide at least two positions instead of x and y.")
    points = []
    for pair in positions:
        if (
            not isinstance(pair, (tuple, list))
            or len(pair) != 2
            or not all(type(v) in (float, int) and math.isfinite(v) for v in pair)
        ):
            raise ValueError("Each position must be a finite [x, y] pair in metres.")
        points.append(tuple(pair))
    if len(set(points)) != len(points):
        raise ValueError("Duplicate hole positions.")
    return points


def _check_spacing(points, diameter):
    for i, point in enumerate(points):
        if any(math.dist(point, other) <= diameter for other in points[:i]):
            raise ValueError("Hole positions overlap or touch at the bore or recess.")


def _group_members(group, model, prior_features, prior_groups, points, tapered):
    status = group.Status
    if isinstance(status, tuple):
        status = status[0]
    if (
        status != FeatureStatusConstants.igFeatureOK
        or model.Features.Count != prior_features + 1
        or model.UserDefinedPatterns.Count != prior_groups + 1
        or group.GetNumberOfOccurrences()[0] != len(points)
    ):
        raise RuntimeError("Expected one healthy native group with every occurrence.")
    members = tuple(group.GetInputFeatures(()))
    if len(members) != len(points):
        raise RuntimeError("Incomplete native hole group.")
    face_kind = FaceQueryConstants.igQueryCone if tapered else FaceQueryConstants.igQueryCylinder
    for member, point in zip(members, points, strict=True):
        status = member.Status
        if isinstance(status, tuple):
            status = status[0]
        if (
            status != FeatureStatusConstants.igFeatureOK
            or member.Faces(face_kind).Count < 1
            or math.dist(member.Profile.Holes2d.Item(1).GetCenterPoint(), point) > 1e-9
        ):
            raise RuntimeError("Missing or misplaced native bore in group.")
    return members


def _physical_thread(hole):
    return hole.CreatePhysicalThreadAndReturnStatus(True)


def create(
    manager,
    kind,
    x,
    y,
    diameter,
    depth,
    plane_index,
    direction,
    through,
    options,
    drive_position,
    thread_size=None,
    physical_thread=False,
    thread_standard=None,
    hole_size=None,
    hole_subtype=None,
    hole_fit=None,
    start_chamfer=None,
    neck_chamfer=None,
    positions=None,
    edge_layout=None,
):
    stage = "preflight"
    feature_name = None
    code = None
    try:
        if edge_layout is not None:
            _hole_layout.validate(edge_layout, positions, x, y)
        points = _centers(positions, x, y)
        grouped = positions is not None
        doc = None
        entry = None
        pitch = None
        if neck_chamfer is not None and kind != "counterbore":
            raise ValueError("neck_chamfer requires a counterbore.")
        if thread_standard is not None and not thread_size:
            raise ValueError("thread_standard requires thread_size.")
        standard = catalog.STANDARD if thread_standard is None else thread_standard
        if physical_thread and not thread_size:
            raise ValueError("Physical threads require a catalog thread_size.")
        selection = None
        if hole_size is None and (hole_subtype is not None or hole_fit is not None):
            raise ValueError("hole_subtype and hole_fit require hole_size.")
        if hole_size is not None:
            if diameter or thread_size is not None or any(v is not None for v in options.values()):
                raise ValueError("Do not mix hole_size with manual dimensions or thread settings.")
            key = _hole_catalog.key(kind, hole_size, hole_subtype, hole_fit)
            doc = manager.doc_manager.get_active_document(allow_cached=False)
            selection, diameter, options = _hole_catalog.select(
                key, _hole_catalog.rows(catalog.installed_book(doc.Application), kind)
            )
        if thread_size is not None:
            if (
                kind != "tapped"
                or through
                or any(
                    options.get(k) is not None
                    for k in ("thread_description", "thread_minor_diameter")
                )
            ):
                raise ValueError(
                    "Use thread_size only for finite tapped holes without manual thread data."
                )
            doc = manager.doc_manager.get_active_document(allow_cached=False)
            entry, pitch = catalog.select(
                thread_size,
                catalog.rows(catalog.installed_book(doc.Application, standard)),
                standard,
            )
            if diameter and not math.isclose(diameter, entry["ThreadNominalDiameter"]):
                raise ValueError("diameter conflicts with the selected catalog size.")
            diameter = entry["ThreadNominalDiameter"]
            options = dict(
                options,
                thread_minor_diameter=entry["ThreadMinorDiameter"],
                thread_description=entry["Size"],
            )
        native, values = plan(kind, diameter, depth, through, options)
        clearance = options.get("recess_diameter") or diameter
        if grouped:
            _check_spacing(points, clearance)
        side = {"Normal": DirectionConstants.igRight, "Reverse": DirectionConstants.igLeft}[
            direction
        ]
        if doc is None:
            doc = manager.doc_manager.get_active_document(allow_cached=False)
        if doc.ReadOnly or doc.ModelingMode != ModelingModeConstants.seModelingModeOrdered:
            raise ValueError("Use a writable Ordered Part.")
        if doc.Models.Count != 1 or not 1 <= plane_index <= doc.RefPlanes.Count:
            raise ValueError("Use one model and an existing reference plane.")
        model = doc.Models.Item(1)
        plane = doc.RefPlanes.Item(plane_index)
        if edge_layout is not None:
            points, edges = _hole_layout.locate(model, plane, edge_layout, clearance)
            _check_spacing(points, clearance)
            grouped = True
        before = model.Body.Volume
        count = model.Holes.Count
        if grouped:
            prior_features = model.Features.Count
            prior_groups = model.UserDefinedPatterns.Count
        stage = "data"
        if entry:
            values.update(ThreadExternalDiameter=entry["ThreadExternalDiameter"])
        args = [values.get(name, pythoncom.Empty) for name in _FIELDS]
        data = doc.HoleDataCollection.Add(native, diameter, *args, True)
        expected = dict(HoleType=native, HoleDiameter=diameter, **values)
        if entry:
            for field in ("Standard", "Units", "SubType", "Size"):
                setattr(data, field, entry[field])
            # Reassert metre inputs after switching catalog units.
            data.HoleDiameter = diameter
            data.ThreadDepth = values["ThreadDepth"]
            expected.update(entry)
        if selection:
            # SE2021 can reset depth and convert the angle again during lookup.
            for field, value in selection.items():
                setattr(data, field, value)
            for field in (
                "HoleDiameter",
                "CounterboreDiameter",
                "CounterboreDepth",
                "CountersinkDiameter",
                "CountersinkAngle",
            ):
                if field in expected:
                    setattr(data, field, expected[field])
            expected.update(selection)
        stage = "start_chamfer"
        limit = values.get("CounterboreDepth", math.inf if through else depth)
        chamfer = _set_start_chamfer(data, start_chamfer, limit)
        verify(data, expected)
        _verify_chamfer(data.GetStartChamfer(), chamfer, "Start")
        neck = None
        if kind == "counterbore":
            stage = "neck_chamfer"
            shoulder = (values["CounterboreDiameter"] - diameter) / 2
            remaining = math.inf if through else depth - values["CounterboreDepth"]
            neck = _set_neck_chamfer(data, neck_chamfer, shoulder, remaining)
            _verify_chamfer(data.GetNeckChamfer(), neck, "Neck")
        stage = "placement"
        profiles = doc.ProfileSets.Add().Profiles
        profile = profiles.Add(plane)
        if edge_layout is not None:
            _hole_layout.include(profile, edges)
        for cx, cy in points:
            if profile.Holes2d.Add(cx, cy) is None:
                raise RuntimeError("Cannot create native hole marker.")
        if profile.End(ProfileValidationConstants.igProfileClosed) != 0:
            raise RuntimeError("Invalid native hole placement.")
        # SE2021 splits the profile into one profile per marker at End.
        if grouped:
            placements = tuple(profiles)
            if len(placements) != len(points) or any(
                math.dist(pr.Holes2d.Item(1).GetCenterPoint(), pt) > 1e-9
                for pr, pt in zip(placements, points, strict=True)
            ):
                raise RuntimeError("Solid Edge did not retain the requested positions.")
        stage = "feature"
        if through:
            hole = model.Holes.AddThroughAllEx(profile, side, data, False)
        else:
            hole = model.Holes.AddFiniteEx(profile, side, depth, data, False)
        # Do not constrain or thread a missing, failed or ineffective feature.
        _check_feature(hole, model, count, before)
        feature_name = hole.Name
        if grouped:
            stage = "group"
            group = model.UserDefinedPatterns.AddByProfiles(len(points), placements, hole)
            feature_name = group.Name
        stage = "dimensions"
        placement = hole.Profile
        if grouped:
            formulas = {dim.Formula for dim in placement.Dimensions}
            diameter_variable = formulas.pop() if len(formulas) == 1 else None
            if edge_layout is not None:
                drivers = _hole_layout.constrain(doc, placements, points, edge_layout)
            else:
                drivers = [
                    constrain(doc, pr, *pt) for pr, pt in zip(placements, points, strict=True)
                ]
            for pr in placements:
                pr.Visible = False
        else:
            diameter_variable = (
                placement.Dimensions.Item(1).Formula if placement.Dimensions.Count == 1 else None
            )
            drivers = constrain(doc, placement, x, y) if drive_position else {}
        thread_volume = None
        if physical_thread:
            stage = "physical_thread"
            doc.Recompute()
            verify(hole.HoleData, expected)
            plain_volume = model.Body.Volume
            code = _physical_thread(hole)
            if code != 0:
                raise RuntimeError(f"Solid Edge physical thread error code {code}.")
            doc.Recompute()
            thread_volume = plain_volume - model.Body.Volume
            if (
                not hole.CreatePhysicalThread
                or not math.isfinite(thread_volume)
                or thread_volume <= 0
            ):
                raise RuntimeError(
                    f"Physical thread verification failed (Solid Edge code {code}, "
                    f"extra removal {thread_volume} m3). Inspect the existing bore before retrying."
                )
        stage = "verification"
        doc.Recompute()
        if grouped:
            members = _group_members(
                group, model, prior_features, prior_groups, points, kind == "tapered"
            )
            removed = before - model.Body.Volume
            if not math.isfinite(removed) or removed <= 0:
                raise RuntimeError("No material removed by hole group.")
        else:
            if math.dist(placement.Holes2d.Item(1).GetCenterPoint(), points[0]) > 1e-9:
                raise RuntimeError("Hole center changed during regeneration.")
            removed = _check_feature(hole, model, count, before)
            members = (hole,)
        for member in members:
            if bool(member.CreatePhysicalThread) != physical_thread:
                raise RuntimeError("Physical thread state changed during regeneration.")
            hd = member.HoleData
            verify(hd, expected)
            _verify_chamfer(hd.GetStartChamfer(), chamfer, "Start")
            if kind == "counterbore":
                _verify_chamfer(hd.GetNeckChamfer(), neck, "Neck")
            if not through:
                verify(member, {"Depth": depth})
        return dict(
            status="created",
            type="native_hole",
            hole_type=kind,
            feature=feature_name,
            **(
                dict(
                    positions=[list(pt) for pt in points],
                    hole_count=len(points),
                    native_container="UserDefinedPattern",
                )
                if grouped
                else dict(position=[x, y])
            ),
            plane_index=plane_index,
            direction=direction,
            extent="through_all" if through else "finite",
            depth=None if through else depth,
            diameter=diameter,
            verified_data=expected,
            neck_chamfer=neck,
            neck_chamfer_skipped=kind == "counterbore" and neck is None and neck_chamfer is None,
            start_chamfer=chamfer,
            start_chamfer_skipped=chamfer is None and start_chamfer is None,
            removed_volume_m3=removed,
            physical_thread=physical_thread,
            thread_pitch_m=pitch,
            thread_removed_volume_m3=thread_volume,
            diameter_variable=diameter_variable or None,
            position_variables=drivers,
            **({"edge_layout": edge_layout} if edge_layout is not None else {}),
        )
    except Exception as exc:
        if stage == "preflight":
            return error_result(exc, stage=stage, may_have_modified=False)
        # No additional COM calls here. The server may have disconnected.
        result = error_result(
            exc,
            stage=stage,
            may_have_modified=True,
            recovery_required=True,
            context="Inspect the part for partial changes before retrying. No rollback attempted.",
        )
        if feature_name is not None:
            result["feature"] = feature_name
        if code is not None:
            result["physical_thread_code"] = code
        return result
