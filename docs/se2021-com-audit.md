# Solid Edge 2021 COM compatibility audit

See the [a3 conformance follow-up and prioritized live matrix](se2021-com-conformance.md) for the current automated baseline.

This audit covers v0.1.4a1. The installed `Edge.exe` reports `221.00.00.114`. All evidence below is from source inspection, installed type libraries, published Siemens API examples, or offline tests. No Solid Edge application or CAD document was opened for the audit.

## Evidence and classification

The receiver pass resolves Python expressions against the scraped dispatch interfaces. For missing methods, a second read enumerated raw `ITypeInfo.GetFuncDesc` entries of all 38 loadable installed libraries, including restricted entries, and checked the named receiver and matching members elsewhere. `Part.tlb`, `assembly.tlb`, `framewrk.tlb` and `constant.tlb` all report library version 1.0. That version number is separate from the Solid Edge build. The a1 scraper labeled every dump `2026` even when given the 2021 install path. The a2 scraper derives the label from the release directory or accepts `--solid-edge-version` for a custom path.

**Confirmed** below means the current binding conflicts with the installed interface and available comparison evidence. **Probable** means the declared method is missing and a late-bound or release-specific route remains unverified. **Unresolved** means the member exists but exposure through the current proxy remains unverified. A false positive in the loose signature audit means its candidate overloads belong to unrelated receivers. It does not clear the underlying receiver finding.

## Receiver findings

Line numbers are from a1 and paths are relative to `upstream/src/solidedge_mcp/backends/`. Numbers in parentheses after COM methods are positional argument counts, with minimum and maximum where optional arguments apply. An alternative signature is evidence for follow-up and does not imply equivalent behavior.

