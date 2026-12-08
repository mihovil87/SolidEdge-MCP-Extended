import json
from pathlib import Path

# Exact reviewed findings on the SE2021 dump. The audits still emit them.
DOC = "AssemblyDocument,DraftDocument,PartDocument,SheetMetalDocument,WeldmentDocument"
GUARDED_PLMXML = ("export/_file_export.py", DOC, "SaveAsPLMXML")
RECEIVERS = (
    ("assembly/_properties.py", DOC, "SetSuppressComponent"),
    GUARDED_PLMXML,
    ("features/_cutout.py", "SweptCutouts", "AddMultiBody"),
    ("features/_extrude.py", "Models", "AddExtrudedProtrusionWithThinWall"),
    ("features/_loft_sweep.py", "Models", "AddLoftedProtrusionWithThinWall"),
    ("features/_loft_sweep.py", "Models", "AddSweptProtrusionWithThinWall"),
    ("features/_loft_sweep.py", "Models", "AddFiniteBaseHelixWithThinWall"),
    ("features/_loft_sweep.py", "Models", "AddFiniteBaseHelixSyncWithThinWall"),
    ("features/_loft_sweep.py", "HelixProtrusions", "AddFromToWithThinWall"),
    ("features/_loft_sweep.py", "HelixProtrusions", "AddFromToSyncWithThinWall"),
    ("features/_misc.py", "Models", "SaveAsMirrorPart"),
    ("features/_ref_planes.py", "RefPlanes", "AddMidPlane"),
    ("features/_revolve.py", "Models", "AddRevolvedProtrusionWithThinWall"),
    ("features/_sheet_metal.py", "Models", "AddBaseContourFlangeByBendDeductionOrBendAllowance"),
    ("features/_sheet_metal.py", "Bends", "AddByBendDeductionOrBendAllowance"),
    ("features/_sheet_metal.py", "Slots", "AddMultiBody"),
    ("features/_sheet_metal.py", "Slots", "AddSyncMultiBody"),
    ("features/_surfaces.py", "ExtrudedSurfaces", "AddByCurves"),
)

# Globally undeclared names that receiver inference misses or cannot resolve.
# These supplement the absent receiver-member names and are documented in
# docs/se2021-com-conformance.md. Counts distinguish additional uses.
EXTRA_NAMES = {
    ("connection.py", "GetActiveCommand"): 1,
    ("export/_drawing.py", "AddPartViewByConfiguration"): 1,
    ("features/_misc.py", "ConvertToCutout"): 1,
    ("features/_misc.py", "ConvertToProtrusion"): 1,
    ("features/_sheet_metal.py", "AddSyncByBendDeductionOrBendAllowance"): 2,
    ("features/_sheet_metal.py", "BendCalculationMethodBendDeduction"): 1,
    ("query/_features.py", "GetThinWallOptions"): 1,
    ("query/_features.py", "SetThinWallOptions"): 1,
    ("sketching.py", "IncludeRegionFaces"): 1,
}


def dump_release(path: Path) -> str | None:
    return json.loads(path.read_text(encoding="utf-8")).get("metadata", {}).get("solid_edge_version")
