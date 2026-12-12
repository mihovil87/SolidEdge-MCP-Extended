# Parametric cutout arrangements

`se_create_cutout_arrangement` creates one Ordered extruded cutout from constrained circles. It reuses the [multi-profile cut](multi-profile-cutouts.md) and [length links](dimension-links.md). The SE2021-020 native rectangular Pattern guard remains in effect. The resulting feature has neither Pattern instances nor Hole metadata.

## Preview a mounting grid

Start with an editable Ordered Part, one solid model, an empty profile queue and a verified entry plane. In this example a 60 × 60 mm plate extends 12 mm from XY towards negative Z. Obtain a fresh token with `se_identify_active_document`. All lengths are in metres.

```json
{
  "target_token": "replace_with_active_token",
  "layout": {"kind": "rectangular", "columns": 3, "rows": 2, "pitch_x": 0.016, "pitch_y": 0.020},
  "prefix": "Array",
  "diameter": 0.004,
  "plane": "XY",
  "direction": "Reverse",
  "termination": "through_all",
  "material_thickness": 0.012,
  "action": "preview"
}
```

Preview is the default. Check `centers_m`, `values_m`, `links` and `planned_removed_mm3`. The two rows lie at Y = ±10 mm, each with X = −16, 0 and +16 mm. Confirm every circle lies fully in uniform material along the chosen direction. Preview validates the request and document but cannot prove material coverage. To create, submit the same request with `action` set to `create` and a current token.

| Layout | Parameters | Independent spacing controls with prefix Array |
| --- | --- | --- |
| linear | axis x or y, count 2–32, pitch | ArrayPitch |
| rectangular | columns and rows each ≥2, product ≤32, pitch_x, pitch_y | ArrayPitchX, ArrayPitchY |
| circular | count 3–32, radius, optional start_angle_deg in [0, 360) | ArrayRadius |

All layouts are centred on the sketch origin. Rings advance counterclockwise from local +X by equal angles. Count, orientation and coordinate signs are fixed at creation. Use explicit Stage 5 profiles for other placements. Choose an unused prefix of up to 24 ASCII letters, digits or underscores starting with a letter. Touching, overlapping and near-degenerate loops are rejected.

The first circle drives `ArrayDiameter`. Other diameters and nonzero offset lengths follow generated formulas. Zero coordinates stay on axis. For finite cuts supply `depth` strictly inside the material thickness. The tool names that dimension `ArrayDepth`. Omit depth for through-all. For a half-depth pocket, use `se_link_dimension` to preview and apply `BodyDepth / 2` when the two lengths already agree with the formula.

Circular projections use integer ratios with denominator ≤999999. The compiler checks the starting offset within the Stage 4 length tolerance and relative factor error ≤1e−8. Generated multiply/divide combinations use newly created independent masters. The public link grammar remains unchanged. Edit only independent sources and verify geometry after each change. Large edits can cause overlaps or breakout.

Creation checks profile geometry, feature identity, termination and material removal, then reads back formulas, values, feature status and volume after regeneration. On a partial write, stop and inspect the active document. The tool does not retry, reverse direction, roll back, save or close it.

## Development validation

Solid Edge 2021 build 221.00.00.114, ISO Metric Ordered Parts, XY entry and Reverse direction. The fixtures used 4 mm circles and the plate above.

| Case | Source edits in mm, each restored independently | Initial removal in mm³ |
| --- | --- | ---: |
| Four linear X pockets | Pitch 12 → 14, diameter 4 → 5, plate 12 → 14 with depth 6 → 7 | 301.593 |
| Three columns by two rows, through-all | X pitch 16 → 18, Y pitch 20 → 22, diameter 4 → 5, plate 12 → 14 | 904.779 |
| Six through-cuts at 60° intervals | Radius 18 → 20, diameter 4 → 5, plate 12 → 14 | 904.779 |

Each case repeated the edits after reopening and completed two save and reopen cycles. Checks covered a single solid shell, feature history and status, analytical volume and surface area, named dimensions, every cylinder and both circular edges. The fixtures do not qualify every count, angle, plane, stock shape or numerical sketch degree of freedom.
