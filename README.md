# SolidEdge-MCP-Extended

**Local candidate v0.3.0rc2** · [Candidate notes](docs/releases/v0.3.0rc2.md) · [Installation](#quick-start)

[![Stable release](https://img.shields.io/badge/release-v0.2.0-blue)](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.2.0)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-blue)](#requirements)
[![Validation](https://img.shields.io/badge/live%20validation-Solid%20Edge%202021-blue)](docs/validation.md)
[![M8ven Score](https://m8ven.ai/badge/mcp/mihovil87/solidedge-mcp-extended)](https://m8ven.ai/mcp/mihovil87/solidedge-mcp-extended?s=readme)

**[Download v0.2.0 for Windows (ZIP)](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/download/v0.2.0/SolidEdge-MCP-Extended-v0.2.0.zip)** · [SHA-256 checksum](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/download/v0.2.0/SolidEdge-MCP-Extended-v0.2.0.zip.sha256) · [Installation](#quick-start) · [Release notes](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases/tag/v0.2.0)

SolidEdge-MCP-Extended connects an AI assistant to the copy of Siemens Solid Edge running on your Windows desktop. It runs locally as a Model Context Protocol (MCP) server. You can ask your assistant to build a part, inspect a sketch or change a dimension, then open the feature in Solid Edge and edit it yourself.

## Latest stable release · v0.2.0

Say you’re designing a mounting plate. You want the four pockets to move apart when the plate gets wider, but you want their diameter to stay the same. In v0.2.0, you can link the horizontal pitch to the plate width and give the diameter its own driving dimension.

We tested that idea on a notched plate and a disc. We changed dimensions, measured the results, restored the original values and reopened both parts. [See what we measured](docs/integrated-validation.md) or try the [four-pocket grid](examples/grid-preview.json) and [six-cut ring](examples/ring-preview.json) previews.

The release includes **140 tools**. We added [17 tools](#the-17-tools-we-added) to the 123 core tools from [Tyler Wagler’s SolidEdge-MCP](https://github.com/tylerwagler/SolidEdge-MCP). Six of our additions are new in v0.2.0.

## Release candidate · v0.3.0rc2

[The second release candidate](docs/releases/v0.3.0rc2.md) extends `create_hole` on single-model Ordered Parts. Use `hole_size` to select ISO Metric dimensions automatically. For a recessed screw seat, choose `counterbore` for a flat bottom or `countersink` for a cone. You can drive position with sketch dimensions, link bore diameters and select metric M threads from seven installed catalogs. Physical threads are optional.

The stable v0.2.0 download above predates these options. See the [native Hole examples](docs/native-holes.md), [RC2 validation and dependency review](docs/releases/v0.3.0-readiness.md) and [scope limits](docs/known-limitations.md).

**Before editing a catalog hole**, check the actual bore against its fit. A direct diameter edit can leave the original fit label in place. See [driving dimensions](docs/native-holes.md#driving-dimensions).

The review branch updates Docutils to 0.23.2 after RC2. Existing RC2 installations retain their original dependencies. See the [dependency review](docs/releases/v0.3.0-readiness.md#dependency-review).

## Requirements

- Windows with **64-bit Python 3.13**. We tested with CPython 3.13.18.
- A licensed copy of Solid Edge installed on the same PC. We tested selected workflows on **Solid Edge 2021 Community Edition**, build 221.00.00.114. Its non-commercial licence terms apply.
- An MCP client that can launch a local server over standard input and output (stdio), such as Codex.

Run Solid Edge and the client under the same Windows account in the same desktop session, with matching privileges. Use a normal user session for both.

## Quick start

### 1. Verify and extract the candidate

The GitHub links above are for stable v0.2.0. Use the separately supplied RC2 ZIP and its matching SHA-256 file for this build. Verify the checksum against a trusted copy before installation. Open PowerShell in their folder.

```powershell
$zip = 'SolidEdge-MCP-Extended-v0.3.0rc2.zip'
$listed = ((Get-Content -LiteralPath "$zip.sha256" -Raw -ErrorAction Stop).Trim() -split '\s+')[0]
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
if ($actual -ne $listed) { throw 'Checksum mismatch. Stop installation.' }
Expand-Archive -LiteralPath $zip -DestinationPath . -ErrorAction Stop
Set-Location -LiteralPath '.\SolidEdge-MCP-Extended-v0.3.0rc2'
```

If you’re upgrading, keep your previous folder and Python environment until you’ve tested the new installation.

### 2. Install the Python packages

Review the [security guidance](SECURITY.md) and [pinned packages](requirements-windows-py313.txt) first. The commands below create a Python environment inside the release folder. You don’t need to activate it.

```powershell
py -3.13 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python 3.13 environment.' }
$python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
& $python -c "import struct, sys; sys.exit(0 if sys.version_info[:2] == (3, 13) and struct.calcsize('P') == 8 else 1)"
if ($LASTEXITCODE -ne 0) { throw 'Use 64-bit Python 3.13.' }
& $python -m pip install -r requirements-windows-py313.txt
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
& $python -m pip check
```

If the Python launcher can’t find 3.13, use the full path to your 64-bit Python 3.13 executable for the first command, for example `& 'C:\Python313\python.exe' -m venv .venv`. Continue once `pip check` reports no broken requirements.

### 3. Connect your MCP client

Choose the format your client uses. Each command **prints a configuration with your actual installation path**. It leaves your client settings untouched.

**Codex** — Run this command and copy the output into your Codex `config.toml`.

```powershell
$root = (Get-Location).Path
(Get-Content -LiteralPath '.\examples\codex-config.toml' -Raw).Replace('C:\Projects\SolidEdge-MCP-Extended-v0.3.0rc2', $root)
```

**Clients that use an `mcpServers` JSON object** — Run this block and merge the `solidedge-extended` entry into your existing `mcpServers` object.

```powershell
$root = (Get-Location).Path.Replace('\', '/')
$config = Get-Content -LiteralPath '.\examples\mcp-config.json' -Raw | ConvertFrom-Json
$server = $config.mcpServers.'solidedge-extended'
$server.command = "$root/.venv/Scripts/python.exe"
$server.args = @('-B', "$root/custom/parametric_server.py")
$server.env.PYTHONPATH = "$root/upstream/src"
$config | ConvertTo-Json -Depth 6
```

Review the paths and tool approvals before saving. Keep one entry for this server and one active CAD writer. Restart or reload your client. It should list `solidedge-extended` with **140 tools**. The [TOML](examples/codex-config.toml) and [JSON](examples/mcp-config.json) examples both disable FastMCP update checks.

### 4. Check the connection

Start Solid Edge manually and open a disposable Ordered Part. Try this as your first message to the assistant.

> Connect to the running Solid Edge session using `manage_connection` with `action="connect"` and `start_if_needed=false`. Report the version and window caption. Use `se_identify_active_document` to show me the active file’s path and whether it has unsaved changes. Stop there. Don’t edit, save or close any files.

Check that the reported file is the one you opened. If attachment fails, see [connection troubleshooting](docs/tools.md#connection-preflight). Setting `start_if_needed=false` prevents a second launch. The connection routine can still turn off Solid Edge’s `DisplayAlerts` setting.

### 5. Try a first part

With a new, empty Ordered Part active, try this request.

> Make a 100 × 80 mm rectangle centred on the XY origin. Name its driving dimensions PlateWidth and PlateHeight. Extrude it 6 mm as a finite protrusion. Check the dimensions and volume, then leave the part open without saving.

The expected volume is **48,000 mm³**. If you change PlateWidth to 110 mm, the volume should become **52,800 mm³** and the plate should stay centred. This is a practice example. For a tested layout, follow the [v0.2.0 walkthrough](docs/releases/v0.2.0.md#evaluate-a-layout).

## The 17 tools we added

### New in v0.2.0

| Tool | What you can do with it |
| --- | --- |
| [`se_find_geometry`](docs/geometric-selection.md) | Find a face or edge by its position, shape or size. Check for ambiguous matches before editing. |
| [`se_create_parametric_polygon`](docs/parametric-polygons.md) | Draw a closed, straight-sided profile with named driving lengths. |
| [`se_create_parametric_circle`](docs/parametric-circles.md) | Control a circle’s diameter and its offsets from the origin. |
| [`se_link_dimension`](docs/dimension-links.md) | Preview and apply a formula that links lengths while preserving the current value. |
| [`se_create_multi_profile_cutout`](docs/multi-profile-cutouts.md) | Cut 2 to 32 separate circles or polygons in one feature, to a set depth or through the part. |
| [`se_create_cutout_arrangement`](docs/cutout-arrangements.md) | Preview or create a line, grid or ring of circular cuts with shared dimensions. |

### Documents, sketches and dimensions

| Tool | What you can do with it |
| --- | --- |
| `se_identify_active_document` | Check which document is active and get a session token for targeted operations. |
| `se_create_persistent_sketch` | Create a standalone sketch that stays in the Ordered feature tree. |
| `se_native_sketch_profile` | Inspect or select a standalone sketch profile, inspect dimensions or add a driving length. |
| `se_select_existing_profile` | Select a retained profile by its profile set and identity. |
| `se_create_parametric_rectangle` | Create a centred rectangle with named width and height dimensions. |
| `se_sketch_position` | Add construction lines, fix an origin point or make points coincident. |
| `se_get_sketch_geometry` | Read line endpoints, points and circles in sketch coordinates. |
| `se_get_sketch_constraints` | Inspect geometric relations and driving dimensions. |
| `sketch_dimension` | Inspect or add a driving length on a retained profile. |

### Edge finishing

| Tool | What you can do with it |
| --- | --- |
| `se_create_edge_round` | Round selected edges and check the resulting radius. |
| `se_create_edge_chamfer` | Apply an equal-setback chamfer to selected external edges. |

The [tool guide](docs/tools.md) covers arguments and examples. The [upstream README](upstream/README.md) covers the core tools. When calling tools directly, use **metres** for lengths unless the tool specifies another unit. For example, 6 mm is `0.006` m.

## What to watch for in v0.2.0

- **Sketches.** A closed profile can still move. The constraint reader lists relations and dimensions but does not report numerical degrees of freedom. Dimensions can stay visible after you leave a sketch.
- **Feature edits.** Always specify the action and target when using `manage_feature`. Omitting both can request deletion of the first feature. Avoid rotating or scaling constrained sketches through `sketch_modify` until you’ve verified that the relationships survive.
- **Cuts.** Use `create_extruded_cutout` for one profile and the multi-profile or arrangement tools for disconnected pockets. Only the finite method of `create_extrude` honours the `operation` argument.
- **Patterns and holes.** A cutout arrangement creates one extruded cutout. Solid Edge 2021 rectangular Pattern creation remains blocked. Native Hole support is limited to tested cases.
- **Unexpected results.** Stop and inspect the active document before retrying. Check the feature tree and measured geometry before saving.

We verified selected Ordered Part workflows on Solid Edge 2021. Other builds and tool combinations may behave differently. See [validation results](docs/validation.md), [known limitations](docs/known-limitations.md) and the [roadmap](docs/roadmap.md).

## Contributing

If something behaves differently on your machine, [open an issue](https://github.com/mihovil87/SolidEdge-MCP-Extended/issues/new/choose) with your Solid Edge build, Python version, server version, what you tried and what happened. A small example part you can share makes it much easier to reproduce the problem. See [CONTRIBUTING.md](CONTRIBUTING.md) for test instructions and [SECURITY.md](SECURITY.md) for security reports.

## Credits and licence

We built this extension on [SolidEdge-MCP by Tyler Wagler and contributors](https://github.com/tylerwagler/SolidEdge-MCP). Our [integration notes](docs/integration-v0.1.4.md) describe the work we reused from ZachyLee’s fork. See [NOTICE](NOTICE.md) for the original revision, authorship and redistribution details.

[MIT licence](LICENSE). This independent project is unaffiliated with Siemens. You’ll need your own licensed installation of Solid Edge.
