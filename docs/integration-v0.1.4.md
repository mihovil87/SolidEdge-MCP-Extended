# v0.1.4a1 upstream integration

## Source comparison

| Source | Revision | Relationship |
| --- | --- | --- |
| Tyler Wagler, `master` | `49384d030c087c643ca3332eb2134bffe393e84c` | Fork point and source of the vendored snapshot |
| ZachyLee, `main` | `8329f3cb2ba5b79c45804a1131ed778c926d0494` | Fork tip assessed for selective integration |

Both public default branches matched the previously reviewed revisions at fetch time. Their Git merge base is the Tyler revision above. The Extended history vendors Tyler's tree under `upstream/` and has no Git merge base with the public repositories. The comparison used Tyler's root tree, the local `HEAD:upstream` subtree, and ZachyLee's root tree with end-of-line whitespace ignored. Local code outside the vendored tree was reviewed independently. [Tyler source](https://github.com/tylerwagler/SolidEdge-MCP/tree/49384d030c087c643ca3332eb2134bffe393e84c) · [ZachyLee source](https://github.com/ZachyLee/Designcenter-Solid-Edge-MCP/tree/8329f3cb2ba5b79c45804a1131ed778c926d0494)

Tyler's geometry verification and snapshots, collection-growth decorators, type-library scraper, COM audits, diagnostics, B-rep interrogation, constraints, dimensions, variables, assembly support, and offline and live test infrastructure were already present. The integration keeps the local document and drawing compatibility work, native template discovery and management, provenance, open-world annotations, custom document identity and face-local selection checks, STEP import, and overwrite and connection policies. The pre-existing roadmap edits remain in the working tree.

## Ported behavior and decisions

| Fork commit | Local result |
| --- | --- |
| `32d4840` | `draw_profile` plans lines and arcs before writing, supports metres by default and explicit millimetres, and reports winding, signed area, and partial COM progress. Drawing requires a fresh active-document read. |
| `29aba27`, `288cfbd` | Selected feature replies report measured volume, signed change, and bounds when COM can provide readings. Spatial context labels the extrusion directions measured on SE2026. |
| `eba8f75` | Finite symmetric cutouts pass `igSymmetric` with total depth. Through-all symmetric cutouts pass `igBoth`. Other cutout methods retain their original supported direction set. |
| `cad32e1` | The single COM worker rejects concurrent calls while busy and quarantines COM after a timeout. `manage_dialog` lists dialogs for the recorded Solid Edge process and reports recovery status outside COM. The operator responds in Solid Edge. The inherited structural-frame automatic OK click was removed. |
| `0da270a` | The geometry verifier reports possible residual feature names on a no-effect result. Candidate names are advisory. Automatic deletion is disabled and the reply reports an empty `removed_features` list. |
| `a4145ee` | Variable and dimension readbacks classify units while preserving raw values. STL export compares mesh size with the source body and reports the inferred file unit or `unverified`. Exported coordinates are preserved. |

The fork's global millimetre conversion, STL rescaling, programmatic dialog clicks, automatic post-timeout resumption, automatic deletion, cross-platform pywin32 substitutes, and upstream packaging and guide rewrites were excluded. Existing clients retain metre defaults. The default COM wait limit is 120 seconds, configurable through `SOLIDEDGE_MCP_CALL_TIMEOUT`. A nonpositive value disables the deadline. After a timeout, the worker may still finish the original operation. Resolve any dialog in Solid Edge, wait for the worker to finish, verify the affected document's identity, geometry, feature tree and save state, then restart the development server. Legacy cached-document behavior remains for inherited callers. New profile writes refuse that fallback.

## Offline validation

The v0.1.3 baseline documentation records supervised SE2021 legacy-mode acceptance and identifies managed-template profile qualification as deferred. Historical STEP evidence covers AP242 and AP214 Part workflows. See the [validation record](validation.md) and [changelog](../CHANGELOG.md).

Python compilation and import smoke tests passed on Windows with CPython
3.13.18. The offline unit and custom suites passed 3,390 tests with 75 skips
and zero failures. Live integration and manual scripts were excluded.
The first run encountered sandbox access errors under Windows' default
pytest temporary directory. The passing run used a workspace-local
temporary directory.

```powershell
$env:PYTHONPATH = 'upstream/src;custom'
.venv/Scripts/python -m pytest -q upstream/tests/unit custom --basetemp .pytest_cache/v014-check
```

Compared the extended entry point against v0.1.3 using FastMCP registrations. The count increased from 127 to 129 with `draw_profile` and `manage_dialog`. All 127 existing names and annotations matched. The sole existing input-schema change adds `Symmetric` to `create_extruded_cutout.direction`, keeping its `Normal` default.

## SE2021 type-library extraction and audit

Run from the root using the development interpreter. The dump is ignored by Git. Use a fresh output location or first preserve any existing local dump. An absolute install path lets the scraper read type libraries without registering them or starting Solid Edge. [Microsoft LoadTypeLib documentation](https://learn.microsoft.com/en-us/windows/win32/api/oleauto/nf-oleauto-loadtypelib)

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$install = 'C:\Program Files\Siemens\Solid Edge 2021'
& $python upstream/scripts/scrape_typelibs.py --install-dir $install `
    --output upstream/reference/typelib_dump.json --summary .pytest_cache/se2021-typelib.md
$checks = @('audit_com_signatures', 'audit_com_receivers', 'audit_com_enum_args',
    'audit_com_writes', 'audit_com_hasattr', 'audit_dead_params',
    'audit_reported_writes', 'audit_tool_dispatch')
foreach ($check in $checks) {
    & $python "upstream/scripts/$check.py"
}
```

The local extraction read 38 of 39 libraries and found 2,112 interfaces. `FEAAnalysisAdaptor.tlb` failed with `TYPE_E_CANTLOADLIBRARY`. The audits reported zero precise signature findings, three loose signature findings, and 19 receiver findings. They checked 222 enum arguments and 24 resolved property writes without findings. The loose signature findings concern swept cutout and sheet-metal multibody calls. Receiver findings include thin-wall creators, patterns, mirror, reference planes and sheet-metal calls. These reports are triage input. A zero exit code on the audit scripts does not imply a clean compatibility review. Local audit logs and extraction files are under `.pytest_cache/`.

## Proposed supervised SE2021 validation

| Area | Acceptance evidence on disposable fixtures |
| --- | --- |
| Profiles and targeting | Draw mixed arcs and lines, compare area and closure, switch documents before a profile write, and check partial-write reporting under operator supervision. |
| Extrusion and cutouts | Verify Top, Right and Front direction with measured bounds. Compare finite and through-all symmetric cuts to analytical volume and bounds. Check no-effect candidates and feature-tree retention. |
| Measurements and STL | Verify signed volume change, bounding boxes against vertices, and raw variable types. Determine ASCII and binary STL units across export settings, including an unverifiable export. |
| Modal and timeout recovery | Trigger a supervised dialog. Verify process scoping, busy rejection, quarantine after completion, operator document inspection and recovery by restart. |
| Regression workflows | Recheck native templates and provenance, STEP AP242/AP214 Part import, identity guards, face-local edges, six custom tools, assembly placement and a structural-frame operation. |

SE2026 fork measurements require SE2021 confirmation. Type-library coverage, assembly export unit inference, modal control text across Windows security boundaries, managed template deployment qualification and an automated engineering-state recovery checkpoint remain open. No live CAD acceptance was performed in this integration.
