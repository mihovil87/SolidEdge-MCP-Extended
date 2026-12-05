# Changelog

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

- Initial development preview. Vendored Tyler Wagler’s SolidEdge-MCP at `49384d030c087c643ca3332eb2134bffe393e84c` and packaged the existing six additive tools.
- Added local stdio configuration examples, pinned Windows/Python 3.13 dependencies, test instructions, and a document-targeting guide.
- Recorded the live Solid Edge 2021 scope for round, chamfer, and parametric rectangle workflows. Published fixture-independent results.
- The six tool implementations and their unit tests are unchanged from the validated baseline.
