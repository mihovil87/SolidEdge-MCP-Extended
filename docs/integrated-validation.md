# Integrated validation on Solid Edge 2021

Stage 7 exercised two native Ordered Parts in Solid Edge 2021 build 221.00.00.114. Each started from a fresh ISO Metric template, with one queued XY profile extruded towards negative Z, followed by one [multi-profile cutout](multi-profile-cutouts.md) created through the [arrangement tool](cutout-arrangements.md). The [dimension links](dimension-links.md) connected the cutout to the stock. All dimensions below are in millimetres. MCP length inputs for these modelling tools use metres.

## Models and acceptance results

| Model | Initial geometry | Combined variant | Restored volume (mm³) | Variant volume (mm³) |
| --- | --- | --- | ---: | ---: |
| [Notched plate](parametric-polygons.md) | 60 × 60 × 12, four Ø4 pockets | 66 × 66 × 14, four Ø5 pockets | 41,698.407 | 59,034.221 |
| [Disc](parametric-circles.md) | Ø60 × 12, six Ø4 through-cuts | Ø66 × 14, six Ø5 through-cuts | 33,024.422 | 46,247.385 |

The plate starts at (−30, −30) and retains a 10 × 10 notch at the upper left. Its 2 × 2 grid stays centred on the sketch origin while the positive stock boundaries move. X and Y pitch follow half the width and height independently. The grid centres therefore move from ±15 to ±16.5 on each changed axis. Pocket depth follows half of the stock thickness, from 6 to 7.

The disc stays centred at the origin. Its six through-cuts start on +X and advance in 60° steps. The ring radius follows one third of the outer diameter, from 20 to 22. The cut diameter remains independent.

## Procedure

1. Verify the active Part and Ordered mode. Validate the base profile and measure the uncut solid.
2. Preview and create the arrangement. Compare removal against the area of each circle multiplied by its engagement depth. Preview and apply the stock links at unchanged values.
3. Edit each independent source separately and restore it. Then apply all changes together. Confirm the named values and formulas, feature status, one solid shell, volume and surface area after regeneration.
4. Save the combined variant, close it and reopen it with a fresh document token. Recheck the dimensions, formulas and physical geometry. Restore the sources one at a time, then save, close, reopen and measure the original design again.

Both variants and both restorations passed. Across 28 source edits and 42 measured states, [geometric selection](geometric-selection.md) returned 783 unique matches with complete coverage. Independent comparison used the measured endpoints of the six plate boundary edges, the disc's outer cylinder and rims, and each cut's cylinder and two circular edges. Volume and area limits were 0.01 mm³ and 0.01 mm². Independent mass and centroid checks used a uniform test density of 7,850 kg/m³. The calculation uses the supplied density without assigning a material.

## Regression scope

The eleven cases in `custom/test_integrated_cutouts.py` exercise layout planning, volume calculations, stock links and rejection of reverse dependencies without a live CAD session. The archived SE2021 run passed 3,908 tests with 12 skipped. The standard run passed 3,843 with 77 skipped. All eight COM audit reports matched their prior baselines. The interface remained at 140 tools, 41 resources and 15 resource templates.

These results apply to the stated Ordered models, dimensions and edit ranges. They do not establish numerical solver degrees of freedom, native Pattern or Hole support, recovery after an interrupted write, or behaviour on other CAD builds. SE2021-020 remains open. Release review is separate.
