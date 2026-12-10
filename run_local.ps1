$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$backendRoot = Join-Path $projectRoot "backend"
$appRoot = Join-Path $projectRoot "app"
$venvPython = Join-Path $backendRoot ".venv\Scripts\python.exe"
$python = Get-Command python -ErrorAction SilentlyContinue
$node = Get-Command node.exe -ErrorAction SilentlyContinue
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue

if (-not $python) {
    throw "Python 3.10 or newer was not found. Install Python or use Docker Compose."
}
& $python.Source -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.10 or newer is required."
}
if (-not $node -or -not $npm) {
    throw "Node.js 20.9 or newer and npm are required. Install Node.js or use Docker Compose."
}
$nodeVersion = & $node.Source -p "process.versions.node"
$nodeVersionParts = $nodeVersion.Trim().Split(".")
if ([int]$nodeVersionParts[0] -lt 20 -or
    ([int]$nodeVersionParts[0] -eq 20 -and [int]$nodeVersionParts[1] -lt 9)) {
    throw "Node.js 20.9 or newer is required; found $nodeVersion."
}

foreach ($port in @(8000, 3000)) {
    $connection = [System.Net.Sockets.TcpClient]::new()
    $portIsInUse = $false
    try {
        $connection.Connect("127.0.0.1", $port)
        $portIsInUse = $true
    } catch [System.Net.Sockets.SocketException] {
        $portIsInUse = $false
    } finally {
        $connection.Dispose()
    }
    if ($portIsInUse) {
        throw "Port $port is already in use. Stop the existing service and retry."
    }
}

if (-not (Test-Path $venvPython)) {
    Push-Location $backendRoot
    try {
        & $python.Source -m venv .venv
        if ($LASTEXITCODE -ne 0) {
            throw "Could not create the Python virtual environment."
        }
    } finally {
        Pop-Location
    }
}

& $venvPython -c "import django, rest_framework, yaml" 2>$null
if ($LASTEXITCODE -ne 0) {
    Push-Location $backendRoot
    try {
        & $venvPython -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) {
            throw "Could not install backend dependencies."
        }
    } finally {
        Pop-Location
    }
}

if (-not (Test-Path (Join-Path $appRoot "node_modules\next\package.json"))) {
    Push-Location $appRoot
    try {
        & $npm.Source ci
        if ($LASTEXITCODE -ne 0) {
            throw "Could not install frontend dependencies."
        }
    } finally {
        Pop-Location
    }
}

$env:DJANGO_DEBUG = "true"
$env:DJANGO_SECRET_KEY = "local-development-only"
$env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1,testserver"
Push-Location $backendRoot
try {
    & $venvPython manage.py migrate
    if ($LASTEXITCODE -ne 0) {
        throw "Django migrations failed."
    }
    & $venvPython manage.py load_demo_catalog
    if ($LASTEXITCODE -ne 0) {
        throw "The demo catalog could not be loaded."
    }
} finally {
    Pop-Location
}

$shell = Get-Command powershell.exe -ErrorAction SilentlyContinue
if (-not $shell) {
    $shell = Get-Command pwsh.exe -ErrorAction SilentlyContinue
}
if (-not $shell) {
    throw "PowerShell executable was not found."
}

function Wait-ForLocalService {
    param(
        [string]$Url,
        [System.Diagnostics.Process]$Process,
        [string]$Name
    )

    $lastError = "No response received."
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        if ($Process.HasExited) {
            throw "$Name stopped before becoming ready (exit code $($Process.ExitCode))."
        }
        try {
            $response = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing
            if ($response.StatusCode -eq 200) {
                return
            }
            $lastError = "HTTP $($response.StatusCode)"
        } catch {
            $lastError = $_.Exception.Message
        }
        Start-Sleep -Seconds 1
    }

    throw "$Name did not become ready at $Url. Last error: $lastError"
}

$backendProcess = $null
$frontendProcess = $null
try {
    $backendRunner = Join-Path $PSScriptRoot "scripts\run_backend.ps1"
    $frontendRunner = Join-Path $PSScriptRoot "scripts\run_frontend.ps1"
    $backendArguments = "-NoExit -ExecutionPolicy Bypass -File `"$backendRunner`""
    $frontendArguments = "-NoExit -ExecutionPolicy Bypass -File `"$frontendRunner`""

    $backendProcess = Start-Process `
        -FilePath $shell.Source `
        -ArgumentList $backendArguments `
        -WorkingDirectory $backendRoot `
        -PassThru
    Wait-ForLocalService `
        -Url "http://127.0.0.1:8000/api/products/" `
        -Process $backendProcess `
        -Name "Django"

    $frontendProcess = Start-Process `
        -FilePath $shell.Source `
        -ArgumentList $frontendArguments `
        -WorkingDirectory $appRoot `
        -PassThru
    Wait-ForLocalService `
        -Url "http://127.0.0.1:3000/" `
        -Process $frontendProcess `
        -Name "Next.js"
} catch {
    if ($frontendProcess -and -not $frontendProcess.HasExited) {
        Stop-Process -Id $frontendProcess.Id
    }
    if ($backendProcess -and -not $backendProcess.HasExited) {
        Stop-Process -Id $backendProcess.Id
    }
    throw
}

Write-Host "Pirat is ready:"
Write-Host "  Storefront: http://localhost:3000"
Write-Host "  Django API: http://127.0.0.1:8000/api/"
Write-Host "  Django admin: http://127.0.0.1:8000/admin/"
Write-Host "Close the Django and Next.js windows to stop the services."
