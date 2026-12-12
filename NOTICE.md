# Notices

The v0.2.0rc4 candidate disables FastMCP version checks in the vendored server launcher, updates the package version and modifies the vendored `backends/features/_holes.py` and `tests/unit/test_features_holes.py` for native through-all hole placement and validation on SE2021. Geometric selection and registration live under `custom/`.

SolidEdge-MCP-Extended incorporates [SolidEdge-MCP by Tyler Wagler and the original SolidEdge-MCP contributors](https://github.com/tylerwagler/SolidEdge-MCP/tree/49384d030c087c643ca3332eb2134bffe393e84c). Copyright (c) 2026 SolidEdge MCP Contributors. The upstream MIT license remains in [upstream/LICENSE](upstream/LICENSE). The custom componentâ€™s original MIT license remains in [custom/LICENSE](custom/LICENSE).

The vendored upstream snapshot is from commit `49384d030c087c643ca3332eb2134bffe393e84c` (upstream tree `8f54d3e400a6e7a14acd0767c5d24b24b7b666af`). Three upstream reference documents were sanitized for redistribution. The live sweep uses a temporary-directory placeholder, and the two planning documents use relative links.

v0.1.1 locally patches `backends/connection.py` and `backends/errors.py` to enforce the connection policy at the existing backend entry point and preserve the outer COM HRESULT. This keeps the same singleton, COM worker and tool registration, avoiding a second connection implementation or a replacement tool. The connection tool's help text in `tools/connection.py`, the initialize and workflow guidance in `prompts/__init__.py` and the upstream README troubleshooting entry describe the revised connection policy. The upstream unit tests and dependency lock are unchanged. Extension regression tests live under `custom/`. Review these vendor changes against the pinned snapshot before release.

The v0.1.2 development prerelease adds optional inputs and help at the existing
`tools/documents.py` registration and adds `backends/template_import.py` for
preflight, resolution, staged diagnostics and verification. Small extractions
in `backends/documents.py` and `backends/connection.py` share the existing
`OpenWithTemplate` and `GetDefaultTemplatePath` calls while preserving the
legacy wrappers. Import guidance is added in `prompts/__init__.py`. These
changes reuse the installed server's COM worker, document management and
geometry access patterns. Regression tests live under `custom/`. The
source pin, licenses and dependency lock remain as documented above.
[STEP-001 provenance and validation](docs/validation.md#fixture-provenance-and-scope)

The private AP214 model and its native CAD derivatives are excluded from this
distribution. The validation documentation summarizes that workflow.

The v0.1.4 development prerelease selectively incorporates work by ZachyLee
from [Designcenter-Solid-Edge-MCP at 8329f3cb2ba5b79c45804a1131ed778c926d0494](https://github.com/ZachyLee/Designcenter-Solid-Edge-MCP/tree/8329f3cb2ba5b79c45804a1131ed778c926d0494).
Both external snapshots carry the same MIT notice, retained in
[upstream/LICENSE](upstream/LICENSE). See the [integration record](docs/integration-v0.1.4.md)
for the source ancestry and local adaptations.

Solid Edge is a Siemens product. This project is independent. A local licensed installation provides Solid Edge and its COM type libraries.
