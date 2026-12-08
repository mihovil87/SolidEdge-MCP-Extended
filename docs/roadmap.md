# Public development roadmap

This roadmap describes the intended direction of SolidEdge-MCP-Extended. All future scopes are provisional and depend on evidence from live Solid Edge testing. Release numbers are targets, not dates or guarantees.

| Target | Scope | Status |
| --- | --- | --- |
| v0.1.0 | Six additive tools for selected-edge features, parametric rectangles, sketch inspection and document targeting | Released development preview |
| v0.1.1 | Attach-only workflow guidance, structured connection diagnostics and narrowed startup fallback with the legacy default | Released development preview |
| v0.1.2 | Template-aware foreign CAD import with live AP242 and AP214 Part validation on Solid Edge 2021 | Development prerelease |
| v0.1.4a6 | Persistent native Ordered Part sketches, driving sketch dimensions, parametric centering and solid regeneration | Live acceptance complete on Solid Edge 2021 |
| v0.1.4rc1 | Release-candidate qualification of the frozen v0.1.4 feature set | Live testing concluded |
| v0.1.4rc3 | SE2021 support scope excludes MCP rectangular pattern creation and preserves the 134-tool interface | Final release candidate accepted. Stable deployment and publication await approval |
| v0.1.4 | Stable metadata and package prepared from accepted rc3 | Local release prepared. Deployment and publication await approval |
| v0.2.0 | Geometric selection, advanced native parametric sketches, shared driving variables, multi-profile cutouts | Planned |
| v0.3.0 | Native Hole features, including investigation of simple holes, counterbores, countersinks and thread specifications | Planned research |
| v0.4.0 | Assembly relationships, component verification and interference detection | Planned |
| v0.5.0 | Native engineering drawings, dimension retrieval, BOM and drawing updates | Planned |
| v0.6.0 | Physical properties, interoperability and wider compatibility checks | Planned |
| v0.7.0 | Advanced modelling and Synchronous operations | Planned research |
| v1.0.0 | Mature, documented and systematically validated engineering workflow | Long-term target |

## v0.1.4 feature freeze

Live validation verified native standalone Sketch persistence, centred sketch and solid regeneration, and post-reopen parameter changes.

RC1 live regression testing has concluded. The rc2 Ground readback passed, and the native pattern invocation continued to fail on SE2021. The approved v0.1.4rc3 scope excludes that route and retains unresolved SE2021-020 for v0.2. The targeted live rejection passed. Stable deployment and publication await separate approval. Remaining enhancements and untested variants stay deferred to future versions and deployment maintenance.

## Next: v0.2.0

- Geometric face and edge selection by measured properties, with ambiguity handling.
- Parametric polygons and circles using native driving dimensions.
- Shared variables and dimensional dependencies.
- Finite and through-all multi-profile extruded cutouts.
- Parametric circular cutout arrangements.
- Measured regeneration, persistence and regression tests.

Circular cutouts are native **ExtrudedCutout** features, not necessarily native **Hole** features. Native Hole development is a separate investigation. Existing upstream tools will be reused wherever suitable; an exposed tool is not necessarily a supported method on every version.

## Cross-cutting priorities

- Preserve upstream attribution and minimize unnecessary changes to the inherited implementation.
- Improve compatibility documentation, reproducible examples and contribution guidance.
- Review startup execution and dependency provenance, test runtime behavior in isolation, and strengthen release integrity.
- Keep CAD tools general-purpose so they can be used in supervised agentic engineering workflows. Unattended task orchestration is not part of the current release.

## Validation gate

Before claiming a new capability is supported, document the tested Solid Edge build, intended native feature, measured geometry or relationships, independent parameter changes where applicable, save/reopen behavior, limitations and regression tests. Distinguish tool registration, offline tests, live verification and security review. Prefer generic disposable fixtures and avoid publishing proprietary CAD or machine-specific logs.

Feedback and collaboration are welcome through [GitHub Issues](https://github.com/mihovil87/SolidEdge-MCP-Extended/issues). See [current validation](validation.md).