| # | Source | MCP tool and option | Current binding | SE2021 evidence and expected binding | Classification and resolution |
| --- | --- | --- | --- | --- | --- |
| 1 | `assembly/_properties.py:32` | `manage_component(action="suppress")` | `AssemblyDocument.SetSuppressComponent(Occurrence)` | `assembly.tlb` has neither this method nor the `SuppressComponent` interface. `Occurrence` has no writable `Suppress` property. | **Probable.** Probe name resolution on a supervised assembly. Identify an actual suppression API before changing behavior. Hiding an occurrence has different semantics. |
| 2 | `export/_file_export.py:428` (old log `:435`) | `export_file(format="plmxml")` | Concrete document proxy calls `SaveAsPLMXML(path, ini)` after a member check | `framewrk.tlb` declares `SolidEdgeDocument.SaveAsPLMXML(BSTR, BSTR)`, also on `_ISolidEdgeDocumentAuto`. The concrete document interfaces lack it. | **Unresolved.** Retain the guard. Identify supported generic interface exposure with read-only COM inspection and test a disposable export only if available. |
| 3 | `features/_cutout.py:1114` | `create_swept_cutout(method="multi_body")` | `SweptCutouts.AddMultiBody(17)` | `Part.tlb` has `SweptCutouts.Add(15)` with the curve/section sets and start/end extents, without a body count or array. `AddMultiBody` exists on unrelated cutout and hole collections. | **Confirmed receiver mismatch.** Retain the route pending live name probing or a verified multi-body implementation. Substituting `Add` can cut different bodies. |
| 4 | `features/_extrude.py:192` | `create_extrude(method="thin_wall")` | `Models.AddExtrudedProtrusionWithThinWall(40)` | `Part.tlb` declares `Models.AddExtrudedProtrusion(35)` and `AddFiniteExtrudedProtrusion(4–8)`. Neither accepts thin-wall inputs. | **Probable.** Investigate ordered thin-wall feature options separately. Avoid silently creating a solid protrusion. |
| 5 | `features/_loft_sweep.py:322` | `create_loft(method="thin_wall")` | `Models.AddLoftedProtrusionWithThinWall(21)` | `Part.tlb` exposes `Models.AddLoftedProtrusion(15–17)` with tangency and optional guides, without wall parameters. | **Probable.** Test an ordered loft and version-specific thickness controls on a coupon. Keep current route pending evidence. |
| 6 | `features/_loft_sweep.py:409` | `create_sweep(method="thin_wall")` | `Models.AddSweptProtrusionWithThinWall(20)` | `Part.tlb` exposes `Models.AddSweptProtrusion(15)` with no wall parameters. | **Probable.** Verify thin-wall automation or a surface/thicken workflow independently. |
| 7 | `features/_loft_sweep.py:527` | `create_helix(method="thin_wall")` | `Models.AddFiniteBaseHelixWithThinWall(14)` | `Part.tlb` declares `Models.AddFiniteBaseHelix(9–17)`. The optional tail covers taper, pitch and face/plane extents. | **Probable.** Investigate the ordered helix's supported wall controls. Keep the finite base path separate. |
| 8 | `features/_loft_sweep.py:586` | `create_helix(method="sync_thin_wall")` | `Models.AddFiniteBaseHelixSyncWithThinWall(14)` | `Part.tlb` declares `Models.AddFiniteBaseHelixSync(9–17)`. There is no wall input. | **Probable.** Investigate synchronous-specific wall support without switching an existing document's modeling mode. |
| 9 | `features/_loft_sweep.py:769` | `create_helix(method="from_to_thin_wall")` | `HelixProtrusions.AddFromToWithThinWall(16)` | `Part.tlb` declares `HelixProtrusions.AddFromTo(11–17)`, with from/to planes and optional taper/pitch data. | **Probable.** Verify ordered from/to and wall behavior together. A 16-argument match alone would be misleading. |
| 10 | `features/_loft_sweep.py:949` | `create_helix(method="from_to_sync_thin_wall")` | `HelixProtrusions.AddFromToSyncWithThinWall(16)` | `Part.tlb` declares `HelixProtrusions.AddFromToSync(11–17)` with no wall input. | **Probable.** Verify synchronous from/to and wall behavior independently. |
| 11 | `features/_misc.py:981` | `create_pattern(method="rectangular_ex")` | `Patterns.AddByRectangularEx(11)` | `Part.tlb` and Siemens list `AddByRectangular(10)`. Its arguments are the existing first ten through `ReferenceIndex`. The additional `PatternType` belongs to the extended overload used on SE2026. | **Confirmed binding mismatch.** a2 selects the ten-argument method when the extended member cannot be resolved. The choice occurs before invocation. Geometry and default pattern behavior still need live readback. |
| 12 | `features/_misc.py:1323` | `create_mirror(method="save_as_part")` | `Models.SaveAsMirrorPart(path, plane, link)` | `Part.tlb` has `Models.AddCopiedPart(1–8)` and `AddCopiedPartEx(1–11)` with optional `MirrorOrFlattenPlane`. Neither is equivalent to saving a mirrored file with explicit link policy. | **Probable.** Research copied-part creation in a separate disposable document and verify link and overwrite behavior before proposing a substitution. |
| 13 | `features/_ref_planes.py:459` | `create_ref_plane(method="midplane")` | `RefPlanes.AddMidPlane(6)` | `Part.tlb` exposes `RefPlanes.AddParallelByDistance(3–7)`. No `AddMidPlane` on the collection. A measured offset would not track both parent planes. | **Probable.** Identify an associative two-plane construction before proposing a fallback. |
| 14 | `features/_revolve.py:195` | `create_revolve(method="thin_wall")` | `Models.AddRevolvedProtrusionWithThinWall(19)` | `Part.tlb` has `Models.AddRevolvedProtrusion(14)` and `AddFiniteRevolvedProtrusion(5–7)`. Neither declares wall thickness. | **Probable.** Verify native revolve wall controls on an ordered fixture. |
| 15 | `features/_sheet_metal.py:389` | `create_sheet_metal_base(method="contour_advanced")` | `Models.AddBaseContourFlangeByBendDeductionOrBendAllowance(6)` | `Part.tlb` declares `Models.AddBaseContourFlange(6–18)` with base profile, projection and radius, and optional neutral factor and bend parameter type. It contains no equivalent deduction/allowance input. | **Probable.** Verify bend-table/neutral-factor options and the resulting flat length before mapping parameters. |
| 16 | `features/_sheet_metal.py:1991` | `create_bend(method="with_calc")` | `Bends.AddByBendDeductionOrBendAllowance(5)` | `Part.tlb` declares `Bends.Add(5–14)` with bend side/direction and optional radius, neutral factor, bend parameter type and relief. The fifth argument is bend direction, not deduction. | **Probable.** Preserve the advanced option; investigate a verified deduction input or document-level bend table with independent flat-pattern measurement. |
| 17 | `features/_sheet_metal.py:2564` | `create_slot(method="multi_body")` | `Slots.AddMultiBody(20)` | `Part.tlb` declares `Slots.Add(22)` and `AddEx(18)`. The latter starts with a profile count/array; neither has a body array. `AddMultiBody` belongs to other feature collections. | **Confirmed receiver mismatch.** Keep the option while investigating a body-targeted slot workflow. Do not send slot arguments to `Holes`. |
| 18 | `features/_sheet_metal.py:2636` | `create_slot(method="sync_multi_body")` | `Slots.AddSyncMultiBody(20)` | `Part.tlb` declares `Slots.AddSync(18)` without body arguments. The eight-argument `AddSyncMultiBody` belongs to `Holes`. | **Confirmed receiver mismatch.** Validate true body selection before changing this route. |
| 19 | `features/_surfaces.py:429` | `create_extruded_surface(method="by_curves")` | `ExtrudedSurfaces.AddByCurves(35)` | `Part.tlb` declares `ExtrudedSurfaces.Add(35)`. It takes a profile count and typed profile array followed by two extent/treatment sets and `WantEndCaps`. The curve-oriented call does not establish that it supplies valid profiles. | **Probable.** Verify accepted curves and existing profile-based full extrusion before adapting the input. Matching arity does not establish equivalent behavior. |

