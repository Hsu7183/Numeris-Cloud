$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
# Use the shared D-drive launcher and its lock, dependencies and current inputs.
& (Join-Path $projectRoot 'scripts/update_539_local_report.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Daily report update failed; previous report retained.' }
