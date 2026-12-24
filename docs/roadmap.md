# Public development roadmap

This roadmap describes the intended direction of SolidEdge-MCP-Extended. All future scopes are provisional and depend on evidence from live Solid Edge testing. Release numbers are targets, not dates or guarantees.

| Target | Scope | Status |
| --- | --- | --- |
| v0.1.0 | Six additive tools for selected-edge features, parametric rectangles, sketch inspection and document targeting | Released development preview |
| v0.1.1 | Attach-only workflow guidance, structured connection diagnostics and narrowed startup fallback with the legacy default | Released development preview |
| v0.1.2 | Template-aware foreign CAD import with live AP242 and AP214 Part validation on Solid Edge 2021 | Development prerelease |
| v0.1.4a6 | Persistent native Ordered Part sketches, driving sketch dimensions, parametric centering and solid regeneration | Live acceptance complete on Solid Edge 2021 |
| v0.1.4rc1 | Release-candidate qualification of the frozen v0.1.4 feature set | Live testing concluded |
| v0.1.4rc3 | SE2021 support scope excludes MCP rectangular pattern creation and preserves the 134-tool interface | Final release candidate accepted |
| v0.1.4 | Stable metadata and package prepared from accepted rc3 | Released; stable deployment and read-only smoke test accepted on SE2021 |
| v0.2.0 | Geometric selection, advanced native parametric sketches, shared driving variables, multi-profile cutouts | [Integrated development validation passed](integrated-validation.md). [v0.2.0 release notes](releases/v0.2.0.md) |
| v0.3.0 | Native Ordered Part holes, metric M threads, chamfers and editable groups | [Stable build validated locally on Solid Edge 2021](releases/v0.3.0-readiness.md). [Stable release notes](releases/v0.3.0.md) |
| v0.4.0 | Assembly relationships, component verification and interference detection | Planned |
| v0.5.0 | Native engineering drawings, dimension retrieval, BOM and drawing updates | Planned |
| v0.6.0 | Physical properties, interoperability and wider compatibility checks | Planned |
| v0.7.0 | Advanced modelling and Synchronous operations | Planned research |
| v1.0.0 | Mature, documented and systematically validated engineering workflow | Long-term target |
| v2.0.0 | Small AI Compatibility: agent-efficient interfaces and deterministic modelling workflows for smaller local models | Planned architectural milestone after v1.0 |

## v0.1.4 feature freeze

Live validation verified native standalone Sketch persistence, centred sketch and solid regeneration, and post-reopen parameter changes.

RC1 live regression testing has concluded. The rc2 Ground readback passed, and the native pattern invocation continued to fail on SE2021. The approved v0.1.4rc3 scope excludes that route and retains unresolved SE2021-020 for v0.2. The targeted live rejection passed. Stable deployment and public publication completed on 8 December 2026. See the [v0.1.4 release](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.1.4) and [readiness record](releases/v0.1.4-readiness.md). The released tag remains immutable. Remaining enhancements and untested variants stay deferred to future versions and deployment maintenance.

## v0.2.0 release scope

- Geometric face and edge selection by measured properties, with ambiguity handling.
- Parametric polygons and circles using native driving dimensions.
- Shared variables and dimensional dependencies.
- Finite and through-all multi-profile extruded cutouts.
- Parametric linear, rectangular and circular cutout arrangements.
- Measured regeneration, persistence and regression tests.

The v0.2.0 cutout arrangements create **ExtrudedCutout** features. v0.3.0 extends the existing **create_hole** tool to create native Hole features.

SE2021-020 remains open. The [v0.2.0 release scope](releases/v0.2.0.md) excludes native rectangular Pattern creation on SE2021. Retain the guard until a replacement is qualified.

## v0.3.0 support scope

The [native Hole guide](native-holes.md) covers finite and through-all holes, recesses, drill points, tapers, driven positions and metric tapped holes. The release includes ISO Metric catalog selection for simple and recessed holes, default start chamfers and counterbore neck chamfers.

Use [edge-driven layouts](native-holes.md#edge-driven-mounting-layout) for four aligned holes or [multiple positions](native-holes.md#multiple-positions) for a shared definition at arbitrary centers. Both use a native hole group. The separate rectangular Pattern command remains disabled on Solid Edge 2021. See the [live tests](validation.md#multi-position-holes).

## v2.0.0 — Small AI Compatibility

The goal is to make the mature CAD capabilities established by v1.0 usable by smaller locally hosted language models. This is a separate architecture milestone, not an expansion of the current v0.2 feature scope. Candidate designs include:

- Focused, configurable tool exposure and on-demand capability discovery; retain access to qualified low-level operations and consider backward compatibility.
- Typed, deterministic composite modelling workflows with compact results and explicit verification, provenance and partial-failure reporting.
- Lower schema and response token overhead, with benchmarks for context consumption, model task success, tool-call counts, native geometry, regeneration, execution time and recovery.
- Safe structured multi-operation execution. Do not promise transactional rollback, dry runs or unattended writes unless Solid Edge-specific mechanisms are demonstrated on disposable fixtures.

[SolidCraft](https://docs.solidcraft.io/) is a comparative research reference for command discovery, constrained parametric modelling and efficient agent workflows. Its [MCP guide](https://docs.solidcraft.io/guide/mcp.html) describes approaches worth studying; documented capabilities are not independent validation or a commitment to port code. The underlying CAD architectures differ. Use comparable fixtures before making comparative reliability claims. No engine migration or change to the agreed v0.x–v1.0 feature sequence follows from this research.

## Cross-cutting priorities

- Preserve upstream attribution and minimize unnecessary changes to the inherited implementation.
- Improve compatibility documentation, reproducible examples and contribution guidance.
- Review startup execution and dependency provenance, test runtime behavior in isolation, and strengthen release integrity.
- Consider machine-readable capability inventories, read/write risk classification, dependency vulnerability checks, SBOMs and CAD-independent interface inspection as proposed release-hardening work. Evaluate external static-analysis findings on their evidence, not their score; static analysis is not a security certification or live CAD validation. These proposals require scope review before implementation.
- Keep CAD tools general-purpose so they can be used in supervised agentic engineering workflows. Unattended task orchestration is not part of the current release.

## Validation gate

Before claiming a new capability is supported, document the tested Solid Edge build, intended native feature, measured geometry or relationships, independent parameter changes where applicable, save/reopen behavior, limitations and regression tests. Distinguish tool registration, offline tests, live verification and security review. Prefer generic disposable fixtures and avoid publishing proprietary CAD or machine-specific logs.

Feedback and collaboration are welcome through [GitHub Issues](https://github.com/mihovil87/SolidEdge-MCP-Extended/issues). See [current validation](validation.md).