The rectangular-pattern implementation keeps the existing tool registration and reply shape. Its offline tests verify both constructor bindings and that a failed extended write does not trigger a retry. The declaration of `AddByRectangular` establishes the fallback signature. It gives no live acceptance evidence for the resulting pattern. [Siemens rectangular constructor reference](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Patterns~AddByRectangular.html)

## Loose signature findings

The arity pass grouped by method name and did not resolve the receiver. The overload sets below are from `Part.tlb`. These are three duplicate symptoms of receiver findings 3, 17 and 18.

| Source and MCP option | Call and candidate overloads | Expected SE2021 signature | Classification and resolution |
| --- | --- | --- | --- |
| `features/_cutout.py:1114`, `create_swept_cutout.multi_body` | `SweptCutouts.AddMultiBody(17)` compared with `Holes(11)`, `RevolvedCutouts(16)` and `ExtrudedCutouts(37)` | `SweptCutouts.Add(15)` for ordinary swept cutout, no declared multi-body signature | **False positive as an arity comparison.** The receiver mismatch is confirmed. Leave the call pending equivalent body-targeted support. |
| `features/_sheet_metal.py:2564`, `create_slot.multi_body` | `Slots.AddMultiBody(20)` compared with the same 11/16/37 set | `Slots.AddEx(18)` for profile arrays without explicit body targeting; `Slots.Add(22)` for one profile | **False positive as an arity comparison.** The receiver mismatch is confirmed. Do not trim or pad arguments to fit an unrelated overload. |
| `features/_sheet_metal.py:2636`, `create_slot.sync_multi_body` | `Slots.AddSyncMultiBody(20)` compared with `Holes.AddSyncMultiBody(8)` | `Slots.AddSync(18)` without explicit body targeting | **False positive as an arity comparison.** The receiver mismatch is confirmed. Keep the eight-argument method confined to native holes. |

## FEAAnalysisAdaptor extraction

`pythoncom.LoadTypeLib` reproduced `TYPE_E_CANTLOADLIBRARY` (`0x80029C4A`) against the full path. Despite its suffix, the installed 10,240-byte file has an x64 PE32+ header. Read-only inspection of its PE resource directory found only resource type 24 (application manifest). It has no `TYPELIB` resource or standalone `MSFT`/`SLTG` type-library signature. Its CodeView filename refers to `FEAAnalysisAdaptor.pdb`. This explains why the scanner's suffix filter found a file that OLE could not load as a type library. SHA-256 `2a4503a69e5179b9fef2d287f361bc1fe776cb739e20c5b8346ea32c5157e367` identifies the inspected file.

