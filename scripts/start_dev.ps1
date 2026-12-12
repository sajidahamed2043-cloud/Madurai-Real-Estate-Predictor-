# Start FastAPI backend (port 8001) and Vite frontend (port 5173) in separate PowerShell windows
$ErrorActionPreference = "Stop"
# Force pure-Python RapidFuzz to avoid Windows Smart App Control blocking fuzz_cpp.*.pyd
$env:RAPIDFUZZ_IMPLEMENTATION = "python"

$Root = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtual environment not found at $PythonExe. Run setup steps in README.md first."
    exit 1
}

$BackendCmd = "`$env:RAPIDFUZZ_IMPLEMENTATION = 'python'; Set-Location '$Root\backend'; & '$PythonExe' -m uvicorn app.main:app --reload --port 8001"
$FrontendCmd = "Set-Location '$Root\frontend'; npm run dev -- --port 5173 --strictPort"

Write-Host "Starting FastAPI backend on http://127.0.0.1:8001 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", $BackendCmd

Write-Host "Starting Vite frontend on http://localhost:5173 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", $FrontendCmd

Write-Host "Both servers launched. API docs: http://127.0.0.1:8001/docs | App: http://localhost:5173"
