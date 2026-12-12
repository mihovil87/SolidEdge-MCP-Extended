# Native parametric circles

The development tool `se_create_parametric_circle` creates one closed circular profile in a writable Ordered Part. It queues the verified profile for `create_extrude` in the same MCP session. The underlying geometry is an ordinary sketch circle. For a native Hole feature use the separate Hole workflow.

## Example

Identify the foreground part with `se_identify_active_document` and substitute its current token. Start with an empty profile queue. This example creates a 12 mm diameter circle at local sketch coordinates (22, 14) mm. All tool lengths are in metres.

```json
{
  "target_token": "<current token>",
  "plane": "XY",
  "diameter": 0.012,
  "diameter_variable": "ProfileDiameter",
  "center_x": 0.022,
  "center_y": 0.014,
  "x_variable": "CentreX",
  "y_variable": "CentreY"
}
```

- Supply a distinct unused name for the diameter and each nonzero offset. Names use ASCII letters, digits and underscores and cannot begin with a digit. Radius and nonzero offset magnitudes must exceed 0.0001 mm.
- Both coordinates default to zero. Omit the variable name for a zero coordinate. The centre is fixed at the origin if both are zero. With one nonzero coordinate the centre can move only along that axis.
- Use signed coordinates at creation. Native offset dimensions are **positive lengths**. Starting at X = −18 mm and increasing its length to 20 mm moves the centre to X = −20 mm. Keep lengths positive. Crossing the origin or changing a fixed coordinate requires a different constraint layout.
- One or two horizontal and vertical construction segments locate an offset centre from the fixed origin. A keypoint relation connects the final endpoint to the circle centre. The named native diameter dimension drives the size independently.

## Verification and recovery

Check for created status and validation code zero. The tool verifies a single physical circle, construction geometry, relation participants and named driving dimensions before queuing. The geometry result includes `circles` with 1-based indices, local centres and radii in metres. The existing `se_get_sketch_geometry` and `se_get_sketch_constraints` inspectors expose circles and their relation participants. After extrusion, supply the correct 1-based `protrusion_index` to inspect the consumed profile.

Exclude concurrent edits and document switches. The shared polygon and circle guard rejects stale targets, name collisions and occupied queues. If native creation starts and verification fails, the tool restores the previous manager selection and reports recovery required. Inspect the part for partial geometry before proceeding. No automatic document cleanup or retry occurs.

## Live validation on Solid Edge 2021 build 221.00.00.114

Six fresh ISO Metric Ordered Parts used XY profiles and 10 mm finite protrusions in the reverse direction. Each named dimension increased by 2 mm independently and returned to its original value. The trials checked native geometry and relation participants, driver names and values, feature health, one solid shell, centroid, surface area and volume. Stage 1 independently located the cylindrical face and both circular edges after each change. Each fixture was saved, closed and reopened with a fresh identity, measured again and closed cleanly.

| Centre (mm) | Diameter (mm) | Drivers | Nominal volume (mm³) |
| --- | ---: | ---: | ---: |
| (0, 0) | 16 | 1 | 2,010.619 |
| (22, 14) | 12 | 3 | 1,130.973 |
| (−18, −11) | 14 | 3 | 1,539.380 |
| (−20, 0) | 10 | 2 | 785.398 |
| (0, 25) | 8 | 2 | 502.655 |
| (15, −12) | 6 | 3 | 282.743 |

The six cases covered 14 drivers, 28 changes and restorations, 46 solid measurements and 138 unique geometry selections. Live coverage is limited to these XY profiles and edit ranges. YZ, XZ and indexed reference planes are accepted inputs with no Stage 3 live qualification. Shared expressions and multiple circular profiles remain separate roadmap stages.

The standard offline suite passed 3,663 tests with 77 skipped. With archived SE2021 type library data it passed 3,728 with 12 skipped. The candidate adds one tool and preserves all 136 previous input schemas, 41 resources and 15 resource templates. The eight inherited audit reports matched Stage 1, including 18 known receiver findings.

The Stage 2 octagon also passed all ten driver trials and 23 solid measurements through the shared profile guard on this build.