No registered MCP capability references this adaptor or the extracted simulation interfaces. The separate `CAEInterfaces.tlb` loaded successfully and exposes analysis models, loads and constraints. The repository has no registration or backend path for those APIs. The failed file does not limit the Part, Assembly, Draft, export, or Hole audit coverage examined here. It remains visible in extraction results as a failed candidate.

## Native Hole signatures

The table uses `Part.tlb` dispatch signatures and a1 `features/_holes.py` line numbers. `Profile` and `Data` are `Profile*` and `HoleData*`. `Side` and `Extent` are `FeaturePropertyConstants`, `From`/`To` are dispatch references, `Depth` is `VT_R8` unless shown as VARIANT, `Physical` is `VT_BOOL`, and counts are `VT_I4`. Every `Holes.Add…` entry below returns `Hole*`.

| SE2021 method and signature | Current call or route | Result type and assessment |
| --- | --- | --- |
| `HoleDataCollection.Add(HoleType, HoleDiameter, [19 optional VARIANTs])` → `HoleData*` | `:31` passes `igRegularHole=33` and diameter in metres | Correct required args. Saved defaults are not explicitly overridden. Verify actual regular-hole settings. |
| `Holes.AddFinite(Profile, Side, Depth, Data)` | `finite` at `:84` invokes `ExtrudedCutouts.AddFiniteMulti(1, profiles, side, depth)` | The MCP route creates a circular cutout. The declared native overload is unused. |
| `Holes.AddThroughAll(Profile, Side, Data)` | `through_all` at `:138` invokes `ExtrudedCutouts.AddThroughAllMulti(1, profiles, side)` | Circular cutout. The declared native overload is unused. |
| `Holes.AddFiniteEx(Profile, Side, Depth, Data, Physical)` | `finite_ex` at `:422` passes five in order, `Physical=False` | Native Hole call. Profile placement and actual depth need live confirmation. |
| `Holes.AddThroughAllEx(Profile, Side, Data, Physical)` | `through_all_ex` at `:619` passes four, fixed `igRight` and `False` | Native Hole call. Test direction as implemented. |
| `Holes.AddFromToEx(Profile, From, To, Data, Physical)` | `from_to_ex` at `:497` passes both reference planes and `False` | Native Hole call. Confirm extent with parallel offset planes. |
| `Holes.AddThroughNextEx(Profile, Side, Data, Physical)` | `through_next_ex` at `:562` passes selected side and `False` | Native Hole call. Confirm stop at the next face. |
| `Holes.AddSync(NumProfiles, ProfilesArray VARIANT, Side, Extent, Depth VARIANT, Data)` | `sync` at `:355` passes one profile tuple, `igRight` and `igFinite` | Native synchronous Hole call. Confirm VARIANT profile array and modeling prerequisites. |
| `Holes.AddSyncEx(NumProfiles, ProfilesArray VARIANT, Side, Extent, Depth VARIANT, Data, Physical)` | `sync_ex` at `:679` adds `False` | Native synchronous Hole call. Confirm same geometry as `sync` and read back physical-thread state. |
| `Holes.AddMultiBody(Profile, Side, Extent, Depth, KeyPointOrTangentFace, KeyPointFlags, From, To, Data, NumBodies, BodyArray)` | `multi_body` at `:751` passes 11, finite extent, unused references as `None` and `igTangentNormal=1` | Native Hole call. `KeyPointFlags` is `KeyPointExtentConstants* [in]` and the current code passes an integer. Verify pywin32 pointer coercion and `SAFEARRAY(VT_DISPATCH)* [in]` marshaling. Only the first model body is passed. |
| `Holes.AddSyncMultiBody(NumProfiles, ProfilesArray VARIANT, Side, Extent, Depth VARIANT, Data, NumBodies, BodyArray)` | `sync_multi_body` at `:820` passes eight and a one-element first-model body array | Native synchronous Hole call. Verify the typed body array and prove an intersected second body remains unchanged. |

