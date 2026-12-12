# Changelog

## 0.2.0 · 12 December 2026

- Add geometric selection, native parametric polygons and circles, linked lengths, multi-profile cutouts and cutout arrangements. The extended server exposes 140 tools.
- Retain the RC6 modelling implementation and Windows dependency pins. FastMCP update checks remain disabled.
- Exclude native rectangular Pattern creation on SE2021. Preserve the historical FIX-002 and FIX-003 references and keep issue 1 open.

## 0.2.0rc6 · 12 December 2026

- Update seven dependencies to address the remaining eight advisories in the RC5 Windows scan.
- Keep the existing CAD tools, FastMCP 3.4.14, MCP 1.30.0 and disabled update checks.

## 0.2.0rc5 · 12 December 2026

- Raise the MCP Python SDK minimum to 1.30.0 and dnspython to 2.9.2. Refresh the lockfile and Windows pins.
- Keep FastMCP 3.4.14, disabled update checks and the existing CAD tools.

## 0.2.0rc4 · 12 December 2026

- Migrate local stdio to FastMCP 3.4.14 and refresh the Windows dependency list.
- Preserve named schema definitions and discriminator mappings. Tool schemas explicitly disallow undeclared fields.
- Use the FastMCP 3 listing APIs in registration tests and the live sweep. Keep update checks disabled.

## 0.2.0rc3 · 12 December 2026

- Update Authlib to 1.9.11 and PyJWT to 2.15.1. Pin Authlib's new joserfc dependency at 1.8.0.
- Retain the RC2 FastMCP update-check setting, MCP interfaces and CAD implementation.

## 0.2.0rc2 · 12 December 2026

- Disable FastMCP update checks at local server startup and in the example registrations.
- Update the Windows pins for AnyIO, certifi, cryptography and urllib3, plus typing_extensions for AnyIO. Keep FastMCP and the MCP SDK unchanged.

## 0.2.0rc1 · 12 December 2026

[Candidate setup, examples and limitations](docs/releases/v0.2.0rc1.md)

- Add eleven cross-stage regression cases and document [integrated validation](docs/integrated-validation.md) of parametric stock and cutouts through regeneration and native save and reopen cycles.

- Add [se_create_cutout_arrangement](docs/cutout-arrangements.md) with preview and shared driving dimensions for linear, rectangular and circular layouts.

- Add `se_create_multi_profile_cutout` using one shared profile set and measured removal. Extend verified planar sampling for perforated faces. See [Stage 5 validation](docs/multi-profile-cutouts.md).

- Add `se_link_dimension` with dependency preview, formula and unit checks, cycle detection and verified native length links. See [Stage 4 validation](docs/dimension-links.md).

- Add `se_create_parametric_circle` with native diameter and centre offsets, extend circle inspection and share profile safeguards with polygons. See [live validation](docs/parametric-circles.md).

- Add `se_create_parametric_polygon` for corner-anchored Ordered profiles. Match perimeter and construction lines independently of native enumeration order. See [seven live fixtures and limitations](docs/parametric-polygons.md).

- Add read-only geometric discovery for single-solid Ordered Parts, including physical-edge grouping and explicit ambiguity handling.
- Use native Hole2d placement and require successful profile validation for through_all_ex.
- Document scoped live measurements and limitations in [geometric selection](docs/geometric-selection.md).

## 0.1.4

- Promote the accepted v0.1.4rc3 implementation with stable metadata and scoped Solid Edge 2021 release documentation.
- Include the verified SE2021 rectangular pattern rejection and the tested Ground relation label correction.

## 0.1.4rc3

- Reject MCP rectangular pattern creation on Solid Edge 2021 before any native constructor call. Preserve existing behavior on other versions and the 134-tool manifest.
- Document the SE2021 support exclusion, the unresolved v0.2 pattern defect, and the scoped validation record.

## 0.1.4rc2

- Bind the legacy SE2021 rectangular pattern constructor to its typed COM interface. Record the constructor and failure stage without retrying a native write. Live acceptance of the correction is pending.
- Report the native Ground relation type as Ground in Assembly relation list and detail readbacks.

