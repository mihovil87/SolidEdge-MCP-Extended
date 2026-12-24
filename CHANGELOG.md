# Changelog

This changelog covers releases published on GitHub, including public prereleases. Each entry summarises what changed since the previous public release. Dates are in UTC.

## v0.3.0 · Native holes and editable mounting layouts

Use `create_hole` to place a single native hole or a group of identical holes in an Ordered Part. All 25 new inputs are optional. Calls that omit `hole_type` retain the existing workflow.

- Select regular, counterbored, countersunk, pointed, tapered or tapped holes. Use ISO Metric sizes and fits for clearance holes and recesses, or supply dimensions directly.
- Choose metric M threads from seven installed catalogs and optionally generate physical thread geometry.
- Native holes use start chamfers by default where space permits. Counterbores also use neck chamfers. Each has an independent opt-out.
- Use [`edge_layout`](docs/native-holes.md#edge-driven-mounting-layout) for a four-hole rectangle driven by two edge offsets and two pitches. Use [`positions`](docs/native-holes.md#multiple-positions) for other groups with a shared definition.
- Updated the Windows Docutils pin and lock to 0.23.2.

[Release notes](docs/releases/v0.3.0.md) · [Validation](docs/validation.md#v030) · [Known limitations](docs/known-limitations.md#v030-scope)

## [v0.2.0](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.2.0) · 12 December 2026

**Stable · Parametric profiles, linked dimensions and cutout layouts**

Six new tools bring the total to 140. You can now link the spacing of a mounting grid to the width of a plate and keep the pocket diameter independent.

- Find faces and edges by measured geometry with [`se_find_geometry`](docs/geometric-selection.md). It reports ambiguous matches so you can refine the selection.
- Create [polygons](docs/parametric-polygons.md) with named driving lengths and [circles](docs/parametric-circles.md) with a driving diameter and centre offsets.
- [Link dimensions](docs/dimension-links.md) with native formulas. Preview the effect and check units and circular dependencies before applying a link.
- Cut [multiple profiles](docs/multi-profile-cutouts.md) in one feature or preview and create [linear, rectangular and circular layouts](docs/cutout-arrangements.md). Layouts create an extruded cutout. Native rectangular Pattern creation remains disabled on Solid Edge 2021.
- Improved placement and profile validation for the tested native through-all Hole workflow.
- Migrated to FastMCP 3.4.14, disabled automatic update checks and updated pinned dependencies, including the MCP Python SDK to 1.30.0 and dnspython to 2.9.2. Tool calls now reject undeclared arguments.

[Release notes and examples](docs/releases/v0.2.0.md) · [Regeneration and save/reopen tests](docs/integrated-validation.md) · [Known limitations](docs/known-limitations.md)

## [v0.1.4](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.1.4) · 8 December 2026

**Stable · Editable Ordered sketches and document creation**

- Added five tools for creating standalone sketches, selecting existing profiles, inspecting sketch geometry, adding driving lengths and positioning geometry with construction lines, a fixed origin and coincident points.
- Improved creation of Part, Assembly, Sheet Metal and Draft documents from explicit templates. The server checks the template and verifies that the new document is active. If creation only partly succeeds, it leaves the document available for inspection.
- Integrated [upstream improvements](docs/integration-v0.1.4.md) to profile drawing, geometry checks and diagnostics. The server now registers 134 tools.
- Corrected the Ground relation label in assembly reports. On Solid Edge 2021, the server rejects unsupported rectangular pattern requests before attempting to modify the model.

[Release notes and tested workflows](docs/releases/v0.1.4.md)

## [v0.1.2](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.1.2) · 5 December 2026

**Prerelease · Template-aware CAD import**

- Added explicit and application-default template choices to `import_file`. Existing calls without template options still open files as before.
- Ambiguous template choices now stop the import before translation. STEP Part imports report solid bounds and volume for verification.
- Tested AP242 and AP214 imports on Solid Edge 2021, including a save, reopen and assembly insertion for the AP214 part. [Import guide](docs/tools.md#foreign-cad-import-v012) · [Validation results](docs/validation.md)

## [v0.1.1](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.1.1) · 5 December 2026

**Prerelease · Connection safety and diagnostics**

- Added an attach-only workflow. Start Solid Edge manually and pass `start_if_needed=false` to connect to the running session.
- Kept the existing startup default for compatibility and limited automatic launch to a specific COM connection failure.
- Improved error reports so users can distinguish connection, startup and application information failures. Added setup examples and security guidance.

## [v0.1.0](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.1.0) · 4 December 2026

**Prerelease · First public preview**

- Built on [Tyler Wagler’s SolidEdge-MCP](https://github.com/tylerwagler/SolidEdge-MCP/tree/49384d030c087c643ca3332eb2134bffe393e84c) with six additional tools for identifying the active document, rounding and chamfering selected edges, creating centred parametric rectangles, and inspecting sketch geometry and constraints.
- Published local MCP client examples, pinned Windows dependencies for Python 3.13 and the first Solid Edge 2021 test results.
