# SolidEdge-MCP-Extended

**v0.1.0 development preview · MIT · Windows**

A local MCP server for Siemens Solid Edge. It combines 119 tools from Tyler Wagler’s SolidEdge-MCP with six tools for native Ordered part workflows. The upstream source is included at revision `49384d030c087c643ca3332eb2134bffe393e84c`. See [NOTICE](NOTICE.md) for attribution and provenance.

## Requirements

- Windows with 64-bit CPython **3.13**. The release dependency set targets this interpreter. Validation used Python **3.13.18**.
- A locally installed, licensed copy of **Solid Edge** for live CAD operations. The live checks used **Solid Edge 2021, build 221.00.00.114**. Run the server and Solid Edge under the same interactive Windows user.
- An MCP client offering local stdio server registration. Python packages are installed separately. Solid Edge and Siemens COM type libraries are supplied by the user’s installation.

## Install from a checkout

Open PowerShell in the root of the checked-out repository or extracted source archive.

```powershell
py -3.13 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -r requirements-windows-py313.txt
& $python -m pip check
```

The version-pinned requirements include runtime and test dependencies. For offline installation, supply a compatible wheelhouse with `--no-index --find-links <wheelhouse>`. The server loads the vendored upstream directly through `PYTHONPATH`.

## Register the server

Use the [Codex TOML example](examples/codex-config.toml) or the [MCP client JSON example](examples/mcp-config.json). Replace the sample path in all three places with your checkout’s absolute path, merge the example into your client configuration, and restart or reconnect the client. The stdio entry point is `custom/parametric_server.py`.

The server should expose **125 tools**. With Solid Edge already running, call `manage_connection` with `action="connect"` and `start_if_needed=false`. Review the returned caption and version. [Tool reference and safe workflow](docs/tools.md)

## Validation and tests

The live checks verified an Ordered round, an external equal-setback chamfer, and an XY parametric rectangle through extrusion, independent parameter edits, and native reopen. The rest of the upstream tool surface and other Solid Edge versions have no new live validation in this release. [Measurements, scope, and limitations](docs/validation.md)

Run the custom and upstream unit suites without opening CAD. [Test instructions](CONTRIBUTING.md)

[MIT license](LICENSE) · [Changelog](CHANGELOG.md) · [Security and document targeting](SECURITY.md)