## 0.1.4a6

- Add opt-in native Ordered Sketch creation and explicit Sketch-owned profile inspection, rebinding and length dimensions.
- Add guarded construction-line creation, a single fixed origin datum and native keypoint coincidence for positioning.
- Prepare offline-qualified supervised native standalone Sketch test validation. Standalone sketch persistence and centred solid regeneration await live acceptance.

## 0.1.4a5

- Add guarded rebinding to an existing native Ordered Part profile without adding sketches, validating closure or modifying geometry.
- Preserve queued profile identity on repeated selection. Native editability remains a separate supervised check.
- Record the SE2021 Save As persistence failure for the unattached unconsumed ProfileSets test profile.

## 0.1.4a4

- Add `sketch_dimension` for inspection and guarded native driving length dimensions on an existing Ordered Part profile.
- Verify added COM identity, line attachment, driving status and native variable association. Report partial mutations without deleting or recreating a dimension.
- Document Part4 preservation and the supervised dimension and regeneration procedure. Live acceptance is pending.

## 0.1.4a3

- Classify SE2021 COM declarations and guard release-dependent methods before invocation.
- Record the supervised live validation matrix.

## 0.1.4a2

- Add the legacy rectangular pattern binding and correctly label extracted type libraries.
- Record the SE2021 COM compatibility and native Hole audit.

## 0.1.4a1

- Consolidate the Tyler and ZachyLee source changes for offline development validation.

## v0.1.3 - Document Creation Compatibility

Development candidate. Supervised native creation validation is complete on Solid Edge 2021 build 221.00.00.114. Stable promotion remains pending.

- Pass the document ProgID and explicit template as separate arguments for native Part, Assembly, Sheet Metal and Draft creation. Retain the ProgID-only default path.
- Preflight explicit templates, verify the returned document and inventory growth, and report creation and readback failures with available HRESULTs. A partial result leaves the document in place for inspection.
- Verify that the returned, listed, and active documents share one new COM identity and that all pre-existing document identities are preserved.
- Treat the compound-storage header as lightweight preflight. Solid Edge validates the native template format.
- Retain the existing weldment restrictions and template-aware STEP import behavior.

## v0.1.2 - Template-Aware CAD Import

Development prerelease.

- Add explicit or application-default template selection to `import_file` while keeping the legacy plain-open path for bare calls.
- Resolve ambiguous template choices before translation. Report sanitized stage diagnostics and measure STEP Part design-solid bounds and volume after translation.
- Verify explicit and application-default template selection on Solid Edge 2021 with a generic AP242 Part. Confirm unresolved `auto` returns before translation. Record the difference between vertex-derived bounds and Solid Edge's reported bounding box.
- Verify automatic Part template resolution for a private AP214 import, native save and reopen, and integration into an assembly. Simplify Geometry was enabled. Complete supplier-surface equivalence remains unverified. [Validation results](docs/validation.md#v012)

## v0.1.1

- Recommend manually starting Solid Edge and explicitly passing `start_if_needed=false` in agent workflows.
- Retain the default `true` for existing callers. Restrict its startup fallback to a typed attach failure with outer HRESULT `MK_E_UNAVAILABLE`.
- Report attach, activation and information-read failures with sanitized diagnostics, original HRESULTs and fallback context.
- Add mocked connection and MCP compatibility tests. Retain all 125 tool registrations and the pinned dependency versions.

- Expanded the README with a capability comparison, compatibility evidence, setup and a generic parametric example.
- Added a public development roadmap and issue templates.
- Clarified startup trust boundaries, dependency integrity limitations and responsible security reporting.

## v0.1.0

- Initial development preview. Vendored Tyler Waglerâ€™s SolidEdge-MCP at `49384d030c087c643ca3332eb2134bffe393e84c` and packaged the existing six additive tools.
- Added local stdio configuration examples, pinned Windows/Python 3.13 dependencies, test instructions, and a document-targeting guide.
- Recorded the live Solid Edge 2021 scope for round, chamfer, and parametric rectangle workflows. Published fixture-independent results.
- The six tool implementations and their unit tests are unchanged from the validated baseline.
