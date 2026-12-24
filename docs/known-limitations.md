# Known limitations

## v0.3.0 scope

The [native Hole extension](native-holes.md) targets a writable, single-model Ordered Part. It uses the active document. Check the target and place the reference plane at the intended entry surface. Avoid switching documents while a tool runs. A healthy feature and a net volume decrease alone cannot establish full recess depth, edge clearance or machining suitability.

- A shared diameter can change while the original Size and Fit labels persist after reopening. Verify the [actual bore against the catalog](native-holes.md#driving-dimensions) after editing.
- Catalog lookup covers ISO Metric simple holes and recesses, plus metric M threads in the seven listed SE2021 workbooks. A size match does not establish fit, tolerances or suitability. Pipe and specialty threads, external threads and custom catalog locations are outside this scope.
- The extended route supports finite and selected through-all cases. It does not add body selection, assembly features, Synchronous operations, mixed hole treatments or general feature patterns. Grouped holes use UserDefinedPatterns.AddByProfiles. The SE2021 rectangular Pattern guard remains in effect. Existing legacy methods keep their prior behavior.
- **Grouped-hole inspection.** On Solid Edge 2021, `se_get_sketch_constraints` and `se_get_sketch_geometry` can return empty lists for a grouped placement. An empty list cannot establish whether the group is constrained. The four offsets and pitches are available through the [returned variables and face measurements](native-holes.md#checking-a-hole-group).
- Driving lengths use positive magnitudes. Zero offsets stay on their axes. Position changes were measured on the tested profiles. No numerical solver freedom count was obtained.
- A failed call can leave a profile, HoleData or a Hole. Inspect the part before retrying. [Recovery tests](native-hole-validation.md) include a zero-volume-change failure that still modified the tree.

## Stable v0.2.0 scope

The [release](releases/v0.2.0.md) registers 140 tools. The [integrated workflows](integrated-validation.md) cover selected Ordered Parts. SE2021-020 remains excluded and the following stable limitations still apply unless a narrower case has separate evidence.

## Historical fixture differences

[Issue 1](https://github.com/mihovil87/SolidEdge-MCP-Extended/issues/1) remains open. FIX-002 and FIX-003 differ from the historical reference files by trailing zero bytes. The release review accepted this documented discrepancy for v0.2.0 and retained the original references. The cause and native functional equivalence remain unverified. The RC6 trials used new disposable parts.

## v0.1.4 baseline

The release scope is based on evidence from Solid Edge 2021 Community Edition build 221.00.00.114. Version 0.1.4 registers 134 tools. Live acceptance covers selected operations and argument combinations. Each other registered route needs its own evidence.

The classifications below distinguish an observed defect, a compatibility exclusion, a successful but limited workflow, and a route whose behavior remains untested. The final v0.1.4rc3 candidate passed the targeted live rejection check on build 221.00.00.114. The guard returned unsupported before native pattern dispatch. The existing seed, geometry, topology, volume and document state remained unchanged.

## Confirmed defects and unresolved observations

| Classification | Issue or evidence | Effect and practical workaround | Follow-up |
| --- | --- | --- | --- |
| Confirmed defect, deferred | SE2021-020, RC1 batch 06 and rc2 targeted retest | SE2021 native AddByRectangular returned E_FAIL after the verified seed and still failed after typed binding. The tool now refuses this rectangular route before native construction on SE2021. Use the Solid Edge UI if a rectangular feature pattern is required. | v0.2 investigation. The underlying defect is open |
| Confirmed diagnostic defects | SE2021-001, -003, -004 | Empty or transitioning foreground identity may return generic E_FAIL, feature diagnostics can report NoneType on empty models, and some client surfaces do not expose the running handshake. Check inventory first, obtain a fresh token before writes, and use the desktop handshake for version provenance. | Future diagnostics work, unscheduled |
| Confirmed template lookup defect | SE2021-002 | The Draft default getter can expose a Part path. Check document type and suffix and use an explicit installed native template where the intended route supports it. | Deployment maintenance; native Draft creation using that default is unqualified |
| Confirmed conditional persistence loss | SE2021-017, unconsumed ProfileSets test | One unconsumed ProfileSets sketch disappeared after Save As. The original cause is unknown. Use the qualified native standalone Sketch workflow for persistent Ordered sketches, or validate the profile after save and reopen. A consumed feature-owned profile test profile and the native native standalone Sketch test sketch both persisted in the tested scenarios. | v0.2 lifecycle investigation if required |
| Observed native validation ambiguity | SE2021-008 | Profile.End returned −103 on both coordinate-connected rectangles and potentially invalid profiles. A known rectangle still produced a valid solid. Explicit endpoint coincidences produced code 0 on the tested rectangles. Inspect native geometry, relation attachment and independent final body readback. | Future diagnostic and solver work |
| Observed, cause unknown | SE2021-016, native standalone Sketch test | The fixed origin point's construction flag changed from true before validation/save to false afterward. The fix relation, origin and centred resizing persisted. Preserve the observed flag and verify actual geometry. | Future investigation; no repair required for the accepted fixture |
| Observed, cause unknown | native standalone Sketch test standalone persistence | One file changed from 163,840 to 162,304 bytes with the same recorded write time. No pre-close digest was available for that transition. Subsequent saved-solid checkpoints used SHA-256 and matched across reopen. Use size and digest at each checkpoint. | Investigate if reproduced with hash evidence |
| Observed, cause unknown | RC1 closeout, active-document E_FAIL | An immediate identity read after close failed, then succeeded later on another document. Verify close against inventory and saved-file checkpoints. Open the verified file independently and require fresh identity before writes. | Future diagnostic work |
| Resolved cases retained as evidence | SE2021-016, -018, -019, -021 | Centred persistent geometry, equality-based native COM identity, supervised solid workflow, and Ground label were accepted for the tested routes. Ground readback preserves raw code 1959028688 and solved status 1. | Other relation families and solver details remain separate |

## Unsupported SE2021 routes

- The rectangular feature pattern route `create_pattern(method="rectangular_ex")` is excluded from the v0.1.4 SE2021 support scope. The native command in Solid Edge is the practical alternative. No automatic substitute is used.
- Native Assembly `query_component(property="interference")` is an unsupported MCP route. The current binding cannot obtain the required COM out parameters. Use Solid Edge's native Check Interference command. Bounding boxes can screen for separation or possible overlap.
- The active-command member is unavailable on the installed Application interface. Use the desktop UI to inspect a command.
- Confirmed unavailable receiver routes include explicit multi-body swept cutout and multi-body Ordered/Synchronous slot. Their guarded rejection must preserve document geometry. Other receiver routes remain qualified only to the extent described below.
- Name-only flags outside the receiver list include configured Part drawing views, protrusion/cutout conversion, synchronous flange deduction, thin-wall options, and include-region faces. The installed declarations do not establish the requested binding. Use a documented supported path or the native UI as appropriate. Substitutes can change association or feature semantics.

## Partially supported and untested capabilities

| Area | Qualified subset | Coverage that remains open |
| --- | --- | --- |
| Ordered sketch and dimensions | Rectangular native Sketch persistence, Width/Height dimensions and centred geometry on native standalone Sketch test; specific ProfileSets and consumed profiles on feature-owned profile test (SE2021-011 to -014, -016, -018) | Arbitrary owner hierarchies, other dimension families, numerical DOF and constructor-return representation in live replies. Existing issue history preserves these distinctions |
| Parametric Parts | Finite Normal extrusion and tested cutouts, native Width/Height/Thickness regeneration, and the feature-owned profile test formula after reopen | Other extent, direction, multi-body and Synchronous routes are individually untested unless the matrix says otherwise |
| Edge features and Hole | One selected-edge 1 mm round, one equal chamfer, and a 2 mm through-all native Hole versus legacy circular ExtrudedCutout control | Counterbore, countersink, thread data, other Hole options, individual HoleData fields and saved native Hole persistence |
| Assembly | Native empty Assembly creation and Save As, one resolved Part at the origin and solved automatic Ground | Second occurrence, positioning, planar relationships, populated persistence and other relation families remain untested. Interference is explicitly unsupported as described above |
| File exchange | Earlier supervised AP214/AP242 Part import in the recorded template modes and any exact exchange scope in the validation evidence | Different template modes, broader formats, alternate STEP/STL arguments and unmeasured release-specific routes. A response alone does not establish output units or round-trip equivalence |
| Sheet Metal, Draft and advanced features | Offline dispatch and type-library checks where documented | Live coverage for advanced Sheet Metal, Draft associations and drawings, multi-body features, advanced surfacing and many inherited tool variants remains untested. See the matrix before treating a registered route as supported |

The [roadmap](roadmap.md) distinguishes stable features, the current development freeze and later targets.

## Additional diagnostic limits

SE2021-005 and SE2021-006 concern static plane maps and inconsistent labels. Measure actual geometry and direction before choosing a plane or trusting a displayed name. SE2021-007 distinguishes model count from actual body and shell counts. SE2021-009 distinguishes raw variable collection size from visible query results. SE2021-010 and SE2021-015 record the lack of numerical solver DOF and the narrower evidence from individual native relations and driving dimensions. None of these readbacks proves a sketch fully constrained. See the [development issue register](se2021-development-issues.json).

## Outstanding COM receiver findings

The SE2021 audit retains **18 receiver findings**. The historic rectangular fallback finding is separate and is now covered by the SE2021 compatibility exclusion. Receiver evidence is static or mock-qualified unless the regression matrix records a live result. The audit numbers link back to the original inventory.

| Audit entries | Pending receiver or route |
| --- | --- |
| 1 | Assembly component suppression |
| 2 | PLMXML export through the concrete document proxy |
| 3 | Multi-body swept cutout |
| 4–6 | Thin-wall extrusion, loft and sweep |
| 7–10 | Four helix thin-wall paths: finite base, synchronous finite base, from/to and synchronous from/to |
| 12–14 | Mirrored-file save, associative midplane, thin-wall revolve |
| 15–16 | Advanced Sheet Metal contour-flange and deduction bend |
| 17–18 | Ordered and synchronous multi-body slot |
| 19 | Curve-based extruded surface |

For unavailable members, prefer a specifically qualified native UI workflow where practical. In particular, hiding a component has different semantics from suppression, and a single-body cut cannot substitute for explicit multi-body targeting. PLMXML interface exposure remains unresolved.

## Evidence references

- [Compatibility and measurements](validation.md), [COM audit](se2021-com-audit.md), and [SE2021 conformance and receiver triage](se2021-com-conformance.md).
