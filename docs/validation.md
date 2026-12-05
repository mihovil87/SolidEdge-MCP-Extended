# Validation scope

## v0.1.1 connection patch

Offline validation on Windows with 64-bit CPython 3.13.18 passed 36 custom tests (24 new) and 2,894 inherited tests. The inherited run skipped 75 cases and deselected 80 integration cases. Offline stdio checks compared the candidate with the approved baseline and verified 125 tool registrations with matching schemas and defaults, 40 resources, 15 resource templates and four prompts.

Live validation through `solidedge-dev` verified successful attachment to Solid Edge 2021 Community Edition build `221.00.00.114` with `start_if_needed=false`. The validation recorded `connected=true` and `activation_attempted=false`, and discovered 125 tools.

Startup fallback is covered by mocks and remains unverified live. The live negative attach-only test and new geometry and persistence tests were outside this run. The original native exception remains unresolved.

## v0.1.0 live baseline

Live validation used the registered 125-tool MCP server on Solid Edge 2021, build `221.00.00.114`. These results summarize the measured response records. Rectangle body measurements are expressed relative to their original fixture to avoid publishing project-specific geometry. The recorded live results below are from the original fixture. The generic 100 × 80 × 6 mm coupon in the public harness has yet to be run live.

| Live case | Measured result |
| --- | --- |
| Native Ordered round | Returned `verified`, created one cylindrical face, and measured a 3.000 mm radius. Solid volume increased by 115.885 mm³ on the inside round. |
| Native Ordered external chamfers | Returned `verified` for five selected edges, generated five planar faces, and removed 37.500 mm³. The expected 36-edge signature persisted after save and reopen. The exact aggregate comparison differed only in the last reported digits of the volume values. The standalone volume changed from 41,118.384991765386 to 41,118.38499176539 mm³ (about 7 × 10⁻¹² mm³), and the body volume differed by the same floating-point scale. Bounds, feature list, modeling mode, face data, and edge data compared equal. |
| Centred XY profile | Returned validation code `0`. The inspectors read four outline lines, a construction diagonal, a fixed origin point, seven keypoint coincidences, two horizontal relations, two vertical relations, one fix relation, and two driving dimensions. |
| Positive extrusion and independent edits | The solid was centred in XY, with its bottom face at Z = 0 and its upper face at positive Z. Width-only and depth-only edits each measured a selected-axis and volume ratio of 1.0285714, with the other dimensions unchanged. The thickness-only edit measured a Z extent and volume ratio of 1.25, with the XY bounds unchanged. Every restore recovered the original bounds and volume. |
| Native persistence | Reopened the saved Ordered part, identified its live target again, and repeated all three edit-and-restore trials. Both inspectors recovered the same geometry and relations using the protrusion selector. |

## Tested and untested behavior

- The six custom tools were exercised across the cases above. The inherited connection, document operations, variable edits, body queries, and extrusion supported those workflows. The 125-tool count is the registered surface, and does not imply live verification of all inherited tools.
- No new live validation covers alternative planes, arbitrary imported or multi-body parts, Synchronous modeling, other Solid Edge releases, or other Python versions.
- The profile interface does not expose a numerical solver DOF count. Closed-profile code `0` establishes profile validation.
- Topology indices can change after a geometry edit. Edge verification checks valid solid geometry and feature-specific properties. Review [targeting and failure handling](../SECURITY.md) before saving a result.
- One standalone harness attempt hit an MCP response serialization error. Another failed to attach to a running Solid Edge process. The successful live geometry and persistence validation used the registered MCP server in the interactive desktop session.
