# Changelog

Notable changes, newest first. Dates are the day the entry landed on the branch.

## 0.3.0 · 24 December 2026

- Add positions to create_hole for native groups of identical holes with one tree entry.
- Add `edge_layout` to create_hole for an aligned four-hole group with associative left and bottom edges.
- Enable native start chamfers and counterbore neck chamfers by default and extend the RC2 implementation with 25 optional create_hole inputs since v0.2.0. See the [stable notes](../docs/releases/v0.3.0.md).

- Update the Windows pin and uv lock for Docutils from 0.22.4 to 0.23.2 after two writer advisories. See the [dependency review](../docs/releases/v0.3.0-readiness.md#dependency-review).
- Document the catalog fit label retained after a shared bore diameter edit.

## 0.3.0rc2 · 24 December 2026

- Add optional hole_size, hole_subtype and hole_fit to create_hole for ISO Metric simple holes, counterbores and countersinks.
- Reapply geometry after catalog selection and verify native data after regeneration.
- See the [RC2 notes](../docs/releases/v0.3.0rc2.md) for defaults and limits.

## 0.3.0rc1 · 24 December 2026

- Extend create_hole with native Ordered Part holes, driving positions, recesses, tapers, drill points and optional physical metric M threads.
- Preserve the existing tool count, legacy calls and pinned dependencies. Report partial changes after failures.
- See the [candidate notes](../docs/releases/v0.3.0rc1.md) for scope and installation.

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

- Update the Extended distribution metadata and retain the Solid Edge 2021 rectangular Pattern exclusion.
- Use native Hole2d placement and profile validation for the scoped through-all route. See the [Extended release notes](../docs/releases/v0.2.0rc1.md) for the six additional tools.

## 0.1.4

- Promote the accepted v0.1.4rc3 implementation. Runtime code and the registered tool and resource definitions are unchanged.

## 0.1.4rc3

- Reject MCP rectangular pattern creation on Solid Edge 2021 before any native constructor call. Preserve existing behavior on other versions and the 134-tool manifest.
- Document the SE2021 support exclusion, the unresolved v0.2 pattern defect, and the scoped validation record.

## 0.1.4rc2

- Bind the legacy rectangular pattern constructor to the declared COM SAFEARRAY signature and retain the extended constructor path.
- Recognize the native Ground relation type in existing Assembly diagnostics. Tool schemas are unchanged.

## 0.1.4a6

- Release metadata for the Extended native Sketch and positioning tools. Core tool schemas are unchanged.

## 0.1.4a5

- Release metadata for the Extended development entry point's existing-profile selection tool. Core tool schemas are unchanged.

## 0.1.4a4

- Release metadata for the Extended development entry point's native Ordered Part sketch dimension tool. Core tool schemas are unchanged.

## 0.1.4a3

- Classify SE2021 COM declarations and guard release-dependent methods before invocation.
- Record the supervised live validation matrix.

## 0.1.4a2

- Add the legacy rectangular pattern binding and correctly label extracted type libraries.
- Record the SE2021 COM compatibility and native Hole audit.

## 0.1.4a1

- Consolidate the Tyler and ZachyLee source changes for offline development validation.

## 0.1.0rc1 - 2026-09-18

First release candidate. The `modernize` branch (September 2026) turned a server of
wired-up COM calls into one whose results are checked against Solid Edge 2026, and every
number below is measured by the commands in `reference/VERIFICATION_STATUS.md`.

### Changed

- FastMCP 2.x server with `instructions`, MCP annotations (`readOnlyHint`,
  `destructiveHint`) and tags on every tool. Every tool and resource runs on one STA COM
  worker thread; a lost Solid Edge is detected and reattached.
- Surface: 119 composite tools, 53 data resources, 2 guide resources, 4 prompts. Related
  calls dispatch on a `method`/`type`/`action` discriminator.
- Units at the tool boundary are meters and degrees throughout; cone half-angles, feature
  extents, the camera and angular variables no longer leak radians.
- Errors decode the COM HRESULT and say what was being attempted. Tracebacks only with
  `SOLIDEDGE_MCP_DEBUG=1`.
- Feature status, feature type and document type are reported by name, not as integers.

### Fixed

- More than 140 COM calls that could never have worked: members that exist on no
  interface, members read off the wrong interface, wrong argument counts, SAFEARRAY
  wrappers Solid Edge rejects, constants from the wrong enum, writes to read-only
  properties, and parameters declared and never read.
- Creators that reported `status: "created"` and built nothing. Every material-changing
  creator now snapshots the body's face count and volume, and every collection-backed
  creator (reference planes, surfaces, sketches, documents, etches, threads, drafts, face
  rotates, parts lists, bend tables) checks that its collection grew.
- Assembly-level cutouts, holes (with a `HoleData`) and protrusions; assembly relations and
  mate/align constraints through `AssemblyDocument.CreateReference`; sketches in assemblies
  (`AsmRefPlanes`).
- Sheet metal: synchronous flanges (with bend deduction), splits, thickens, slots, beads,
  lofted flanges. Part: face rotates, the delete-blend planar guard, mirrors
  (volume-checked), lofts and sweeps with real `Origins`, helix cutouts, primitives.
- Drafts: dimensions by the element under a point, drawing views, layers, text box height,
  balloon positions, paper size in millimetres, symbol file origin read back, select-all.
- Variables: units and angle handling, rename, search, dimensions found by display name.
- Modal dialogs that hung the server: overwrite prompts (every write goes through
  `guard_overwrite`), the missing weldment template, the 3D-draw notice raised by
  structural frames.
- New tool `draw_3d_line`; structural frames run along 3D sketch lines.

### Refused with evidence

- 49 `create_*` methods return `unsupported: True` before touching COM, each carrying the
  Solid Edge defect, crash or UI-only selection behind it: swept surfaces and auto
  simplify (crash the process), lofted and bounded surfaces, threads on an existing
  cylinder, ordered flanges and louvers, contour flanges, blends, wires, assembly patterns
  and mirrors. See `reference/VERIFICATION_STATUS.md`.

### Tooling

- Structural audits, six against the scraped type libraries and four against the source
  tree alone: COM member names, receivers, signatures, enum arguments, refused writes,
  `hasattr` probes, swallowed writes reported as applied, dead parameters, duplicate mixin
  methods, and published counts that fail when they drift.
- `scripts/live_sweep.py` drives all 119 tools against a live Solid Edge and records the
  outcome in `reference/LIVE_SWEEP.md`: 116 OK, 16 honest refusals, 2 deliberate error
  probes across 134 cases.
- 80 integration tests, each mutation-tested when written, with part, sheet metal,
  assembly and draft fixtures; 2,969 unit tests.
