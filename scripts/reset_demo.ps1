# PowerShell wrapper for idempotent demo database reset (backs up dev.db first)
$ErrorActionPreference = "Stop"
# Force pure-Python RapidFuzz to avoid Windows Smart App Control blocking fuzz_cpp.*.pyd
$env:RAPIDFUZZ_IMPLEMENTATION = "python"

$Root = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtual environment not found at $PythonExe. Create it first: python -m venv .venv"
    exit 1
}

& $PythonExe (Join-Path $Root "scripts\reset_demo.py") @args
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
