# Multi-profile Ordered cutouts

The development tool `se_create_multi_profile_cutout` submits two to 32 explicitly located circles or straight-sided polygons in one native Ordered ExtrudedCutout. This workflow uses the existing finite and through-all multi-profile COM methods. It does not create Hole or pattern features.

## Example request

The following request assumes a writable single-solid Ordered Part with an XY entry plane, 12 mm of material in the reverse direction and sufficient clearance around both circles. Identify the foreground part and substitute its current token.

```json
{
  "target_token": "<current token>",
  "plane": "XY",
  "direction": "Reverse",
  "termination": "finite",
  "material_thickness": 0.012,
  "depth": 0.006,
  "depth_variable": "PocketDepth",
  "sections": [
    {"kind":"circle","center":[-0.015,0],"diameter":0.004,"diameter_variable":"MountDia1","x_variable":"MountX1"},
    {"kind":"circle","center":[0.015,0],"diameter":0.004,"diameter_variable":"MountDia2","x_variable":"MountX2"}
  ]
}
```

All input lengths are local sketch metres. For `through_all`, omit both depth fields. Use `Normal` or `Reverse` explicitly. The plane can be XY, YZ, XZ or a 1-based reference plane index. Use a unique unused name for every driver. Circle sections follow the [centre offset rules](parametric-circles.md). A polygon section supplies `kind` set to `polygon`, `vertices` and `drivers` following the [polygon rules](parametric-polygons.md).

Start with an empty profile queue. Select disjoint loops with no touching, overlap or nesting. The writer constrains all loops in a single profile set and closes it once. It verifies the complete collection of physical circles and segments, excluding construction geometry. It passes the resulting native parent profiles together in one feature call. The result distinguishes requested loops (`profile_count`) from native parents (`native_profile_count`). For a finite cut keep depth below material thickness and use a distinct depth value so the native dimension can be identified unambiguously. Once a cut has been verified, [link equal dimension values](dimension-links.md) through separate supervised operations.

## Material verification and recovery

Independently verify entry plane, direction, uniform thickness and full engagement of each section before calling. The tool relies on the supplied thickness. It cannot infer stock coverage from the section coordinates. The expected removal is the sum of profile areas multiplied by finite depth or full material thickness. The tool checks the new feature identity, status, termination and measured volume change. A successful response reports expected and measured removal in cubic millimetres. Confirm individual surfaces and feature health after every edit.

A native failure or a failed postcondition may leave profiles or a feature in the document. Stop, preserve the current part and inspect it before further work. No automatic direction reversal, retry, save, close or rollback is performed.

## Validation on Solid Edge 2021 build 221.00.00.114

The isolated development build used fresh 60 × 60 × 12 mm ISO Metric Ordered plates. All cuts started on XY and ran in the reverse direction. Each case produced one healthy native ExtrudedCutout. The explicit mounting centres were 30 mm apart and the mounting diameter was 4 mm.

| Profiles in one cutout | Termination | Nominal removal (mm³) |
| --- | --- | ---: |
| Four circles at (±15, ±15) mm | Finite, 6 mm | 301.592895 |
| Four circles plus a central Ø16 mm circle | Through all | 3,015.928947 |
| Two circles at (±15, 0) mm plus a centred 16 × 8 mm rectangle | Finite, 6 mm | 918.796447 |

Each mounting diameter followed a common driver. A 30 mm pitch variable controlled the mounting offsets. Both finite depths followed half the plate thickness. Each case changed and restored pitch, mounting diameter and plate thickness separately. The through case also changed the central diameter. The mixed case changed the rectangle width from 16 to 18 mm. Its first corner remained fixed at (−8, −4) mm, so the opposite X boundary moved from +8 to +10 mm. Each sweep ran again after reopening. A second save and reopen verified the restored formulas and geometry.

Verification covered feature status and termination, one solid shell, the variable table, analytical volume and surface area, cylindrical faces, entry and exit or floor circles, and both sets of rectangular edges. The three cases comprised 27 links, 44 source edits including restorations, 65 solid measurements including three stock measurements, and 854 independent geometric selections. Live coverage is limited to the tested planes, direction, geometry, terminations and edit ranges.

### Why material removal is checked

An early trial supplied four separately created profile sets. Solid Edge reported a healthy finite feature but removed only 75.398224 mm³, one quarter of the intended volume. The corrected workflow uses the shared profile set described above and decodes the status code from either scalar or paired COM results. A five-opening plate also exposed a planar sampling limitation in the geometry selector. The reader now checks nine candidate points and still requires a verified on-face sample and consistent normal.

The standard offline suite passed 3,788 tests with 77 skipped. With archived SE2021 type library data it passed 3,853 tests with 12 skipped. The candidate preserves the previous 138 input schemas, 41 resources and 15 resource templates. Eight inherited audit reports matched Stage 1, including 18 known receiver findings.
