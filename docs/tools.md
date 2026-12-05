# Custom MCP tools

The six tools below are added to the 119 inherited tools. Use the same registered server for rectangle creation, sketch inspection, and Tyler’s `create_extrude`, which consumes the queued profile. Length arguments use metres.

## Connection preflight

Start Solid Edge manually. Call `manage_connection(action="connect", start_if_needed=false)` and check the returned version and caption. Check the document list before selecting a working copy.

The result includes `activation_attempted`. On failure, `status` is `error` and `error` is a sanitized summary. The `stage` identifies where the failure occurred.

| Stage | Operation |
| --- | --- |
| `attach` | Get a running Solid Edge application proxy. |
| `activation` | Request a proxy through the permitted startup fallback and set it visible. |
| `information_read` | Read the attached application's version, visibility or caption. |

`hresult` contains the original unsigned COM code in hex when available. `effective_hresult` carries a distinct inner code if COM returned a dispatch exception with a nested HRESULT. `attach_error` preserves the first failure if fallback was attempted. Raw exception strings, COM descriptions and tracebacks are omitted from connection diagnostics to protect local data.

Explicit `false` prevents startup fallback. The inherited backend still attempts to set `Application.DisplayAlerts=False` after obtaining the application proxy, so attach-only mode can change application settings. The legacy `true` default (including omission) permits one fallback attempt after typed `MK_E_UNAVAILABLE`. This outcome is consistent with both an absent instance and a running object inaccessible to the current Windows context. Access-denied and other unexpected errors return diagnostics without attempting activation. See [safe recovery](../SECURITY.md#connection-preflight-and-recovery).

## Foreign CAD import (v0.1.2)

`import_file(file_path, target_type=None, template=None)` retains plain
`Documents.Open` when both options are omitted or null. This legacy route can
fail on Solid Edge 2021. Agents should establish native document type and the
template standard before translating STEP and other formats that need a template.
Use explicit requirements first, approved project conventions second, and reliable
context third. Ask a focused question if consequential intent remains ambiguous.
STEP source units and model or body count do not determine the native template.

- `template` is a verified installed template's absolute path. Its native
  extension must match any explicit non-auto type. For example,
  `import_file(file_path="C:/fixtures/block.step", target_type="part", template=verified_template)`,
  where `verified_template` is the actual installed Part template path.
- `target_type` accepts `part`, `assembly`, `sheet_metal`, `draft`, or `auto`.
  A concrete type alone reads the Solid Edge application default when the project's
  required standard permits that default. `auto` uses an explicit template's
  native extension or asks for input. The enum and suffix mapping is Part
  (1, `.par`), Draft (2, `.dft`), Assembly (3, `.asm`) and Sheet Metal (4, `.psm`).
- If units or a specific standard matter and the installed default's standard
  remains uncertain, supply the operator-verified template path. There is no
  `template_system` input. The server checks path readability and native suffix,
  with the actual document type checked after translation. File preflight cannot
  prove template contents, unit settings, or translatability.
- For v0.1.1, the existing explicit-template workaround is
  `open_document(method="with_template", file_path=..., template=...)`.
  Select this route before translating.

The template-aware response reports `status: input_required` and
`import_attempted: false` for unresolved selection, with a reason, message,
supported targets and template extensions. A successful response retains
`status: imported`, `path`, `name` and `type`, and includes the resolved
`template`, `template_source` (`explicit` or `application_default`),
`target_type` and `verification`. For STEP Parts, `verification` checks
design solids and contains their count, aggregate bounds in metres and summed
volume in cubic metres. The caller still compares those measurements against
expected geometry. For STEP-001, the Solid Edge bounding box extended
0.0025 mm beyond the vertex-derived bounds on each side. Use vertex-derived
measurements when checking tight tolerances on this fixture.
[Live validation results](validation.md#v012-release-candidate)

Other type and format combinations report
`verification.status: not_performed` after identity and type readback.

Failures include `stage` (`preflight`, `template_resolution`, `translation`,
`document_information` or `verification`), `reason`, a sanitized `error`,
and flags for attempted translation, possible document existence and
translation success. COM failures preserve the unsigned outer `hresult` in
hex and a distinct `effective_hresult` when available. `status: partial`
means translation was attempted and state needs inspection, including if
translation returned a document but readback failed. Suspend writes and seek
operator authorization to resume. The import operation never automatically
retries, saves, closes or deletes documents.

## Custom tool reference

| Tool | Parameters | Behavior |
| --- | --- | --- |
| `se_identify_active_document` | None | Reads the active document’s name, full path, document type, dirty and read-only flags, and a session-local target token. The same still-active COM document can return the same token. |
| `se_create_edge_round` | `target_token` (string), `edges` (list of edge selectors), `radius` (positive finite number) | Creates an Ordered round on selected edges of a single solid model. Verifies a valid solid, volume change, generated cylindrical faces, and their radii. |
| `se_create_edge_chamfer` | `target_token` (string), `edges` (list of edge selectors), `setback` (positive finite number) | Creates an equal-setback external chamfer on selected edges of a single solid model. Verifies planar generated faces and positive material removal on a valid solid. |
| `se_create_parametric_rectangle` | `target_token` (string), `width`, `height` (positive finite numbers), `width_variable`, `height_variable` (strings), `plane` (default `"XY"`) | Creates a centred Ordered rectangle with named driving dimensions and queues its closed profile. `plane` accepts `"XY"`, `"YZ"`, `"XZ"`, or a one-based reference-plane index. |
| `se_get_sketch_geometry` | `profile_set_index=0`, `protrusion_index=0`, `model_index=1` (integers) | Reads line endpoints, point coordinates, and construction flags in local sketch coordinates. |
| `se_get_sketch_constraints` | `profile_set_index=0`, `protrusion_index=0`, `model_index=1` (integers) | Reads native relation types and participants and dimension names, driving flags, and values. The numerical DOF field returns `null`. |

### Selectors and return values

- An edge selector takes zero-based integer `face_index` and `edge_index`, where the edge is indexed within the selected face. Optional `endpoints` takes two XYZ triples in metres, in either order. The server rejects duplicate physical edges and checks supplied endpoints at a tolerance of 0.0000001 m.
- The two sketch inspectors use the active profile when both selectors are zero. Pass one positive `profile_set_index` to read the first profile in that set, or one positive `protrusion_index` to read the profile of an Ordered extrusion in `model_index`. These selections are one-based and mutually exclusive.
- Rectangle dimension names must be distinct case-insensitively, begin with a letter or underscore, and contain only ASCII letters, digits, or underscores. Use new variable names in the target document.
- Edge operations return `verified` with generated face count and `volume_mm3` on success. A failure returns a stage and `may_have_modified`. Rectangle creation returns `created`, `validation_code`, selector indices, and variable names on success. A failed cleanup can require manual inspection.

### Safe example workflow

Start Solid Edge manually and call `manage_connection(action="connect", start_if_needed=false)`. Create a disposable native Ordered part, then identify the active document. Use the returned token to create an XY rectangle. A generic example is `width=0.100`, `height=0.080`, `width_variable="CouponWidth"`, `height_variable="CouponDepth"`. Inspect the sketch and check `validation_code=0`, then use Tyler’s `create_extrude` on the same connection. Read body bounds and volume to verify the result and extrusion direction. After save and reopen, re-identify the document and select the extrusion profile with the appropriate protrusion index. [Document-targeting requirements](../SECURITY.md)
