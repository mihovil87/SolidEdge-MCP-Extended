# SolidEdge-MCP-Extended

**Stable v0.3.0** · [Release notes](docs/releases/v0.3.0.md) · [Installation](#quick-start)

[![Stable release](https://img.shields.io/badge/release-v0.3.0-blue)](docs/releases/v0.3.0.md)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-blue)](#requirements)
[![Validation](https://img.shields.io/badge/live%20validation-Solid%20Edge%202021-blue)](docs/validation.md)
[![M8ven Score](https://m8ven.ai/badge/mcp/mihovil87/solidedge-mcp-extended)](https://m8ven.ai/mcp/mihovil87/solidedge-mcp-extended?s=readme)

[GitHub releases](https://github.com/mihovil87/SolidEdge-MCP-Extended/releases) · [Validation](docs/validation.md) · [Security guidance](SECURITY.md)

SolidEdge-MCP-Extended connects an AI assistant to the copy of Siemens Solid Edge running on your Windows desktop. It runs locally as a Model Context Protocol (MCP) server. You can ask your assistant to build a part, inspect a sketch or change a dimension, then open the feature in Solid Edge and edit it yourself.

## Native holes in v0.3.0

For a mounting plate, ask for a through hole for an M6 socket head screw. With ISO Metric defaults, `create_hole` selects a 6.6 mm clearance bore and an 11 mm counterbore 6.8 mm deep. Native holes include a [start chamfer](docs/native-holes.md#entry-chamfers) by default. Counterbores also include a neck chamfer at the inner shoulder. Choose a countersink for a conical seat. Verify the available stock before cutting.

Use an [edge-driven mounting layout](docs/native-holes.md#edge-driven-mounting-layout) for four holes controlled by two edge offsets and two pitches. Use [multiple positions](docs/native-holes.md#multiple-positions) for a mounting layout with one editable hole definition and one feature tree entry.

On single-model Ordered Parts, you can drive hole positions, link bore diameters and choose metric M threads from seven installed catalogs. Physical threads are optional. See the [native Hole examples](docs/native-holes.md) and [scope limits](docs/known-limitations.md).

**Check the bore after editing.** Direct diameter changes can leave the original catalog fit label in place. See [driving dimensions](docs/native-holes.md#driving-dimensions).

The release includes **140 tools**. We added [17 tools](#the-17-tools-we-added) to the 123 core tools from [Tyler Wagler’s SolidEdge-MCP](https://github.com/tylerwagler/SolidEdge-MCP). The new hole options extend an existing tool.

## Requirements

- Windows with **64-bit Python 3.13**. We tested with CPython 3.13.18.
- A licensed copy of Solid Edge installed on the same PC. We tested selected workflows on **Solid Edge 2021 Community Edition**, build 221.00.00.114. Its non-commercial licence terms apply.
- An MCP client that can launch a local server over standard input and output (stdio), such as Codex.

Run Solid Edge and the client under the same Windows account in the same desktop session, with matching privileges. Use a normal user session for both.

## Quick start

### 1. Verify and extract the release

Use the v0.3.0 ZIP and its matching SHA-256 file. Verify the checksum against a trusted copy before installation. Open PowerShell in their folder.

```powershell
$zip = 'SolidEdge-MCP-Extended-v0.3.0.zip'
$listed = ((Get-Content -LiteralPath "$zip.sha256" -Raw -ErrorAction Stop).Trim() -split '\s+')[0]
$actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
if ($actual -ne $listed) { throw 'Checksum mismatch. Stop installation.' }
Expand-Archive -LiteralPath $zip -DestinationPath . -ErrorAction Stop
Set-Location -LiteralPath '.\SolidEdge-MCP-Extended-v0.3.0'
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
(Get-Content -LiteralPath '.\examples\codex-config.toml' -Raw).Replace('C:\Projects\SolidEdge-MCP-Extended-v0.3.0', $root)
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

## What to watch for in v0.3.0

- **Sketches.** A closed profile can still move. The constraint reader lists relations and dimensions but does not report numerical degrees of freedom. Dimensions can stay visible after you leave a sketch.
- **Feature edits.** Always specify the action and target when using `manage_feature`. Omitting both can request deletion of the first feature. Avoid rotating or scaling constrained sketches through `sketch_modify` until you’ve verified that the relationships survive.
- **Cuts.** Use `create_extruded_cutout` for one profile and the multi-profile or arrangement tools for disconnected pockets. Only the finite method of `create_extrude` honours the `operation` argument.
- **Patterns and holes.** A cutout arrangement creates one extruded cutout. Solid Edge 2021 rectangular Pattern creation remains blocked. Grouped-hole sketches can return empty inspection results. [Check the driving variables and measured bores](docs/native-holes.md#checking-a-hole-group).
- **Unexpected results.** Stop and inspect the active document before retrying. Check the feature tree and measured geometry before saving.

We verified selected Ordered Part workflows on Solid Edge 2021. Other builds and tool combinations may behave differently. See [validation results](docs/validation.md), [known limitations](docs/known-limitations.md) and the [roadmap](docs/roadmap.md).

## Contributing

If something behaves differently on your machine, [open an issue](https://github.com/mihovil87/SolidEdge-MCP-Extended/issues/new/choose) with your Solid Edge build, Python version, server version, what you tried and what happened. A small example part you can share makes it much easier to reproduce the problem. See [CONTRIBUTING.md](CONTRIBUTING.md) for test instructions and [SECURITY.md](SECURITY.md) for security reports.

## Credits and licence

We built this extension on [SolidEdge-MCP by Tyler Wagler and contributors](https://github.com/tylerwagler/SolidEdge-MCP). Our [integration notes](docs/integration-v0.1.4.md) describe the work we reused from ZachyLee’s fork. See [NOTICE](NOTICE.md) for the original revision, authorship and redistribution details.

[MIT licence](LICENSE). This independent project is unaffiliated with Siemens. You’ll need your own licensed installation of Solid Edge.
