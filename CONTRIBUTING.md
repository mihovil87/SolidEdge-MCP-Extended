# Contributing

Keep changes to the custom tools in `custom/`. Record the upstream revision and any upstream differences in [NOTICE](NOTICE.md). Include the Solid Edge build, Python version, and measured outcome when submitting live results. Use disposable fixtures and remove document paths, target tokens, and proprietary material from reports.

## Run tests

Install the pinned dependencies as described in [README](README.md), then run these PowerShell commands from the repository root.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\upstream\src).Path
& $python -B -m pytest -q -p no:cacheprovider custom/test_extension.py custom/test_parametric_sketch.py

$testRoot = Join-Path (Get-Location) '.pytest_cache'
New-Item -ItemType Directory -Force -Path $testRoot | Out-Null
$testTemp = Join-Path $testRoot ([guid]::NewGuid().ToString('N'))
Push-Location upstream
try {
    & $python -B -m pytest -q -p no:cacheprovider --basetemp $testTemp tests/unit
} finally {
    Pop-Location
}
```

The live harness is opt-in. Start a licensed Solid Edge session on the interactive desktop, keep unrelated documents closed, and choose a new output directory outside the checkout:

```powershell
& $python -B custom/validate_parametric_live.py --directory 'C:\CAD-Scratch\rectangle-run-01' --direction Normal
```

The harness opens and saves a disposable 100 × 80 × 6 mm coupon and writes a local response log. It independently increases width to 110 mm, depth to 90 mm, and thickness to 8 mm. These generic dimensions are separate from the archived live fixture. Protect that log as it contains live document details. See [validation limitations](docs/validation.md) for the observed standalone harness errors. The recorded passing live run used the registered MCP client.
