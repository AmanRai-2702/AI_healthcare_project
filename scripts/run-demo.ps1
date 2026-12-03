$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot
& "$projectRoot\.venv\Scripts\python.exe" "$PSScriptRoot\run-demo.py" @args
