# Native holes in create_hole

This release extends the existing tool. Omitting `hole_type` preserves the old calls, including the circular cutout used by default. Set `hole_type` to opt into a native Hole on a writable single-model Ordered Part. All distances are in metres and angles are in degrees. Place the reference plane at the entry surface. Choose a recess smaller than the available local stock and leave room for the bore.

## Edge-driven mounting layout

Use `edge_layout` for a 2 by 2 group with four driving dimensions. Values in metres give the distance from the left edge, distance from the bottom edge, horizontal spacing and vertical spacing, in that order. The first two distances locate the lower left center. Two horizontal and two vertical alignment relations keep the rows and columns aligned.

This example assumes plane 5 lies on the front face with its normal pointing out of the part. Use the actual plane index and inward cutting direction for your part.

~~~json
{
  "method": "through_all",
  "plane_index": 5,
  "direction": "Reverse",
  "hole_type": "regular",
  "hole_size": "M3",
  "hole_fit": "loose",
  "edge_layout": [0.025, 0.025, 0.020, 0.030]
}
~~~

The selected plane must coincide with one rectangular face whose four straight outer edges follow the local sketch axes. Left and bottom mean minimum local X and Y. The tool includes those two model edges as construction geometry. Use this option alone, omitting `positions`, `x` and `y`. The tool checks spacing and outer edge clearance for the bore or recess. Check existing cuts, chamfers and other interference separately.

The result gives the centers in order from lower left to lower right, upper right and upper left. For this mode, `position_variables` is a mapping with keys `left`, `bottom`, `pitch_x` and `pitch_y`. Edit the returned variables to move the group or adjust the pitch. The placement profiles stay hidden.

## Multiple positions

Give `positions` instead of x and y to create one editable hole group. This example uses a **sample** 20 by 20 mm mounting layout. Confirm the actual mounting pitch and screw size from the part drawing.

~~~json
{
  "method": "through_all",
  "hole_type": "counterbore",
  "hole_size": "M3",
  "positions": [[-0.010, -0.010], [0.010, -0.010],
                [0.010, 0.010], [-0.010, 0.010]]
}
~~~

Supply at least two distinct [x, y] pairs in metres on one reference plane. They share the hole definition, extent, direction and chamfers. Nonzero x or y alongside positions is rejected. Bore or recess circles must have positive clearance from each other. Check the stock, edges, chamfers, taper and other features separately. If a call fails after placement, inspect the model for partial changes before retrying.

In Ordered Solid Edge 2021, one Hole entry appears in the feature tree. Internally it is a native UserDefinedPattern with a Hole seed and an input Hole for each center. For COM inspection use the model's UserDefinedPatterns collection and GetInputFeatures. Counting only the top-level Holes collection misses grouped holes. This uses a different method from the guarded rectangular pattern command.

For `positions`, the result includes `native_container`, `hole_count`, `positions` and an ordered list of `position_variables`. Grouped placements are always dimensioned and hidden. Each point has independent driving lengths for its nonzero offsets. The sign follows the original side of each axis. A point at the origin is fixed. The shared `diameter_variable` is returned when available.

For a centered rectangle, use se_link_dimension to link the other three X magnitudes to the first X and the other three Y magnitudes to the first Y. Preview and check each link. Changing the first X offset to 12 mm then gives 24 mm horizontal pitch. Changing the first Y offset to 13 mm gives 26 mm vertical pitch. These links are optional so arbitrary layouts stay independently editable.

## Checking a hole group

Keep the creation result with the document it belongs to. On Solid Edge 2021 the sketch readers can return empty lists for a group even when the dimensions drive all four centers. A top-level Hole count can also miss the group. Check the actual geometry before recreating a feature.

1. Confirm the active document. Read `hole_count`, `positions` and `position_variables` from the result. For `edge_layout`, query the four returned variable names with `manage_variable` using `action="query"`. For `positions`, read the per-center list instead.
2. Use `query_body` with `property="faces"`, then `query_face` with `property="geometry"` for the relevant faces. Compare the bore axes and radii with the requested layout in the part coordinate system. Inspect entry cones separately. A chamfer can cause `se_find_geometry` to report `unsupported_readback`.
3. On a disposable copy, change one pitch and recompute. In the example above, increasing the horizontal pitch moves only the right column. Increasing the vertical pitch moves only the upper row. Restore the original values and recheck the centers.

