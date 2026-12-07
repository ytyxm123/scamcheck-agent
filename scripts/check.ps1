$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Create .venv and install requirements.txt first (see README).'
}
function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Check failed: $Executable (exit $LASTEXITCODE)" }
}
$liveFlags = @('AIFRIENDS_LIVE_TEST', 'AGENT_MEMORY_LIVE_TEST')
$previousFlags = @{}
foreach ($flag in $liveFlags) {
    $previousFlags[$flag] = [Environment]::GetEnvironmentVariable($flag, 'Process')
    [Environment]::SetEnvironmentVariable($flag, '0', 'Process')
}
Push-Location (Join-Path $projectRoot 'backend')
try {
    Invoke-Checked $pythonPath @((Join-Path $projectRoot 'scripts/check_release.py'))
    Invoke-Checked $pythonPath @('manage.py', 'check')
    Invoke-Checked $pythonPath @('manage.py', 'makemigrations', '--check', '--dry-run')
    Invoke-Checked $pythonPath @('manage.py', 'test', 'web.test_chat', 'web.test_memory',
        'web.test_speech', 'web.test_asr', 'web.test_mcp', 'web.test_observability',
        'web.test_deployment', 'web.test_practice', '--noinput')
    Set-Location (Join-Path $projectRoot 'frontend')
    Invoke-Checked 'node' @('--test', 'tests/deployment.test.js')
    Invoke-Checked 'npm.cmd' @('run', 'build')
} finally {
    Pop-Location
    foreach ($flag in $liveFlags) {
        [Environment]::SetEnvironmentVariable($flag, $previousFlags[$flag], 'Process')
    }
}
