# Custom MCP tools

The six tools below are added to the 119 inherited tools. Use the same registered server for rectangle creation, sketch inspection, and Tyler’s `create_extrude`, which consumes the queued profile. Length arguments use metres.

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

Connect, create a disposable native Ordered part, then identify the active document. Use the returned token to create an XY rectangle. A generic example is `width=0.100`, `height=0.080`, `width_variable="CouponWidth"`, `height_variable="CouponDepth"`. Inspect the sketch and check `validation_code=0`, then use Tyler’s `create_extrude` on the same connection. Read body bounds and volume to verify the result and extrusion direction. After save and reopen, re-identify the document and select the extrusion profile with the appropriate protrusion index. [Document-targeting requirements](../SECURITY.md)