## ISO Metric hole sizes

Give `hole_size` instead of manual bore and recess dimensions. For example, this places a through hole for an M6 socket head screw.

~~~json
{
  "method": "through_all", "hole_type": "counterbore",
  "hole_size": "M6", "x": 0.014, "y": 0.009
}
~~~

The installed ISO Metric workbook supplies these defaults for M6 with normal fit.

| hole_type | Default hole_subtype | Bore | Recess |
|---|---|---|---|
| regular | clearance | Ø6.6 mm | None |
| counterbore | socket (4762) | Ø6.6 mm | Ø11 mm × 6.8 mm deep |
| countersink | socket_flat (10642) | Ø6.6 mm | Ø13.71 mm × 90°, 0.8 mm head clearance |

Use `hole_fit` to choose close (H12), normal (H13, default) or loose (H14). Other counterbore subtypes are hex (4016/4017/4018), cheese (1207), pan (7045) and shoulder (7379). For shoulder screws, specify the thread size. For an exact 6 mm drill use regular with `"hole_subtype": "drill", "hole_size": "6"`. For dowel use the same numeric millimetre convention and explicitly select nominal, clearance, press or transitional fit.

Specify finite depth in metres or choose through_all. The tool applies a native start chamfer by default. See [entry chamfers](#entry-chamfers). Missing or ambiguous rows fail before placement. Check `verified_data` for the native Standard, SubType, Size, Fit and dimensions. For tapped holes use `thread_size` separately.

On Solid Edge 2021 build 221.00.00.114, lookup and dimensional validation covered 310 Simple, 174 Counterbore and 30 Countersink rows. A separate live run created 12 holes across all nine subtypes, checked removed volumes, then saved and reopened the part to verify feature status and HoleData.

## Entry chamfers

In v0.3.0, native `hole_type` calls enable the entry chamfer using the values Solid Edge loads from the selected catalog. If Solid Edge supplies zero for both values, including manual holes, the fallback is 0.4 mm at 45°. Set `start_chamfer=false` for a sharp entry. Counterbores also enable the neck chamfer by default. Exit edges remain unchanged. Legacy calls without `hole_type` retain their existing geometry.

The result gives the verified offset in metres and the angle in degrees. Automatic mode reports `start_chamfer_skipped=true` when the known finite or counterbore depth cannot accommodate the offset. Check available stock and edge clearances separately. A 90° countersink can absorb a 45° start chamfer without additional material removal.

### Counterbore neck

The neck chamfer breaks the inner edge where the counterbore floor meets the smaller bore. The native catalog supplies the setback and angle. For ISO Metric M10 Cheese Head with Normal fit, the start is 0.6 mm at 45 degrees and the neck is 0.6 mm at 60 degrees. Without catalog values, the neck defaults to 0.4 mm at 60 degrees.

For counterbores only, set `neck_chamfer=false` to retain a sharp inner edge. The start setting is independent. Check `neck_chamfer` for the verified offset and angle. Automatic mode reports `neck_chamfer_skipped=true` when the shoulder or known remaining depth is too small. Explicit true requests fail in that case. Through holes still require a local stock check.

## Two manual examples

For a Ø6 bore through the part with a Ø10 counterbore 3 mm deep, use these arguments.

~~~json
{
  "method": "through_all", "hole_type": "counterbore",
  "x": 0.014, "y": 0.009, "diameter": 0.006,
  "recess_diameter": 0.010, "counterbore_depth": 0.003,
  "drive_position": true
}
~~~

For an 8 mm deep Ø6 bore with a 90° countersink, use these arguments.

~~~json
{
  "method": "finite", "hole_type": "countersink",
  "x": 0.005, "y": 0.018, "diameter": 0.006, "depth": 0.008,
  "recess_diameter": 0.010, "countersink_angle": 90,
  "drive_position": true
}
~~~

## Options

Use positive finite depth measured from the placement plane. For through-all omit depth. The corresponding finite_ex and through_all_ex names are accepted too. The new path uses Holes2d and HoleDataCollection.Add followed by AddFiniteEx or AddThroughAllEx.

| hole_type | Extent | Additional settings |
|---|---|---|
| regular | Either | Flat bottom for finite |
| counterbore | Either | recess_diameter and counterbore_depth |
| countersink | Either | recess_diameter and countersink_angle (included) |
| pointed | Finite | bottom_angle (included), depth_reference of shoulder (default) or tip |
| tapered | Finite | One of taper_angle (from axis), taper_ratio (radius change per length), or the pair taper_r and taper_l. taper_reference sets the nominal diameter at top (default) or bottom |
| tapped | Finite | Give thread_depth and either thread_size for metric M lookup or manual metadata as described below |

## Catalog threads and physical geometry

For an M6 fine-pitch thread, request the following on an Ordered Part with sufficient material.

~~~json
{
  "method": "finite", "hole_type": "tapped",
  "x": 0.020, "y": 0.015, "depth": 0.009,
  "thread_standard": "DIN Metric", "thread_size": "M6x0.75", "thread_depth": 0.006,
  "physical_thread": true, "drive_position": true
}
~~~

Thread size strings use millimetres. M6 selects the coarse M family. M6x1 selects the same row by pitch. M6x0.75 selects a fine pitch. Other length inputs and returned thread_pitch_m are in metres. Leave diameter out when using thread_size. If supplied, diameter must match nominal. Omit physical_thread or set it to false for a minor bore with thread metadata.

Choose thread_standard from the following installed metric catalogs. Omit it for ISO Metric. Use the exact catalog name together with thread_size. Only the M family of standard metric threads is supported by this lookup.

| thread_standard | M rows resolved offline | Physical geometry tested | Metadata tested |
|---|---:|---|---|
| ISO Metric | 365 | M6, M6x0.75 | M8 |
| ANSI Metric | 366 | M6, M6x0.75 | M8 |
| DIN Metric | 365 | M6, M6x0.75 | M8 |
| GB Metric | 365 | M6, M6x0.75 | M8 |
| GOST Metric | 365 | M6, M6x0.75 | M8 |
| JIS Metric | 365 | M6, M6x0.75 | M8 |
| UNI Metric | 365 | M6, M6x0.75 | M8 |

The catalog scan matched all 2,556 installed M rows by size, including M.25 and its M0.25 alias. This count includes sizes shared across catalogs. The live test used a single ISO Metric Ordered Part. All 21 holes survived reopening with matching catalog names, dimensions, thread settings and healthy feature status. Four helical edges on each of the 14 physical holes measured 1.0 mm or 0.75 mm pitch as requested. Catalog selection does not certify manufacturing tolerances or thread fit.

The tool reads the selected workbook’s Threaded sheet under Preferences/Holes, relative to the running Edge.exe. It requires the SE2021 millimetre layout and a unique Standard Thread row. Native Standard, SubType and Size select the thread in Solid Edge. Readback checks description, nominal diameter, internal and external minors and tap drill diameter. These values differ. In the fine M6 fixture the minor bore was 5.188 mm, the tap drill was 5.25 mm and the external minor was 5.08 mm. Directly setting an invalid native size during research silently selected another thread. Missing, inconsistent or ambiguous rows therefore stop creation.

For manual metadata, omit thread_size and supply diameter, thread_minor_diameter, thread_depth and thread_description. This route does not create physical geometry. Physical mode requires catalog data, calls CreatePhysicalThreadAndReturnStatus after the native bore exists, and checks for status 0, additional material removal and the physical flag after recomputation. A late failure may leave a bore. Inspect the part before retrying.

Testing on build 221.00.00.114 used 9 mm deep holes with 6 mm threads. In the earlier ISO-only test, each of four catalog selections was tested with and without physical geometry. All eight reopened healthy. The four physical features had seven faces each, compared with three on each metadata control. Reducing thread depth to 5 mm and restoring 6 mm regenerated the solids. Measured pitch uses axial distance divided by unwrapped angular turns across 257 points on each of four helical edges per feature.

| Selection | Catalog pitch (mm) | Measured pitch (mm) | Extra removal (mm³) |
|---|---:|---:|---:|
| M6 | 1 | 1 | 23.728 |
| M6x0.75 | 0.75 | 0.75 | 18.321 |
| M8 | 1.25 | 1.249970 to 1.250030 | 39.654 |
| M8x1 | 1 | 1 | 32.535 |

Other sizes are subject to the installed table and native checks. Only the cases listed above were live tested. Other catalogs, custom catalog paths, pipe threads, thread tolerances, mixed treatments, multi-body selection and Synchronous modelling are outside this validation.

## Driving dimensions

With drive_position enabled, construction lines start at a fixed origin. Horizontal and vertical relations, coincident endpoints and driving lengths locate the marker. Nonzero coordinates return positive length magnitudes in position_variables. A negative coordinate stays on its original side as the magnitude changes. A zero coordinate has no length driver. At the origin the marker is fixed.

Use manage_variable with action set to change each returned name. For shared diameters, use se_link_dimension with the dependent diameter_variable as target, the source diameter_variable as formula and the current equal bore diameter as expected_m. Preview before applying. Only edit the source thereafter. A missing diameter variable returns null. The tapped fixture had no usable diameter formula. Discover names from each result. They vary by document.

**A diameter edit does not reselect the fit.** On SE2021, changing the shared diameter of three ISO Metric M6 bores from 6.6 to 7 mm updated the bodies and left all three labeled Normal (H13), even after reopening. Restoring 6.6 mm restored agreement. For a new M6 loose-fit hole, choose `hole_fit="loose"` at creation. After editing a catalog hole, verify the bore and the intended catalog row before using the label in a drawing.

## Reverse direction and position checks

Set `direction` to `Reverse` to cut on the opposite side of the placement plane. The native path passes the side to both finite and through-all constructors. Legacy variants keep their previous behavior.

On SE2021 build 221.00.00.114, a 130 mm diameter disk extended from Z = 0 to −12 mm. All twelve reverse variants of the validation cases matched the expected removed volumes and reopened healthy. Exact cylindrical face ranges for plain, counterbored and countersunk holes reached −8 mm for finite and −12 mm for through-all. A separate reverse M6 physical thread with 6 mm of thread in a 9 mm bore reopened healthy. Four helical edges measured 1 mm pitch.

The fixed marker at (0, 0) retained one relation, no construction legs and no position drivers. The X-only counterbore and Y-only countersink each retained three relations and one driving length. The registered variable tool moved their respective centers from (21, 0) to (25, 0) mm and (0, −21) to (0, −25) mm. After reopening, restoring both lengths to 21 mm restored the original centers. Cylinder axes confirmed the moves and total volume stayed constant.

## Handling partial failures

A native creation error after preflight returns `stage`, `may_have_modified=true` and `recovery_required=true`. The response includes the feature name when known and the physical thread status code when returned. Stop writes and inspect the feature tree, profiles and actual geometry. An unchanged body volume does not establish a clean document. Do not retry automatically. Recover from a known good copy only after protecting any unrelated edits. The tool does not delete a suspect feature, save the document or roll it back.

The live recovery test used a separate saved disposable disk. A negative diameter was rejected without changes. An off-stock cut at X = 100 mm produced E_FAIL and left one extra profile set, HoleData entry and Hole despite zero material removal. Injected dimension and physical-thread failures after real bore creation each left one bore. The simulated thread failure returned code 6. The test harness discarded only its own unsaved test edits and reopened the same unchanged checkpoint before each case. The successful reverse physical control was saved separately.

## Validation

See the [RC2 checks](releases/v0.3.0-readiness.md) for catalog lookup, regeneration and compatibility. See the [consolidated pre-RC1 results](native-hole-validation.md) for the frozen development source. The earlier trials below supplied the initial evidence.

A FastMCP client called the registered tool on SE2021 build 221.00.00.114. Twelve cases on a 12 mm thick disk passed with and without driving placement, including the two depth references, all three taper methods and the three through-all types. Measured removal agreed with analytic volumes within 0.00001 mm³. Each saved part reopened with 12 healthy native Holes and zero extruded cutouts. Four invalid requests left count and volume checks unchanged.

A second MCP run independently moved the plain hole from (−31.5, −21) to (−29, −18) mm, checked cylinder axes and linked the counterbore and countersink bores to it. Changing Ø6 to Ø7 removed 196.611340 mm³ across the three holes. All twelve features remained healthy after reopening. Constraint evidence comes from relations, driving dimensions and geometry checks. No independent solver degrees-of-freedom flag was read.

A successful tool call checks native status, count, settings, marker and net material removal. These checks cannot guarantee a complete recess near a boundary or intersecting feature. If an error reports may_have_modified, inspect the part before retrying. There is no automatic rollback.