The MCP schema also exposes a direction field for every variant. The synchronous paths and `through_all_ex` currently use a fixed `igRight`, while the from/to paths specify direction through their limiting planes.

The two other circular-cutout methods are `from_to` (`:242`, `ExtrudedCutouts.AddFromToMulti`) and `through_next` (`:298`, `ExtrudedCutouts.AddThroughNextMulti`). `delete_hole_by_face` is removal (`DeleteHoles.AddByFace`), separate from creation. The native paths use `Holes.Add*` but their geometry and feature identity are still unverified in SE2021. Mocks establish only the called arguments.

The inherited native paths build `Circles2d` geometry and ignore the result of `Profile.End(0)`. Siemens documents regular and counterbore profiles using `Profile.Holes2d.Add(x, y)` and closed-profile validation. The installed library confirms `Profile.Holes2d`, its position-only `Add(VT_R8, VT_R8)`, and `Profile.End(ProfileValidationType) → VT_INT`. `igProfileClosed` is 1. Compare placement markers with the existing circle path on disposable Ordered and Synchronous parts before changing the profile construction. The legacy cutout profiles deliberately use circles. [Siemens HoleData example](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgePart~HoleDataCollection~Add.html) · [Synchronous Hole signature](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Holes~AddSync.html)

## HoleData evidence for future work

| Use | SE2021 fields and enum evidence |
| --- | --- |
| Regular | `HoleType` and `HoleDiameter` are readable/writable. `igRegularHole=33`. Read back `BottomAngle` and `VBottomDimType` for finite holes. `igVBottomDimToFlat=145` and `igVBottomDimToV=146`. |
| Counterbore | `igCounterboreHole=34`, `CounterboreDiameter` and `CounterboreDepth`. `CounterboreProfileLocationType` accepts `igCounterboreProfileIsAtTop=149` or `igCounterboreProfileIsAtBottom=150`. |
| Countersink | `igCountersinkHole=35`, `CountersinkDiameter` and `CountersinkAngle`. Verify included-angle conventions through readback and measured cone geometry. |
| Other hole types | `igCounterdrillHole=36` and `igTaperedHole=38`. `TaperMethod`, `Taper`, `TaperDimType`, `TaperLValue` and `TaperRValue` are separate settings. |
| Tapped/threaded | `igTappedHole=37`. `igRegularThread=164`, `igStraightPipeThread=165`, `igTaperedPipeThread=166` are declared thread constants. Observe `ThreadSetting`, `ThreadDepthMethod`, `ThreadDepth`, nominal/minor/external diameters, `ThreadTapDrillDiameter`, `ThreadDescription`, `InternalThreadDescription` and effective lengths. `ThreadLocation` is read-only. Check which values a native UI-created hole actually writes before mapping the settings. |
| Catalog and physical thread | `Standard/SubType/Size/Fit` and `HeadClearance` are exposed. `ThreadDataByDescription` is write-only and uses a unit-specific catalog lookup per Siemens. `HoleDataUnitsConstants` has inch 0 and millimetre 1. `ThreadDiameterOptionConstants` has tap drill 0, internal minor 1, nominal 2 and inside pipe 3. `AddEx` on the data collection exposes catalog, diameter, and start/neck/end chamfer parameters. The creator's `bPhysicalThread` is a separate Boolean and is currently always false. |

The enum values come from `constant.tlb` and `Part.tlb`. The `Units` property is relevant to catalog selection and does not justify converting the MCP length API. [Siemens HoleData member list](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgePart~HoleData_members.html) · [Thread description lookup](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/SolidEdgePart~HoleData~ThreadDataByDescription.html)

## Proposed supervised live matrix

Use one disposable fixture per method and inspect the document immediately after the call. Record application build, mode, native feature type, `Models.Item(1).Holes.Count`, the cutout count, volume delta, feature dimensions, and save/reopen readback. If a call times out, apply the existing document-state recovery policy before continuing. Capture COM HRESULT and argument stage for failures.

