# Changelog

## v0.1.1 — unreleased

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
