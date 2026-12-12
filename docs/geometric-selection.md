# Geometric selection in v0.2.0 development

The development entry point adds the read-only `se_find_geometry` tool. Its 135 tools include the 134 stable input schemas. The resource and template inventories remain at 41 and 15. The stable v0.1.4 installation remains separate.

## Find a straight edge

Attach to the running Solid Edge session. Identify the active document with `se_identify_active_document` and supply its fresh token. This example targets the upper front edge of a centred 40 × 40 mm block extruded from z = 0 to 10 mm.

```json
{
  "request": {
    "target_token": "<fresh document token>",
    "body_index": 0,
    "frame": "part",
    "unit": "mm",
    "angle_unit": "deg",
    "distance_tolerance": 0.001,
    "angle_tolerance": 0.01,
    "predicate": {
      "kind": "line",
      "endpoints": [[-20, -20, 10], [20, -20, 10]],
      "length": 40
    }
  }
}
```

Use one identified, single-solid Ordered Part. Provide finite positive distance and angle tolerances. The angle must be below 90 degrees. Supported units are mm or m and deg or rad. Returned geometry and residuals use metres and radians.

| Predicate | Required evidence |
| --- | --- |
| plane | Point on the supporting plane and oriented face normal |
| cylinder | Point on the axis, unsigned axis direction and radius |
| circle | Full circular edge with centre, unsigned axis and radius |
| line | Straight edge with unordered endpoints, length or both |

The circle field is spelled `center`. A plane point specifies location along the normal. It need not fall within the trimmed boundary. The reader checks nine candidate locations in the plane's parameter range. It verifies face sense at a location that Solid Edge confirms lies on the trimmed face. If no candidate is valid, coverage remains unsupported.

## Use results safely

Only a complete scan can return `unique`, `ambiguous` or `no_match`. Count physical edges once even when they have several zero-based [face, edge] paths. For ambiguity add independent criteria. Never pick the first path of an ambiguous result or increase tolerances automatically. Treat invalid requests, stale targets, unsupported reads and native failures as refusals. Input schema violations may fail before tool dispatch.

Paths expire with topology changes. A document token can remain valid during edits. Before an authorized feature operation, recheck the document and body, repeat the predicate, and compare measured endpoints and adjoining faces with the intended geometry. Abort on any change. Supply the selected-edge tool with the fresh token and endpoints in metres. The selector neither changes the UI selection nor authorizes a write. The supervised round case used separate calls, so callers must prevent competing edits.

The reader checks trimmed circular edges for consistency and keeps them in the physical inventory. It excludes them from line and full-circle matches. Direct arc predicates, general splines, multi-body parts and assembly frames are outside this scope. A collection over 2,000 items, a missing verified face sample or incomplete geometry can prevent a result.

## Tested scope

Solid Edge 2021 Community Edition build 221.00.00.114, Python 3.13.18, Windows. The standard suite passed 3,585 tests with 77 skipped. With archived SE2021 declarations it passed 3,650 with 12 skipped. Existing audit findings remain documented. The additional read-only tool preserves the stable schemas.

- Generic block and bore fixtures demonstrated explicit ambiguity, transformed geometry, shared edges, full circles and 90°, 180° and 270° trimmed-edge exclusion. The curved fixture showed that a vertex-only range can miss 10 mm. Native GetRange differed from measured extrema by up to 0.0025 mm. GetExactRange matched six analytical limits on one imported body. Keep bounding boxes as coarse filters. No fixed correction or new range tool is installed.
- The integrated native lifecycle created an ordered Ø2 mm through-all hole, changed and restored width, height, thickness and hole diameter independently, saved and reopened the part, then rejected the stale token. The native placement correction applies to `create_hole(method="through_all_ex")` only. It does not repair earlier files.
- On a separate copy the upper front edge received one R1.5 mm round. Native status was healthy. The removed volume was 19.314165 mm³. The old straight edge disappeared and both tangent lines and the new cylindrical face persisted after reopening. This is evidence for one external round. Chamfers and arbitrary feature consumers require separate qualification.

See the [roadmap](roadmap.md) and [tool reference](tools.md).
