$ErrorActionPreference = 'Stop'
$scamRoot = Split-Path -Parent $PSScriptRoot
$scamPython = Join-Path $scamRoot '.venv/Scripts/python.exe'
$scamBackend = Join-Path $scamRoot 'backend'
$scamFrontend = Join-Path $scamRoot 'frontend'
$scamRun = Join-Path $scamRoot '.run'
New-Item -ItemType Directory -Path $scamRun -Force | Out-Null
if (-not (Test-Path -LiteralPath $scamPython)) { throw 'Install application environment first.' }
if (Test-Path -LiteralPath (Join-Path $scamRun 'pgvector/local-cluster.json')) {
    & $scamPython (Join-Path $scamRoot 'deploy/local-pgvector.py') start
    if ($LASTEXITCODE -ne 0) { throw 'Local vector database failed to start.' }
}
foreach ($scamPort in @(8006, 5176)) {
    $scamListener = Get-NetTCPConnection -LocalPort $scamPort -State Listen -ErrorAction SilentlyContinue
    if ($scamListener) { throw "Port $scamPort is already in use. Existing services were not stopped." }
}
$env:SCAMCHECK_LOCAL_DEV = '1'
$backendProcess = Start-Process -FilePath $scamPython -ArgumentList @('-u', 'manage.py', 'runserver', '127.0.0.1:8006', '--noreload') -WorkingDirectory $scamBackend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $scamRun 'backend.out.log') -RedirectStandardError (Join-Path $scamRun 'backend.err.log')
$workerProcess = Start-Process -FilePath $scamPython -ArgumentList @('-u', 'manage.py', 'scamcheck_worker') -WorkingDirectory $scamBackend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $scamRun 'worker.out.log') -RedirectStandardError (Join-Path $scamRun 'worker.err.log')
$vitePath = Join-Path $scamFrontend 'node_modules/vite/bin/vite.js'
$frontendProcess = Start-Process -FilePath (Get-Command node.exe).Source -ArgumentList @($vitePath, '--host', '127.0.0.1', '--port', '5176', '--strictPort') -WorkingDirectory $scamFrontend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $scamRun 'frontend.out.log') -RedirectStandardError (Join-Path $scamRun 'frontend.err.log')
@{ backend=$backendProcess.Id; worker=$workerProcess.Id; frontend=$frontendProcess.Id; project=$scamRoot } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $scamRun 'processes.json')
Write-Output 'ScamCheck: http://127.0.0.1:5176/ ; background worker started.'
