# Native parametric polygons

The development tool `se_create_parametric_polygon` creates one closed line loop on an Ordered Part reference plane. Its profile is queued in the same MCP session for `create_extrude`. Use the separate persistent Sketch tools for standalone sketches.

## Example

Identify the writable foreground Part with `se_identify_active_document` and substitute its current token. Supply local sketch coordinates in metres, in boundary order. The first point stays fixed. The last edge returns to that point automatically.

```json
{
  "target_token": "<current token>",
  "plane": "XY",
  "vertices": [[0,0],[0.040,0],[0.040,0.030],[0.033,0.030],[0.033,0.006],[0,0.006]],
  "drivers": [
    {"edge":1,"axis":"x","name":"OverallWidth"},
    {"edge":2,"axis":"y","name":"OverallHeight"},
    {"edge":3,"axis":"x","name":"WallWidth"},
    {"edge":6,"axis":"y","name":"FootHeight"}
  ]
}
```

Edge numbers start at 1. Edge 3 goes left by 7 mm, so its driving length is positive 0.007 m. Edges 4 and 5 close the two axes. This L-section has independent wall and foot dimensions. A 10 mm extrusion should have volume 4,080 mm³.

## Choosing dimensions

- Give each nonzero horizontal or vertical component a distinct unused variable name, leaving exactly one component unnamed per axis. The two signed sums around the loop must each be zero. Those equations determine the two omitted components. A purely orthogonal n-sided profile takes n − 2 drivers.
- Inclined edges use two construction legs, horizontal first and vertical second. Drive the absolute component lengths on those legs. The perimeter stays a single physical edge per side. Inclination may change when a driver changes. There are no automatic equality, symmetry or angle dependencies.
- The planner reuses the integrated Zach-derived `plan_profile` and `signed_area` functions. It preserves winding and input numbering. The writer retains native line references for keypoint, horizontal, vertical and driving dimension operations. Existing `draw_profile` and centred rectangle workflows remain available.
- Supply 3–128 vertices. Exclude arcs, repeated closing points, collinear neighbours, crossings, touches, overlapping edges and near-zero components within the planner tolerance of 0.0001 mm. Use XY, YZ, XZ or a 1-based reference plane index. Coordinates are local to the plane.

## Verification and recovery

Start with an empty profile queue. Exclude concurrent edits and document switches. Check for created status and validation code zero, then inspect the returned geometry, native relations, dimensions and signed area. The returned `geometry.perimeter_indices` maps each input edge in order to its 1-based native line index. `geometry.construction_indices` lists the legs in boundary order, horizontal then vertical for each incline. These indices describe this readback only. Reinspect after edits or reopening. Only a verified profile is queued. A nonzero end code always stops the operation. If creation fails after native calls have begun, inspect the document for a partial profile before further actions. The tool restores its previous sketch manager selection and leaves native evidence available. Do not retry blindly.

After extrusion, use `se_get_sketch_geometry` and `se_get_sketch_constraints` with `protrusion_index=1` for the first Ordered protrusion. Check feature health and measured solid geometry after each edit. The profile interface supplies no numerical solver degree-of-freedom count. Arbitrary future edits can collapse or invert a profile. Validate the intended edit range separately.

## Validation on Solid Edge 2021 build 221.00.00.114

Seven counterclockwise XY profiles passed on fresh ISO Metric Ordered Parts. Each returned zero from native profile validation and produced one healthy, single-shell solid. Each of the 40 named drivers was increased by 0.5 mm independently and restored. At every step the runner checked perimeter and construction geometry, driving dimensions, feature health, volume and surface area against analytical values, and physical edge count and first-edge length multiplicity through the Stage 1 selector. It repeated these checks after saving and again after reopening with a fresh identity. The 101 measurements include the initial solids, 80 edits and restorations, seven saved states and seven reopened states.

| Profile | Sides | Construction legs | Native relations | Drivers | Depth (mm) | Nominal volume (mm³) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rectangle | 4 | 0 | 9 | 2 | 10 | 10,000 |
| L | 6 | 0 | 13 | 4 | 10 | 4,080 |
| U | 8 | 0 | 17 | 6 | 10 | 5,760 |
| Step | 8 | 0 | 17 | 6 | 10 | 8,150 |
| Clipped octagon | 8 | 8 | 33 | 10 | 48 | 84,566.626338 |
| Trapezoid | 4 | 4 | 17 | 4 | 10 | 6,200 |
| Irregular concave polygon | 5 | 10 | 31 | 8 | 10 | 8,800 |

The first octagon check stopped before extrusion because Solid Edge enumerated the construction legs first. Independent inspection found all 16 directed lines with exact coordinates and correct construction flags. The corrected verifier matches each planned line uniquely by its directed endpoints and construction flag within 10⁻⁹ m. Evidence review separately matched every relation type and participant keypoint against the planned connectivity through reopening.

Live coverage is limited to these profiles and edit ranges. Clockwise winding has offline coverage. Other planes, maximum vertex counts and general solver behaviour remain unqualified.

The standard offline suite passed 3,630 tests with 77 skipped. With archived SE2021 type library data it passed 3,695 with 12 skipped. The candidate adds one tool to the Stage 1 inventory. All prior input schemas, 41 resources and 15 resource templates were unchanged. Eight inherited audit reports matched Stage 1, including 18 previously recorded receiver findings. Release and deployment remain separate.
