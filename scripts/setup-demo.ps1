$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python environment creation failed.' }
}
$demoPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
& $demoPython -m pip install -r backend/requirements-dev.txt -r ai-service/requirements-rag.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
Push-Location frontend
try {
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
} finally { Pop-Location }
Write-Host 'Setup complete. Existing .env, PostgreSQL and Google authorization were preserved.'
Write-Host 'Run .\.venv\Scripts\python.exe scripts\run-demo.py --offline for the tested classroom rehearsal.'
