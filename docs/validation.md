# Validation scope

## v0.3.0

[Stable v0.3.0](releases/v0.3.0.md) extends the RC2 modelling implementation with native entry and counterbore neck chamfers and uses the reviewed Docutils 0.23.2 pin. The [readiness review](releases/v0.3.0-readiness.md#stable-build) records the offline suites, dependency scan and earlier RC2 evidence separately.

### Deployed MCP test

The restarted client exposed 140 tools including the updated `create_hole`. On Solid Edge 2021 build 221.00.00.114, the deployed tools created a separate 100 mm cube with a dimensioned base profile. An out-of-bounds request failed in preflight. A valid front-face layout produced one four-hole group with ISO Metric M3 Loose (H14) through holes. Face queries measured four 1.8 mm bore radii and four 2.1 mm entry radii with 45° half angles.

The first center was 25 mm from the left and bottom edges. Increasing the width to 104 mm moved both columns 2 mm left in part coordinates. The test then changed the offsets to 23 and 27 mm and the pitches from 20 by 30 to 24 by 32 mm, one variable at a time. All four cylinders and cones matched the expected centers after each change and after each restoration. The [sketch inspection limitation](native-holes.md#checking-a-hole-group) prevented a direct relation count through the deployed sketch readers.

A separate SE2021 run verified 16 native holes after reopening, including eight counterbores. The test covered all five catalog counterbore subtypes, a manually dimensioned counterbore, independent start and neck opt-outs and a physical M6 thread. Measured removal matched calculated volumes for all eight counterbores. All 174 installed ISO Metric counterbore rows had a 60-degree neck angle and a setback smaller than the radial shoulder.

### Multi-position holes

On a 100 mm cube in SE2021, [edge-driven groups](native-holes.md#edge-driven-mounting-layout) used M3 loose clearance holes with offsets of 25 and 25 mm and pitches of 20 and 30 mm, then M3 counterbores on a separate copy with offsets of 17 and 21 mm and pitches of 22 and 35 mm. After reopening, increasing the width to 104 mm preserved the edge distances. Each of the four driving dimensions was then increased by 1 mm in turn and the centers checked after regeneration. Overlapping and out-of-bounds inputs failed before placement.

On SE2021 build 221.00.00.114, seven disposable parts reopened with one native hole group each, covering 27 positions across regular, counterbored, countersunk, pointed, tapered and tapped holes, including a physical thread group. The tests verified member status, placement, bore data and hidden profiles. A reverse-direction part combined two single holes and two groups with seven bores in total.

For the [four-point example](native-holes.md#multiple-positions), six position links drove the two pitches. The measured layout changed from 20 by 20 to 24 by 26 mm. A single diameter edit changed all four bores from 3.4 to 3.5 mm. All eight cylindrical faces matched the expected centers and radii after reopening and again after restoration. The changed diameter was a temporary test override.

## v0.3.0rc2

The [pre-release review](releases/v0.3.0-readiness.md) covers the RC2 live tests, compatibility replay and separate dependency update. The [hole guide](native-holes.md) distinguishes catalog coverage from live geometry checks.

## v0.3.0rc1

See the [local candidate notes](releases/v0.3.0rc1.md) for the frozen scope and candidate checks.

## v0.3.0 development evidence

[Native Hole regression](native-hole-validation.md) covers the development source before RC1. The test record separates full-server geometry checks, failure injection, catalog coverage, offline suites and the v0.2.0 compatibility comparison. The development results apply to the source before candidate versioning.

## v0.2.0 release evidence

The [v0.2.0 release](releases/v0.2.0.md) uses the RC6 modelling code and Windows dependency pins. RC6 passed a fresh live regression on Solid Edge 2021 build 221.00.00.114. The notched plate passed 23 measured states and 402 geometry selections. The disc passed 19 states and 381 selections. Both parts passed two save and reopen cycles. All 30 links and 28 edits or restorations matched the expected results. Independent checks of geometry, mass properties and variable tables agreed with Stage 7 and RC1 within tolerance.

RC6 passed 3,844 standard tests with 77 skipped and 3,909 tests with 12 skipped using the SE2021 reference. These are alternative runs of overlapping tests. Eight COM audit reports matched their prior baselines. Live qualification covers these two workflows on the stated build.

## v0.2.0 development

[Stage 7 integrated validation](integrated-validation.md) covers linked stock and cutout changes on a notched plate and a disc. Both the changed and restored designs passed save and reopen checks.

[Stage 6 arrangement validation](cutout-arrangements.md) covered 40 source edits and restorations, 61 measured states and 936 geometric selections across three disposable parts. The archived SE2021 suite passed 3,897 tests with 12 skipped. The standard suite passed 3,832 with 77 skipped. All eight COM audit reports matched the baseline.

[Stage 5 cutout validation](multi-profile-cutouts.md) covers finite and through-all cuts, shared dimensions and save/reopen trials.

See [geometric selection](geometric-selection.md), [native parametric polygons](parametric-polygons.md), [parametric circles](parametric-circles.md) and [dimensional dependencies](dimension-links.md) for scoped results and limitations.

## v0.1.2

### Offline regression and interface

On Windows with pinned CPython 3.13.18, the offline run passed 71 custom
tests (35 new mocked import cases) and 2,894 inherited unit tests. It
skipped 75 inherited cases. Integration and manual tests were outside
the run.

An offline MCP client compared the v0.1.1 and v0.1.2 registrations.
Both expose 125 tools, 40 resources, 15 resource templates and four prompts.
The only tool changes are updated `import_file` help and two optional,
nullable inputs, `target_type` and `template`. Initialize instructions and
the workflow guide add template selection and partial-result guidance.

### Supervised live STEP Part import

The implementation at `825bbc00609ea6264da9b97b46ef6d9ebba00c2d` was tested
on Solid Edge 2021 Community Edition build `221.00.00.114`. The development
checkout revision and configured interpreter were checked. Direct runtime
revision attestation remains unverified.

- `target_type="auto"` with no template returned `input_required` and
  `import_attempted=false`. The document list remained empty.
- An explicit installed ISO Metric Part template imported the fixture as
  a native Part and reported `template_source="explicit"`.
- Supplying only `target_type="part"` resolved the configured ISO Metric
  Part template and imported a fresh fixture copy as a native Part with
  `template_source="application_default"`.

Both translations completed and returned a verified design solid. Independent
queries measured the geometry below. Extent tolerance was ±0.001 mm per axis
and volume tolerance was ±0.01 mm³.

| Measurement | Explicit template | Application default |
| --- | --- | --- |
| Design solids | 1 | 1 |
| Planar faces | 6 | 6 |
| Distinct edges | 12 | 12 |
| Vertex-derived bounds (mm) | (0, 0, 0) to (30, 20, 10) | (0, 0, 0) to (30, 20, 10) |
| Independently measured volume (mm³) | 5999.999999999999 | 6000.0 |

The eight vertices matched the fixture in both imports. Solid Edge's reported
bounding box extended 0.0025 mm beyond the vertex-derived bounds on each side,
giving extents of 30.005 × 20.005 × 10.005 mm in both runs. These extents exceed
the ±0.001 mm tolerance. The vertex-derived extents and measured volumes meet
their tolerances.

### Fixture provenance and scope

STEP-001 is an original rectangular solid generated from an empty document
with SolidCraft CLI 0.54.1. The STEP AP242 schema is
`AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }`.
The 9,768-byte source and both disposable import copies matched SHA-256
`7c38343a3403fe8894bd603572bc9e384ea907e18ec68d3172d39823be5f4750`.

The analytical geometry is a 30 × 20 × 10 mm block from the origin with one
closed solid, six planar faces, twelve edges, eight vertices and a volume of
6000 mm³. A fresh SolidCraft readback and an independent Python check of the
STEP shell, vertices and signed volume agreed with these values.

### Supervised private AP214 workflow

A private STEP AP214 model imported successfully as a native Part on Solid
Edge 2021. Passing `target_type="part"` without a template resolved the
configured Part template automatically. The Part was saved in native
format, reopened successfully and integrated as a component in a native
assembly.

Simplify Geometry was enabled during translation. Complete supplier-surface
equivalence remains unverified. The assembly exercise covered component
integration. Native interference checking remains outside the validated scope
and is planned research.

Live template-aware translation evidence covers STEP Part targets.
Translation to Assembly, Draft and Sheet Metal targets, other formats and
other Solid Edge versions remains unverified. Public evidence for the
private workflow is limited to this summary.

## v0.1.1 connection patch

Offline validation on Windows with 64-bit CPython 3.13.18 passed 36 custom tests (24 new) and 2,894 inherited tests. The inherited run skipped 75 cases and deselected 80 integration cases. Offline stdio checks compared the candidate with the approved baseline and verified 125 tool registrations with matching schemas and defaults, 40 resources, 15 resource templates and four prompts.

Live validation through `solidedge-dev` verified successful attachment to Solid Edge 2021 Community Edition build `221.00.00.114` with `start_if_needed=false`. The validation recorded `connected=true` and `activation_attempted=false`, and discovered 125 tools.

Startup fallback is covered by mocks and remains unverified live. The live negative attach-only test and new geometry and persistence tests were outside this run. The original native exception remains unresolved.

## Native parametric solid acceptance

On SE2021 Community Edition build 221.00.00.114, a feature-owned profile retained its Width and Height driving dimensions, geometric relations and the `Thickness = Width / 4` dependency across Save As and reopen. Independent variable edits and formula-driven regeneration passed native geometry and topology checks. A separate native standalone Sketch workflow verified save and reopen, centred resizing, extrusion and post-reopen regeneration.

## v0.1.0 live baseline

Live validation used the registered 125-tool MCP server on Solid Edge 2021, build `221.00.00.114`. These results summarize the measured response records. Rectangle body measurements are expressed relative to their original fixture to avoid publishing project-specific geometry. The recorded live results below are from the original fixture. The generic 100 × 80 × 6 mm coupon in the public harness has yet to be run live.

| Live case | Measured result |
| --- | --- |
| Native Ordered round | Returned `verified`, created one cylindrical face, and measured a 3.000 mm radius. Solid volume increased by 115.885 mm³ on the inside round. |
| Native Ordered external chamfers | Returned `verified` for five selected edges, generated five planar faces, and removed 37.500 mm³. The expected 36-edge signature persisted after save and reopen. The exact aggregate comparison differed only in the last reported digits of the volume values. The standalone volume changed from 41,118.384991765386 to 41,118.38499176539 mm³ (about 7 × 10⁻¹² mm³), and the body volume differed by the same floating-point scale. Bounds, feature list, modeling mode, face data, and edge data compared equal. |
| Centred XY profile | Returned validation code `0`. The inspectors read four outline lines, a construction diagonal, a fixed origin point, seven keypoint coincidences, two horizontal relations, two vertical relations, one fix relation, and two driving dimensions. |
| Positive extrusion and independent edits | The solid was centred in XY, with its bottom face at Z = 0 and its upper face at positive Z. Width-only and depth-only edits each measured a selected-axis and volume ratio of 1.0285714, with the other dimensions unchanged. The thickness-only edit measured a Z extent and volume ratio of 1.25, with the XY bounds unchanged. Every restore recovered the original bounds and volume. |
| Native persistence | Reopened the saved Ordered part, identified its live target again, and repeated all three edit-and-restore trials. Both inspectors recovered the same geometry and relations using the protrusion selector. |

## Tested and untested behavior

- The six custom tools were exercised across the cases above. The inherited connection, document operations, variable edits, body queries, and extrusion supported those workflows. The 125-tool count is the registered surface, and does not imply live verification of all inherited tools.
- No new live validation covers alternative planes, arbitrary imported or multi-body parts, Synchronous modeling, other Solid Edge releases, or other Python versions.
- The profile interface does not expose a numerical solver DOF count. Closed-profile code `0` establishes profile validation.
- Topology indices can change after a geometry edit. Edge verification checks valid solid geometry and feature-specific properties. Review [targeting and failure handling](../SECURITY.md) before saving a result.
- One standalone harness attempt hit an MCP response serialization error. Another failed to attach to a running Solid Edge process. The successful live geometry and persistence validation used the registered MCP server in the interactive desktop session.

## v0.1.4 release scope

The supervised SE2021 check verified structured rejection of rectangular feature pattern creation before native dispatch and confirmed that document state and geometry were preserved. SE2021-020 remains unresolved and deferred to v0.2. The Ground relation readback preserved the original native relation enum and solved status. See [known limitations](known-limitations.md) for additional scope and untested variants.
