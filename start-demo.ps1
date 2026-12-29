param([int]$ApiPort = 8001, [int]$WebPort = 5173)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create .venv before starting the demo.' }
if (-not (Test-Path -LiteralPath (Join-Path $root 'frontend\node_modules'))) { throw 'Run npm install in frontend before starting the demo.' }
$source = Join-Path $root 'dev.db'
$baseline = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
$demoDir = Join-Path ([IO.Path]::GetTempPath()) ('mli-demo-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $demoDir | Out-Null
$demoDb = Join-Path $demoDir 'dev.db'
Copy-Item -LiteralPath $source -Destination $demoDb -ErrorAction Stop
$env:DATABASE_URL = 'sqlite:///' + $demoDb.Replace('\', '/')
$env:RAPIDFUZZ_IMPLEMENTATION = 'python'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = $root + [IO.Path]::PathSeparator + (Join-Path $root 'backend')
$api = $null
$web = $null
try {
    $api = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$ApiPort") -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $demoDir 'api.log') -RedirectStandardError (Join-Path $demoDir 'api-error.log')
    $web = Start-Process -FilePath $env:ComSpec -ArgumentList @('/c', "npm.cmd run dev -- --host localhost --port $WebPort --strictPort") -WorkingDirectory (Join-Path $root 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $demoDir 'web.log') -RedirectStandardError (Join-Path $demoDir 'web-error.log')
    Write-Host "Demo: http://localhost:$WebPort"
    Write-Host "API: http://127.0.0.1:$ApiPort"
    Write-Host "Temporary database and logs: $demoDir"
    Write-Host 'Press Ctrl+C to stop the servers.'
    while (-not $api.HasExited -and -not $web.HasExited) { Start-Sleep -Seconds 1; $api.Refresh(); $web.Refresh() }
    throw "A demo server exited. Read the logs in $demoDir."
} finally {
    foreach ($process in @($api, $web)) {
        if ($process) {
            # npm.cmd starts a child process; stop only descendants of this launcher.
            $children = @(Get-CimInstance Win32_Process)
            $ids = @($process.Id)
            do {
                $found = @($children | Where-Object { $ids -contains $_.ParentProcessId -and $ids -notcontains $_.ProcessId } | Select-Object -ExpandProperty ProcessId)
                $ids += $found
            } while ($found.Count -gt 0)
            foreach ($id in ($ids | Sort-Object -Descending)) {
                Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
            }
        }
    }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $baseline) {
        Write-Warning 'Root dev.db changed while the demo was running; investigate before continuing.'
    }
}