| Fixture | Cases | Acceptance |
| --- | --- | --- |
| Ordered block with a face-aligned reference plane | Native `AddFinite` via a supervised API probe, MCP `finite_ex`, and legacy `finite` control | Match position, diameter and blind depth including point treatment. Native feature increments `Holes`. The control increments `ExtrudedCutouts`. Compare circle and `Holes2d` placement profiles on separate coupons. |
| Ordered stepped block | `AddThroughAll` raw probe, `through_all_ex` and legacy `through_all`; `through_next_ex` compared with legacy `through_next` | Distinguish all-body thickness from first encountered wall. Measure direction and compare removed volume independently. |
| Ordered block with two offset parallel planes | `from_to_ex`, then legacy `from_to` control | Verify both boundaries, feature type, and plane association after a supervised plane edit. |
| Part set to Synchronous before base creation | `sync` and `sync_ex` | Validate one-profile marshaling, native identity and equivalent finite geometry. Verify thread state is off. |
| Ordered and Synchronous two-body fixtures | `multi_body` and `sync_multi_body` | Verify pointer/SAFEARRAY binding, native feature identity, and material removed from the selected first body only. |
| UI-created regular, counterbore, countersink and tapped references | Read-only `HoleData` inspection, then separately approved future API prototypes | Check catalog provenance and units, diameter/depth/angle dimensions, bottom and treatment options, and distinguish catalog threads from physical thread geometry. |
| Ordered rectangular pattern coupon | `create_pattern(method="rectangular_ex")` through the legacy constructor with a known seed | Verify feature identity, grid orientation, spacing and occurrence count. Compare the seed and pattern after save/reopen. |

Advanced hole generation and native profile substitutions remain future work.

## Automated coverage and remaining failures

The a1 run reproduced 75 skips. The missing canonical `upstream/reference/typelib_dump.json` accounted for 63 cases. Eight were enum-argument tests, 20 member-name tests, eight receiver tests, six signature tests, five write tests, 13 constants tests and three feature-type tests. The remaining 12 are three discriminator tests each for `create_bounded_surface`, `create_draft_angle`, `create_split` and `create_web_network`. Those four tools have no discriminator. No live integration or manual tests were collected for these runs.

Without a dump, a1 passed **3,390** tests and a2 passed **3,392**, each with **75 skips** and zero failures. Python compilation and the a2 package and server imports passed.

The a1 dump-enabled baseline was **3,444 passed, 9 failed, 12 skipped**. The a2 dump-enabled rerun was **3,446 passed, 9 failed, 12 skipped**. The failures are the same nine test cases:

- Member-name scan reports genuine SE2021 omissions plus unrelated Python and Win32 names such as `re.ASCII`, `errno.EACCES` and `GetWindowThreadProcessId`.
- The upstream member allowlist still contains three stale names from the removed auto-dismiss code.
- Three name assertions expect `UnSuppress`, `SetSuppressComponent` and `GetActiveCommand`, which this dump lacks.
- The receiver and loose-signature test gates still reject the known incompatibility findings. The guarded PLMXML finding is already recognized by the receiver test.
- The constant test expects `BendCalculationMethodConstants`, absent by that name here. The feature-type coverage test finds two newer mapping values absent in SE2021, `relief patch` (−313264769) and `tab and slot` (−48339624).

The a2 extraction remained at 38/39 libraries. Eight static audits were rerun. They reported **18 receiver findings**, **zero precise signature findings** and **three loose findings**. Enum-argument and resolved-property-write audits checked 222 and 24 sites respectively with no findings. The attribute-probe, dead-parameter, reported-write and dispatch audits reported no findings. The script exit codes were zero even where a report contained findings. The test gates were left intact, so these discrepancies remain visible.

Local reproduction uses the scraper and scripts in the [a1 integration record](integration-v0.1.4.md#se2021-type-library-extraction-and-audit). Use `--solid-edge-version 2021` explicitly for a custom-named install directory. The audit-enabled test run requires the SE2021 dump at the canonical ignored location. Keep any unrelated local dump intact. Tests use an explicit workspace-local `--basetemp`. Audit logs and the extracted JSON are stored under the local `.pytest_cache/`. This audit leaves the original working-tree roadmap edits unstaged.
