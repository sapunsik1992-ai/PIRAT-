$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$appRoot = Join-Path $projectRoot "app"
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $npm) {
    throw "npm was not found. Install Node.js 20.9 or newer, then try again."
}

$env:DJANGO_API_URL = "http://127.0.0.1:8000"
$env:DJANGO_ADMIN_URL = "http://localhost:8000"

Set-Location $appRoot
& $npm.Source run dev -- --hostname 127.0.0.1 --port 3000
if ($LASTEXITCODE -ne 0) {
    throw "Next.js stopped with exit code $LASTEXITCODE."
}
