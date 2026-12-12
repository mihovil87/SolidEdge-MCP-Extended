# SolidEdge-MCP-Extended v0.2.0

**AI-assisted native CAD automation for Siemens Solid Edge**

[![Stable release](https://img.shields.io/badge/release-v0.2.0-blue)](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.2.0)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-blue)](#requirements)
[![Validation](https://img.shields.io/badge/live%20validation-Solid%20Edge%202021-blue)](docs/validation.md)
[![M8ven Score](https://m8ven.ai/badge/mcp/mihovil87/solidedge-mcp-extended)](https://m8ven.ai/mcp/mihovil87/solidedge-mcp-extended?s=readme)

> [!TIP]
> **Latest stable release · [v0.2.0](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/latest)**
>
> **[Download the v0.2.0 ZIP](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/download/v0.2.0/SolidEdge-MCP-Extended-v0.2.0.zip)** · [SHA-256 checksum](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/download/v0.2.0/SolidEdge-MCP-Extended-v0.2.0.zip.sha256) · [Quick start](#quick-start) · [Release notes](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.2.0)

SolidEdge-MCP-Extended is a local Model Context Protocol (MCP) server that lets compatible AI clients work with a licensed installation of Siemens Solid Edge. The goal is to create **native, editable, parametrically controlled CAD models**, not just static geometry.

[Version 0.2.0](docs/releases/v0.2.0.md) adds six tools for finding geometry, building parametric profiles, linking dimensions and creating cutout arrangements. See the [tool reference](docs/tools.md) and [validation scope](docs/validation.md).

This independent project builds on [Tyler Wagler's SolidEdge-MCP](https://github.com/tylerwagler/SolidEdge-MCP). v0.2.0 registers 123 core tools and 17 custom tools. Selected native Ordered Part workflows were verified on Solid Edge 2021. The original implementation is vendored at revision `49384d030c087c643ca3332eb2134bffe393e84c`; attribution and license details are in [NOTICE](NOTICE.md).

> **Compatibility.** Per-tool compatibility varies by Solid Edge release. This is not a security-certified product or a Siemens-endorsed project.

[Tool reference](docs/tools.md) · [Validation](docs/validation.md) · [Roadmap](docs/roadmap.md) · [Security](SECURITY.md)

## What is extended?

| Workflow | Inherited baseline | v0.1.0 extension |
| --- | --- | --- |
| Connection, documents, modelling, measurements and exports | 123 core tool registrations | Reuses the same server and COM worker |
| Document targeting | Existing document queries | Live COM identity and a session-local target token for custom writes |
| Rounds and chamfers | Existing face/all-edge workflows | Selected-edge Ordered round and external equal-setback chamfer, with geometry verification |
| Rectangular sketches | Basic rectangle and geometric constraints | Centred native rectangle with two named driving dimensions |
| Sketch inspection | Existing sketch queries | Geometry, native relations and driving dimension inspection, including supported consumed extrusion profiles |

The original v0.1.0 release introduced these six tools:

| Tool | Purpose |
| --- | --- |
| `se_identify_active_document` | Read live document identity and obtain a target token |
| `se_create_edge_round` | Round explicitly selected edges |
| `se_create_edge_chamfer` | Apply an external equal-setback chamfer to selected edges |
| `se_create_parametric_rectangle` | Create a centred closed sketch with named driving width and height |
| `se_get_sketch_geometry` | Inspect native sketch geometry |
| `se_get_sketch_constraints` | Inspect geometric relations and driving dimensions |

See [parameters, units and return values](docs/tools.md). General inherited capabilities and known unsupported operations are described in the [upstream README](upstream/README.md) and [verification status](upstream/reference/VERIFICATION_STATUS.md).

The v0.1.2 development prerelease adds template selection to `import_file`.
On Solid Edge 2021, explicit and application-default templates both imported
the same generic AP242 Part with matching vertex coordinates and volume within tolerance.
A private AP214 workflow verified automatic Part template resolution, native save and reopen,
and integration of the saved Part into an assembly. Simplify Geometry was enabled.
Complete supplier-surface equivalence remains unverified. [Foreign CAD import](docs/tools.md#foreign-cad-import-v012) · [Validation results](docs/validation.md#v012)

## How it works

```text
Compatible AI / MCP client (e.g. local Codex)
                  |
             local stdio
                  |
        SolidEdge-MCP-Extended
          /                 \
  Inherited tools       Custom tools
          \                 /
           Solid Edge COM worker
                  |
        Licensed Solid Edge on Windows
                  |
       Native CAD features and models
```

The server uses the local Solid Edge COM API; a running, licensed installation is needed for live CAD. The MCP client remains responsible for task orchestration and user approval. The server is not itself an autonomous design agent.

## Compatibility and evidence

On SE2021, v0.2.0 excludes MCP rectangular feature pattern creation. The tool returns a structured unsupported result before native feature creation. Live evidence covers selected workflows and argument variants. [Known limitations](docs/known-limitations.md) · [v0.2.0 release notes](docs/releases/v0.2.0.md)

| Environment | Evidence |
| --- | --- |
| Solid Edge 2021 Community Edition, build 221.00.00.114 | v0.1.2 validated STEP AP242 and AP214 Part workflows. v0.1.1 verified attach-only connection, and v0.1.0 exercised the six custom tools in live Ordered workflows. |
| Solid Edge 2025 / 2026 | Upstream project reports development against these versions; its documented live sweep used 2026. Extensions not independently live-tested on either version |
| Other Solid Edge releases | Not established for the extensions; compatibility reports welcome |
| Windows, 64-bit CPython 3.13.18 | Release environment used for validation |
| Other Python versions / non-Windows | Not validated for this distribution |

The recorded live results include an internal R3 round, five external chamfers, a centred parametric XY sketch and independent width, depth and extrusion-thickness edits. The saved native features and parameters were checked after reopen. Numerical sketch solver degrees of freedom were not measured.

v0.1.2 passed 71 custom tests and 2,894 inherited unit tests offline, with 75 inherited cases skipped. Integration and manual tests were outside the offline run. The interface comparison confirmed 125 tools, 40 resources, 15 resource templates and four prompts.

On the generic AP242 fixture, Solid Edge's reported bounding box extended 0.0025 mm beyond the vertex-derived bounds on each side and exceeded the fixture's extent tolerance. [Measurements and limitations](docs/validation.md)

## Requirements

- Windows with 64-bit CPython **3.13**. The release dependency set targets this interpreter; validation used Python **3.13.18**.
- A locally installed, licensed copy of Solid Edge for live CAD operations. Community Edition is a licensed validation target and its non-commercial terms apply. A separate commercial-license probe is unnecessary for connection preflight. Compatibility evidence is specific to the tested build and operations.
- Run the MCP server and Solid Edge in the same interactive Windows user session at compatible integrity levels. Use the validated 64-bit interpreter and pinned dependencies. A regular shell or sandbox can have a different identity, session, integrity level or interpreter even on the same machine.
- An MCP client offering local stdio server registration.
- The v0.2.0 source ZIP and its matching SHA-256 sidecar.

Python packages are installed separately. Solid Edge and Siemens COM type libraries are supplied by the user's installation. Do not run the server with administrator privileges merely to automate CAD.

## Quick start

### 1. Review and obtain the release

Review the source and [security guidance](SECURITY.md) before installing or registering any local MCP server. Tool-level approval does not prevent code from running at process startup.

Place the ZIP and sidecar together in a fresh directory. Open PowerShell there. Verify the SHA-256 value against the trusted release record before extraction.

```powershell
$zip = 'SolidEdge-MCP-Extended-v0.2.0.zip'
$expected = ((Get-Content "${zip}.sha256" -Raw).Trim() -split '\s+')[0]
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $expected) {
    throw 'Source ZIP checksum mismatch'
}
Expand-Archive -LiteralPath $zip -DestinationPath .
Set-Location SolidEdge-MCP-Extended-v0.2.0
```

### 2. Install Python dependencies

From the checkout or extracted archive root:

```powershell
py -3.13 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r requirements-windows-py313.txt
& $python -m pip check
```

The version-pinned requirements include runtime and test dependencies. For offline installation, supply a compatible reviewed wheelhouse with `--no-index --find-links <wheelhouse>`. The server loads the vendored upstream directly through `PYTHONPATH`.

### 3. Register with your MCP client

Use the [Codex TOML example](examples/codex-config.toml) or [MCP client JSON example](examples/mcp-config.json). Replace the sample path in all three places with your checkout's absolute path. Merge the example into your client's existing configuration; review the client's tool approval and process permissions before starting the server. Do not disable approvals for convenience.

The stdio entry point is `custom/parametric_server.py`. v0.2.0 registers **140 tools**. Use a separate directory and client entry when upgrading. Keep the previous environment available for rollback. Connect only one writer at a time. For supervised native sketch checks, see [Validate a standalone sketch](docs/tools.md#validate-a-standalone-sketch).

### 4. Connect and inspect

Start Solid Edge manually on your interactive Windows desktop. Call `manage_connection(action="connect", start_if_needed=false)`. Review the returned caption and version, then check the document list and identify the intended target. Begin with a disposable Ordered part.

Attach-only mode disables startup fallback. The inherited connection backend still attempts to set `Application.DisplayAlerts=False`, so the call can change application settings.

The v0.1.1 API retains `start_if_needed=true` as its default for existing callers. With `true`, including when the argument is omitted, the server may attempt startup once after a typed COM attach error with outer HRESULT `0x800401E3` (`MK_E_UNAVAILABLE`). The HRESULT is consistent both with an absent instance and with a running object that is inaccessible from the server's Windows context. Use explicit `false` for routine work and troubleshooting. See [connection diagnostics](docs/tools.md#connection-preflight).

### 5. Try a parametric part

See [v0.2.0 layout previews](docs/releases/v0.2.0.md#evaluate-a-layout) for two non-writing requests.

A generic example for a disposable 100 × 80 × 6 mm plate:

1. Identify the active Ordered part with `se_identify_active_document`. Verify its path and retain its target token.
2. Call `se_create_parametric_rectangle` with the token, `width=0.100`, `height=0.080`, `width_variable="CouponWidth"`, `height_variable="CouponDepth"` and `plane="XY"`.
3. Inspect the sketch and confirm profile validation code 0.
4. On the same registered server, use `create_extrude` with `method="finite"`, `distance=0.006`, `direction="Normal"`, `operation="Add"`.
5. Check the actual bounds, solid volume and feature history before saving. For the intended plate the calculated volume is 48,000 mm³. Edit driving dimensions independently, measure, restore, then save/reopen and re-identify the target.

Lengths passed to MCP tools are in **metres** unless the tool explicitly states otherwise. This is a proposed generic example based on the validated workflow; the public coupon fixture has not been rerun live. See [safe tool workflow](docs/tools.md) and [validation scope](docs/validation.md).

## Development roadmap

The v0.2.0 feature scope includes geometric selection, more general parametric sketches and multi-profile cutouts. Native Hole features, assembly modelling, interference checks, drawings and BOM improvements are subsequent research and development goals.

[See the public roadmap](docs/roadmap.md). Planned capabilities are not current features.

## Contributing and security

Compatibility reports, reproducible bugs, documentation corrections and proposed upstream contributions are welcome. Please include the exact Solid Edge build, Python version, release/commit, measured result and minimal generic fixture.

- [Contributing and test instructions](CONTRIBUTING.md)
- [Open an issue](https://github.com/mihovil87/SolidEdge-MCP-Extended/issues/new/choose)
- [Security and safe operation](SECURITY.md)

The project retains upstream attribution and prefers additive extensions to the pinned source. Potentially useful contributions to the original project are welcome; no formal affiliation or upstream integration is implied.

## License

[MIT](LICENSE). See [NOTICE](NOTICE.md) for the original authorship, vendored revision and redistribution details. Solid Edge is a Siemens product; this independent project does not distribute it.
