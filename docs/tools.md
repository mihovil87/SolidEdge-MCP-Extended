# Custom MCP tools

Version 0.3.0 extends the existing core tool [create_hole](native-holes.md). It retains 140 registered tools. The 25 optional inputs added since v0.2.0 include `hole_size`, `hole_subtype` and `hole_fit` for ISO Metric lookup. Use [`edge_layout`](native-holes.md#edge-driven-mounting-layout) for four aligned holes or `positions` for [a group of identical holes](native-holes.md#multiple-positions). The list below describes stable v0.2.0.

Version 0.2.0 has seventeen custom tools alongside 123 core tools. See [geometric selection](geometric-selection.md) for the read-only selector and explicit units. Stable v0.1.4 has eleven custom tools. See [native parametric polygons](parametric-polygons.md) for the development tool `se_create_parametric_polygon`. See [native parametric circles](parametric-circles.md) for `se_create_parametric_circle`. Use the same registered server for rectangle, polygon or circle creation, sketch inspection, and Tyler’s `create_extrude`, which consumes the queued profile. Legacy sketch and feature lengths use metres.

## Cutout arrangements

[se_create_cutout_arrangement](cutout-arrangements.md) previews or creates one Ordered cutout with shared diameter and spacing controls for linear, rectangular and circular layouts.

## Multi-profile cutouts

The development tool [se_create_multi_profile_cutout](multi-profile-cutouts.md) creates a single Ordered feature from multiple explicitly positioned loops. See the guide for the tested stock and profile conditions.

## Dimensional dependencies

Use [se_link_dimension](dimension-links.md) to preview and apply a native length formula that preserves the current value. Edit independent sources after linking and verify regeneration.

## Standalone native Sketch and positioning

`se_create_persistent_sketch(target_token=token, plane_index=1)` is an opt-in
Ordered Part operation. Existing `manage_sketch` creation actions retain the
document `ProfileSets` workflow. The new operation uses the documented
`PartDocument.Sketches.Add()` followed by
`Sketch.Profiles.Add(ref_plane)`. SE2021 declares the two collections
separately. The creation path verifies one new native Sketch, its initially
empty owned Profiles collection, precisely one new profile and the selected
reference plane. `Sketchs.AddByPlane(ref_plane)` is an alternative native
constructor that returns a non-merging Sketch. It was left outside a6 because
its initial profile inventory would need independent qualification.
[Siemens Sketch.Profiles](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Sketch~Profiles.html) · [Siemens Sketchs.AddByPlane](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgePart~Sketchs~AddByPlane.html)

`se_native_sketch_profile` uses explicit `sketch_index`, `profile_index` and
`expected_sketch_name`. A multi-profile Sketch also requires a unique
`expected_profile_name`. Indices are one-based. Introspection reads native
owner names, `Profile.Visible`, plane, geometry and constraints. The SE2021
type library declares Sketch naming on `Sketch.Name` and visibility on
`Profile.Visible`. Creation preserves Solid Edge's native names and default
visibility. Selection checks the document, Sketch and Profiles parent
identities and makes the profile available in MCP memory. It does not validate
or queue the profile. `action="inspect_dimensions"` reports native dimension
identities and status. `action="add_length"` reuses the a5 native driving
dimension implementation with explicit Sketch ownership.

`se_sketch_position` operates on the same retained native profile and requires
the current live token. It supports the following native operations.

| Action | Native operation and verification |
|---|---|
| `add_construction_line` | `Lines2d.AddBy2Points`, followed by `Profile.ToggleConstruction` and construction/endpoint readback. |
| `add_fixed_origin` | One `Points2d.Add(0.0, 0.0)` construction point and one verified `Relations2d.AddFix` relation. A pre-existing origin point or fix is refused. |
| `coincide` | `Relations2d.AddKeypoint` on distinct, already coincident keypoints, with verification of the actual native participants. Line elements use keypoints 0, 1 and 2 for start, end and midpoint. A point uses keypoint 0. Duplicate relations are refused. |

The positioning calls verify preserved geometry, relation identities and
dimension inventory. Partial native writes return their stage and any
identified native indices for inspection. No retry or native cleanup runs.
Single-datum centering uses the construction diagonal midpoint and leaves
the sketch free to resize. SE2021 also declares `AddSymmetric` and coordinate
dimension constructors. They provide alternatives for specific symmetric
designs or separately controlled offsets. They were not adopted because
their origin and driving behavior would need separate Part qualification.

### Validate a standalone sketch

Use a disposable Ordered Part. Before saving, check the native Sketch and profile ownership, verify the driving dimensions and relations, and confirm the sketch stays centred through independent width and height edits. After reopening, obtain a fresh document target token and confirm the native owners and dimensions before editing. If consuming the profile in a solid, verify the construction geometry contributes no extra region.

## Select an existing Ordered Part profile

`se_select_existing_profile(target_token=token, profile_set_index=1,
profile_index=1, expected_profile_set_name="ProfileSet_1")` selects an existing
native profile in the current writable Ordered Part. Use the token from
`se_identify_active_document` and one-based native indices. Supply
`expected_profile_name` when the set contains multiple profiles. Set names
must be unique in the document and a supplied multi-profile name must be
unique in its set.

The tool verifies native collection ownership and COM identity, then sets the
MCP active sketch context. It does not create profiles, call `Profile.End`,
or enqueue a profile. It reuses an existing queued proxy so that selecting it
again does not duplicate it. A document switch or reconnect clears MCP
profile state. Reacquire the live document token and verify the fixture before
selecting again. Native editability remains unverified until a supported edit
has been performed and read back.
[Siemens Profile.Parent](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Profile~Parent.html) · [Siemens Profiles.Parent](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Profiles~Parent.html)

## Native Ordered Part dimensions

`sketch_dimension(action="inspect", profile_set_index=1, profile_index=1)` reads
an explicitly selected profile in the current Ordered Part. It works without a
retained sketch. Dimension and related line indices are one-based. The report
includes the native key, type code, raw database value and units, constraint
flag, native status and line association, and the associated variable's display
name, formula and value. Per-field errors identify unavailable readback.
`driving=true` requires both the native constraint flag and driving status.

`sketch_dimension(action="add_length", profile_set_index=1, profile_index=1,
line_index=1, target_token=token, variable_name="Width")` dimensions the
selected nonconstruction line at its existing length. A fresh live document
token and the same retained active profile are required. The optional name is
checked case-insensitively before creation and verified after `Variables.PutName`.
Use `manage_variable` for later value or formula changes.

The SE2021 libraries declare `Profile.Dimensions` as a dispatch collection,
`Dimensions.AddLength(Object)` as returning a `Dimension`, and `Dimension.Value`
as the default numeric property. The tool uses typed dispatch, verifies exactly
one new COM identity while preserving the original collection entries, and
verifies `Dimension.GetRelated` against the requested native line. The same
checks apply if pywin32 returns the default numeric value. The SE2021 length
and curve-length type codes are 1 and 12. Native status code 3 is driving
and 4 is driven. `Dimension.UnitsType` and the existing unit helpers classify
the raw value. A supported length measures in metres. The Draft annotation
implementation provided marshaling examples and continues to operate on sheets.
[Siemens AddLength](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgeFrameworkSupport~Dimensions~AddLength.html) · [Siemens GetRelated](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgeFrameworkSupport~Dimension~GetRelated.html)

If a native call was attempted and creation, naming or verification fails, the
reply includes `status="partial"`, `stage`, and mutation evidence.
`dimension_added=null` means the collection change could not be established.
Stop and inspect the actual profile. An attempted native write can remain in
the document.

### Supervised Part4 dimension validation

On SE2021 build 221.00.00.114, the active Part4 contained one unattached
`ProfileSet_1` before Save As. Saving as unconsumed ProfileSets test succeeded, then native
`ProfileSets.Count` reported zero and the retained profile interface failed.
The original unattached profile did not survive the save. connected-profile test saved with its verified 16,000 mm³ solid.
The development server was left running.

### Standalone sketch persistence investigation

The current Ordered sketch creation path calls `PartDocument.ProfileSets.Add()`
and then `ProfileSet.Profiles.Add(ref_plane)`. It places a profile in the
document's profile-set collection and does not create a separate `Sketch`
through `PartDocument.Sketches`. `Profile.End` validates the profile and MCP
keeps it in memory for later feature construction. unconsumed ProfileSets test's observed
Save As loss is consistent with a lifecycle difference for an unattached
profile. The loss does not establish its root cause or rule out other
persistable profile-set workflows.

SE2021 declares `PartDocument.Sketches` separately. The collection interface
`Sketchs` exposes `Add()`, `AddByPlane(ref_plane)`, `AddByPlaneGeometry(...)`
and `AddByPlanarFace(face)`. The `Sketch` interface exposes `Profiles`,
`Profile`, `Parent` and `GetStatusEx`. Siemens illustrates both
`Sketches.Add()` followed by `Sketch.Profiles.Add(ref_plane)` and the
plane-specific constructor. Native ownership and persistence of each route
still need live verification on SE2021.
[Siemens Sketch.Profiles](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Sketch~Profiles.html) · [Siemens Sketchs.AddByPlane](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgePart~Sketchs~AddByPlane.html)

The targeted geometry and constraint readers can reach an Ordered
protrusion's feature-owned `Profile` by model and protrusion index. A read of
connected-profile test confirmed this route after saving. Indexed sketch inspection and
rebinding currently use document-owned `ProfileSets`. Neither traverses
`Sketches.Item` to resolve a Sketch-owned profile. Rebinding also lacks a
feature-owned selector, even when the profile happens to appear in the
document collection.

For a separate supervised implementation, begin with a plane-1 native Sketch
in a fresh Ordered Part. Check `Sketches.Count` before and after the
constructor and resolve the returned native Sketch by identity. Examine
`Sketch.Profile` and `Sketch.Profiles.Count` before deciding whether a
profile must be added. If a valid profile is already present, use it.
Establish its parent identity and keep explicit selectors for
document-profile-set, native-sketch and feature-owned profiles. A profile-set
selector must never silently select a different owner. Initially keep
feature-owned selection read-only.

Qualify the standalone path with a fresh rectangle and native relations.
Record both collection counts, the feature inventory, profile ownership,
geometry, relations and dimensions before saving, after Save As, after
close/reopen, and after reconnect. Compare it with the previously observed
unattached profile-set and feature-owned cases. Require verified native
ownership, exact sketch readback and no duplicate profile before enabling
rebinding or mutations on the persisted Sketch.

### Dimension acceptance after fixture preservation

For an in-session acceptance run, first attach the verified a5 server to the
existing application. Create a fresh disposable Ordered Part. On plane 1,
draw the 40 × 40 mm rectangle, verify four endpoint coincidences and two
relations of each orientation, then keep the profile active without saving
or switching documents. Continue with the dimension and regeneration steps
below using the fresh Part's token. This run isolates dimension behavior
from persistence and does not qualify save/reopen of a standalone sketch.

1. Establish a separately authorized persisted-sketch fixture before a
   controlled restart. Investigate `PartDocument.Sketches` separately from
   `PartDocument.ProfileSets`. The library declares `Sketchs.AddByPlane` and
   `Sketch.Profile`, but persistence and profile ownership under that
   route require qualification on a disposable Part. Preserve unconsumed ProfileSets test
   as evidence and compare any new fixture to its recorded lines and relations.
2. With a verified preserved profile, separately authorize restarting only
   the development MCP, leaving Solid Edge running. Verify a5 and 131 tools.
   Identify the intended Ordered Part and compare the indexed sketch readbacks
   to the pre-restart evidence. If the profile still lives under
   `ProfileSets`, call `se_select_existing_profile` with its exact selection
   and confirm the same geometry, relations, profile count and zero queue
   additions. A different native owner requires a separately qualified
   selection path. No profile can be rebound if Save As removed it.
3. After successful rebinding and separate write authorization, check
   `manage_dialog({})`, `se_identify_active_document({})`,
   `se_get_sketch_geometry(profile_set_index=1)`,
   `se_get_sketch_constraints(profile_set_index=1)`, and
   `sketch_dimension(action="inspect", profile_set_index=1)`. Confirm
   the original four lines, eight relations, no dimensions or bodies, and
   an idle worker with no pending recovery.
4. Call `sketch_dimension(action="add_length", profile_set_index=1,
   profile_index=1, line_index=1, target_token=token, variable_name="Width")`.
   Verify line 1, driving status, a 0.040 m reading, the associated Width
   variable, and unchanged geometry and relations. Repeat the checks with
   `line_index=2` and `variable_name="Height"` only after Width passes.
   The supported dimension operation does not add a centering constraint.
5. In a separately authorized regeneration test, call
   `manage_variable(action="set", name="Width", value=0.050)`, then
   `manage_variable(action="set", name="Height", value=0.030)`, checking
   after each change. Compute width and height from native endpoint bounds.
   Verify 50 × 40 mm after Width and 50 × 30 mm after Height, preservation
   of native relations and dimensions, and report any center movement. Use
   `manage_variable(action="query", pattern="*")` and the sketch readbacks
   to verify values, formula state and driving flags independently. Require
   an explicit operator decision after any unexpected result or partial write.

## Connection preflight

Start Solid Edge manually. Call `manage_connection(action="connect", start_if_needed=false)` and check the returned version and caption. Check the document list before selecting a working copy.

The result includes `activation_attempted`. On failure, `status` is `error` and `error` is a sanitized summary. The `stage` identifies where the failure occurred.

| Stage | Operation |
| --- | --- |
| `attach` | Get a running Solid Edge application proxy. |
| `activation` | Request a proxy through the permitted startup fallback and set it visible. |
| `information_read` | Read the attached application's version, visibility or caption. |

`hresult` contains the original unsigned COM code in hex when available. `effective_hresult` carries a distinct inner code if COM returned a dispatch exception with a nested HRESULT. `attach_error` preserves the first failure if fallback was attempted. Raw exception strings, COM descriptions and tracebacks are omitted from connection diagnostics to protect local data.

Explicit `false` prevents startup fallback. The inherited backend still attempts to set `Application.DisplayAlerts=False` after obtaining the application proxy, so attach-only mode can change application settings. The legacy `true` default (including omission) permits one fallback attempt after typed `MK_E_UNAVAILABLE`. This outcome is consistent with both an absent instance and a running object inaccessible to the current Windows context. Access-denied and other unexpected errors return diagnostics without attempting activation. See [safe recovery](../SECURITY.md#connection-preflight-and-recovery).

## Foreign CAD import (v0.1.2)

`import_file(file_path, target_type=None, template=None)` retains plain
`Documents.Open` when both options are omitted or null. This legacy route can
fail on Solid Edge 2021. Agents should establish native document type and the
template standard before translating STEP and other formats that need a template.
Use explicit requirements first, approved project conventions second, and reliable
context third. Ask a focused question if consequential intent remains ambiguous.
STEP source units and model or body count do not determine the native template.

- `template` is a verified installed template's absolute path. Its native
  extension must match any explicit non-auto type. For example,
  `import_file(file_path="C:/fixtures/block.step", target_type="part", template=verified_template)`,
  where `verified_template` is the actual installed Part template path.
- `target_type` accepts `part`, `assembly`, `sheet_metal`, `draft`, or `auto`.
  A concrete type alone reads the Solid Edge application default when the project's
  required standard permits that default. `auto` uses an explicit template's
  native extension or asks for input. The enum and suffix mapping is Part
  (1, `.par`), Draft (2, `.dft`), Assembly (3, `.asm`) and Sheet Metal (4, `.psm`).
- If units or a specific standard matter and the installed default's standard
  remains uncertain, supply the operator-verified template path. There is no
  `template_system` input. The server checks path readability and native suffix,
  with the actual document type checked after translation. File preflight cannot
  prove template contents, unit settings, or translatability.
- For v0.1.1, the existing explicit-template workaround is
  `open_document(method="with_template", file_path=..., template=...)`.
  Select this route before translating.

The template-aware response reports `status: input_required` and
`import_attempted: false` for unresolved selection, with a reason, message,
supported targets and template extensions. A successful response retains
`status: imported`, `path`, `name` and `type`, and includes the resolved
`template`, `template_source` (`explicit` or `application_default`),
`target_type` and `verification`. For STEP Parts, `verification` checks
design solids and contains their count, aggregate bounds in metres and summed
volume in cubic metres. The caller still compares those measurements against
expected geometry. For STEP-001, the Solid Edge bounding box extended
0.0025 mm beyond the vertex-derived bounds on each side. Use vertex-derived
measurements when checking tight tolerances on this fixture.
[Live validation results](validation.md#v012)

Other type and format combinations report
`verification.status: not_performed` after identity and type readback.

Failures include `stage` (`preflight`, `template_resolution`, `translation`,
`document_information` or `verification`), `reason`, a sanitized `error`,
and flags for attempted translation, possible document existence and
translation success. COM failures preserve the unsigned outer `hresult` in
hex and a distinct `effective_hresult` when available. `status: partial`
means translation was attempted and state needs inspection, including if
translation returned a document but readback failed. Suspend writes and seek
operator authorization to resume. The import operation never automatically
retries, saves, closes or deletes documents.

## Custom tool reference

| Tool | Parameters | Behavior |
| --- | --- | --- |
| `se_identify_active_document` | None | Reads the active document’s name, full path, document type, dirty and read-only flags, and a session-local target token. The same still-active COM document can return the same token. |
| `se_create_edge_round` | `target_token` (string), `edges` (list of edge selectors), `radius` (positive finite number) | Creates an Ordered round on selected edges of a single solid model. Verifies a valid solid, volume change, generated cylindrical faces, and their radii. |
| `se_create_edge_chamfer` | `target_token` (string), `edges` (list of edge selectors), `setback` (positive finite number) | Creates an equal-setback external chamfer on selected edges of a single solid model. Verifies planar generated faces and positive material removal on a valid solid. |
| `se_create_parametric_rectangle` | `target_token` (string), `width`, `height` (positive finite numbers), `width_variable`, `height_variable` (strings), `plane` (default `"XY"`) | Creates a centred Ordered rectangle with named driving dimensions and queues its closed profile. `plane` accepts `"XY"`, `"YZ"`, `"XZ"`, or a one-based reference-plane index. |
| `se_get_sketch_geometry` | `profile_set_index=0`, `protrusion_index=0`, `model_index=1` (integers) | Reads line endpoints, point coordinates, and construction flags in local sketch coordinates. |
| `se_get_sketch_constraints` | `profile_set_index=0`, `protrusion_index=0`, `model_index=1` (integers) | Reads native relation types and participants and dimension names, driving flags, and values. The numerical DOF field returns `null`. |

### Selectors and return values

- An edge selector takes zero-based integer `face_index` and `edge_index`, where the edge is indexed within the selected face. Optional `endpoints` takes two XYZ triples in metres, in either order. The server rejects duplicate physical edges and checks supplied endpoints at a tolerance of 0.0000001 m.
- The two sketch inspectors use the active profile when both selectors are zero. Pass one positive `profile_set_index` to read the first profile in that set, or one positive `protrusion_index` to read the profile of an Ordered extrusion in `model_index`. These selections are one-based and mutually exclusive.
- Rectangle dimension names must be distinct case-insensitively, begin with a letter or underscore, and contain only ASCII letters, digits, or underscores. Use new variable names in the target document.
- Edge operations return `verified` with generated face count and `volume_mm3` on success. A failure returns a stage and `may_have_modified`. Rectangle creation returns `created`, `validation_code`, selector indices, and variable names on success. A failed cleanup can require manual inspection.

### Safe example workflow

Start Solid Edge manually and call `manage_connection(action="connect", start_if_needed=false)`. Create a disposable native Ordered part, then identify the active document. Use the returned token to create an XY rectangle. A generic example is `width=0.100`, `height=0.080`, `width_variable="CouponWidth"`, `height_variable="CouponDepth"`. Inspect the sketch and check `validation_code=0`, then use Tyler’s `create_extrude` on the same connection. Read body bounds and volume to verify the result and extrusion direction. After save and reopen, re-identify the document and select the extrusion profile with the appropriate protrusion index. [Document-targeting requirements](../SECURITY.md)

## SE2021 rectangular pattern exclusion

`create_pattern(method="rectangular_ex")` returns a structured `unsupported: true` response on Solid Edge 2021 before any native pattern constructor is invoked. The response includes the running Solid Edge version and the attempted route. Use the native Solid Edge Rectangular Pattern command if this operation is required. Existing patterns and other Solid Edge version paths retain their existing handling. [Known limitations](known-limitations.md#unsupported-se2021-routes)
