$ErrorActionPreference='Stop'
$scamRoot=Split-Path -Parent $PSScriptRoot
$scamPython=Join-Path $scamRoot '.venv/Scripts/python.exe'
function Invoke-ScamCheck { param([string]$Executable,[string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Check failed (exit $LASTEXITCODE)" }
}
$env:AIFRIENDS_LIVE_TEST='0';$env:AGENT_MEMORY_LIVE_TEST='0'
Push-Location (Join-Path $scamRoot 'backend')
try {
    Invoke-ScamCheck $scamPython @('manage.py','check')
    Invoke-ScamCheck $scamPython @('manage.py','makemigrations','--check','--dry-run')
    Invoke-ScamCheck $scamPython @('manage.py','test','--noinput')
    Set-Location (Join-Path $scamRoot 'frontend')
    Invoke-ScamCheck 'node' @('--test','tests/deployment.test.js','tests/scamcheck.test.js')
    Invoke-ScamCheck 'npm.cmd' @('run','build')
} finally {Pop-Location}
