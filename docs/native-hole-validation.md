# Native Hole validation before v0.3.0 RC1

The v0.3.0 development scope is frozen for candidate preparation. The checks below used one Python source snapshot based on b83c606 and Solid Edge 2021 build 221.00.00.114. The running server still reported 0.2.0. No release candidate was packaged or deployed.

## What was tested

The full server ran over stdio for normal and reverse creation, position and diameter links, metric catalog cases and legacy controls. Independent COM reads measured the bodies. Direct COM edits exercised native regeneration. The recovery harness used the registered tool in process so it could inject failures. All parts were disposable ISO Metric Ordered Parts. Tests attached to a running instance with no open documents.

| Check | Result |
|---|---|
| Forward and reverse creation | 12 native Holes per disk, zero extruded cutouts. Both disks reopened with all 24 features healthy. |
| Position and shared diameter | Independent X and Y edits and two diameter links persisted. The measured volume change matched the three-hole calculation. |
| Native parameter regeneration | 16 independent edits and restorations passed. A combined nine-edit state survived save and reopen. |
| Metric catalogs | Seven standards each produced physical M6 and M6x0.75 threads and an M8 metadata control. All 21 reopened with the requested catalog data and healthy status. |
| Legacy calls | Default finite and through_all produced two cutouts. through_all_ex produced one native Hole. Counts and volume persisted. |
| Recovery | Eight invalid inputs across the suites were rejected without geometric changes. A real off-stock failure and two injected late failures triggered recovery warnings. A successful reverse physical control reopened healthy. |

## Reproducing the geometry checks

Use a fresh 130 mm diameter disk extruded 12 mm from the first reference plane. Extend the body toward positive Z for Normal and negative Z for Reverse. Place each feature away from other cuts and edges. Enable driving position. Measure the volume before and after each call, then check Hole status and feature counts after reopening. The removal tolerance was 0.00001 mm³.

For each direction, use a 6 mm nominal diameter and 8 mm finite depth unless through-all is specified. The [tool guide](native-holes.md) gives field names and units.

| Case | Additional inputs | Expected removal (mm³) |
|---|---|---:|
| Regular | Flat bottom | 226.194671 |
| Counterbore | Ø10 × 3 mm recess | 376.991118 |
| Countersink | Ø10 mm mouth, 90° | 272.271363 |
| Drill point | 118°, depth to shoulder | 243.183605 |
| Drill point | 118°, depth to tip | 192.216804 |
| Taper | 3° at top | 196.055661 |
| Taper | 0.05 ratio at top | 197.375794 |
| Taper | R/L = 1/20 at bottom | 257.694373 |
| Tapped metadata | M6 x 0.75, Ø5.188 mm minor, 5 mm thread depth | 169.114094 |
| Regular through-all | Full stock thickness | 339.292007 |
| Counterbore through-all | Same recess | 490.088454 |
| Countersink through-all | Same mouth and angle | 385.368699 |

The reverse disk included a fixed origin and X-only and Y-only placements. Both single-axis lengths changed from 21 to 25 mm and back. The measured cylinder axes moved along the correct axes. Finite and through-all cylinder bounds reached −8 and −12 mm respectively for the plain and recessed cases.

On a copy of the normal disk, move the first center from (−31.5, −21) to (−29, −18) mm. Link the counterbore and countersink bore diameters to the first regular hole with se_link_dimension. Changing the source from 6 to 7 mm removed another 196.611340 mm³. The changed center and all three diameters persisted.

The independent COM edits covered bore diameter and depth, recess diameters, counterbore depth, countersink angle, both drill point references, bottom angles, taper angle, ratio, R and L, taper reference, thread depth and minor diameter. A combined edit on nine features removed another 113.809075 mm³. The test checked each edited value, total volume and all twelve feature statuses after reopening.

## Thread and failure checks

On a separate disk use 9 mm deep tapped holes with 6 mm thread depth. In each catalog sample four long helical edges per physical hole at 257 parameter values. Divide the axial change by the unwrapped turn count. All 56 sampled edges matched 1.0 or 0.75 mm within 0.001 mm. The ISO coarse and fine controls regenerated at 5 mm thread depth and restored the original volume at 6 mm. A separate reverse M6 control measured 1.0 mm on four edges.

The off-stock attempt left a Hole, profile set and HoleData entry with zero volume change. Injected dimension and thread failures each left a real bore. Recovery used an unchanged saved fixture between trials. See [handling partial failures](native-holes.md#handling-partial-failures). No automatic rollback or numerical solver freedom count is claimed.

## Offline and interface checks

| Environment | Passed | Skipped | Failed |
|---|---:|---:|---:|
| Standard | 3,906 | 77 | 0 |
| With SE2021 type-library reference | 3,971 | 12 | 0 |

These runs overlap. Both deselected 80 integration tests. The live checks above are separate. All eight COM audit reports matched the v0.2.0 baselines byte for byte, including the existing [receiver findings](known-limitations.md#outstanding-com-receiver-findings). The member test excludes five exact non-automation expressions used by the new code.

The stdio comparison found 140 tools, 41 resources and 15 resource templates. Only create_hole changed, adding 18 optional arguments. All previous property schemas matched and the workflow guide was readable.

## Candidate boundary

Candidate versioning, archive and dependency review, checksum verification, testing the extracted candidate and release approval remain separate. The [v0.2.0 limitations](known-limitations.md), including SE2021-020 and the historical fixture discrepancy, retain their prior scope.
