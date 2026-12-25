# Keep the local docs preview server alive on 127.0.0.1:8765.
param(
    # 8765 is the address the report pages are built around; override only for testing.
    [int]$Port = 8765
)
$ErrorActionPreference = 'Stop'

$projectRoot = 'D:\Users\User\Documents\Project Numeris'
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$docsPath = Join-Path $projectRoot 'docs'
$port = $Port
$logDirectory = Join-Path $projectRoot 'logs'
$logPath = Join-Path $logDirectory '539-docs-server.log'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null

function Write-Log([string]$Message) {
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "$(Get-Date -Format s) $Message"
}

try {
    # Somebody already owns the port (a manual run or a previous start): leave it alone.
    $listening = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listening.Count -gt 0) {
        $owner = $listening[0].OwningProcess
        Write-Log "Port $port already served by PID $owner; nothing to do"
        exit 0
    }

    if (-not (Test-Path -LiteralPath $pythonPath)) { throw "Project virtual environment not found: $pythonPath" }
    if (-not (Test-Path -LiteralPath (Join-Path $docsPath 'index.html'))) { throw "Docs folder is not published: $docsPath" }

    # Bind to the loopback address only, so the reports never appear on the local network.
    $arguments = "-m http.server $port --bind 127.0.0.1 --directory `"$docsPath`""
    $started = Start-Process -FilePath $pythonPath -ArgumentList $arguments `
        -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru

    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 500
        if (@(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue).Count -gt 0) {
            Write-Log "Started docs server PID $($started.Id) on 127.0.0.1:$port"
            exit 0
        }
    }
    throw "Docs server did not start listening on port $port within 10 seconds"
} catch {
    Write-Log "FAILED $($_.Exception.Message)"
    exit 1
}
