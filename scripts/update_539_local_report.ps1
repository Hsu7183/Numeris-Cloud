param([switch]$Offline)
$ErrorActionPreference = 'Stop'
$projectRoot = 'D:\Users\User\Documents\Project Numeris'
Set-Location -LiteralPath $projectRoot
$env:PYTHONPATH = (Join-Path $projectRoot 'work/report-python-deps') + ';' + (Join-Path $projectRoot 'work/report-python-libs') + ';' + $projectRoot
$env:PYTHONIOENCODING = 'utf-8'
# Resolve the bundled Node executable directly; Appx enumeration can stall in Task Scheduler.
$nodeCandidates = @(Get-ChildItem -Path 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime*/dependencies/node/bin/node.exe' -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)
if ($nodeCandidates.Count -gt 0) {
    $env:PATH = $nodeCandidates[0].DirectoryName + ';' + $env:PATH
} elseif ($null -eq (Get-Command node.exe -ErrorAction SilentlyContinue)) {
    throw 'Node.js executable not found.'
}
# Scheduled tasks also need PowerShell 7 when a new draw invalidates the
# exhaustive-search cache. The Codex terminal's PATH is not inherited.
$pwshCandidates = @(Get-ChildItem -Path 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime*/dependencies/native/powershell/pwsh.exe' -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)
if ($pwshCandidates.Count -gt 0) {
    $env:PATH = $pwshCandidates[0].DirectoryName + ';' + $env:PATH
} elseif (Test-Path -LiteralPath 'C:/Program Files/PowerShell/7/pwsh.exe') {
    $env:PATH = 'C:/Program Files/PowerShell/7;' + $env:PATH
}
# The scheduled task does not inherit the Codex terminal's Git path.
if ($null -eq (Get-Command git.exe -ErrorAction SilentlyContinue)) {
    $bundledGit = Get-ChildItem -Path 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime*/dependencies/native/git/cmd/git.exe' -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($bundledGit) { $env:PATH = $bundledGit.DirectoryName + ';' + $env:PATH }
}
$python = Join-Path $projectRoot '.venv/Scripts/python.exe'
$logDirectory = Join-Path $projectRoot 'logs'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$logPath = Join-Path $logDirectory '539-local-report.log'
# The old California task and manual runs share a lock to prevent overlapping writes.
$lock = $null
try {
    $lockDeadline = (Get-Date).AddMinutes(3)
    while ($null -eq $lock) {
        try {
            $lock = [IO.File]::Open((Join-Path $logDirectory '539-local-report.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
        } catch [IO.IOException] {
            # A logon/network event can overlap the offline startup rebuild.
            # Keep that online catch-up queued instead of silently losing it.
            if ($Offline) { exit 0 }
            if ((Get-Date) -ge $lockDeadline) { exit 75 }
            Start-Sleep -Seconds 5
        }
    }
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "$(Get-Date -Format s) Starting local report refresh"
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $refreshOptions = @()
    if ($Offline) { $refreshOptions += '--offline' }
    & $python -u -m scripts.run_local_report_update @refreshOptions 2>&1 | Out-File -LiteralPath $logPath -Encoding utf8 -Append
    $result = $LASTEXITCODE
    $ErrorActionPreference = $previousPreference
    if ($result -ne 0) { throw "Local report refresh failed (exit $result). See $logPath" }
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "$(Get-Date -Format s) Local report refresh completed"
} finally {
    if ($null -ne $lock) { $lock.Dispose() }
}
