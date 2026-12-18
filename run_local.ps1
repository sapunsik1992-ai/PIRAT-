$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$backendRoot = Join-Path $projectRoot "backend"
$appRoot = Join-Path $projectRoot "app"
$venvPython = Join-Path $backendRoot ".venv\Scripts\python.exe"

try {
    & (Join-Path $PSScriptRoot "scripts\create_launcher_shortcut.ps1")
} catch {
    Write-Warning "Could not create the desktop shortcut: $($_.Exception.Message)"
}

function Refresh-ProcessPath {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machinePath;$userPath"
}

function Get-PythonRunner {
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        & $pythonCommand.Source -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            return @{ Executable = $pythonCommand.Source; Arguments = @() }
        }
    }

    $pythonLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($pythonLauncher) {
        & $pythonLauncher.Source -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            return @{ Executable = $pythonLauncher.Source; Arguments = @("-3") }
        }
    }
    return $null
}

function Install-WinGetPackage {
    param([string]$PackageId)

    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "WinGet is unavailable. Install Python 3.10+ and Node.js 20.9+ manually, then run this launcher again."
    }
    & $winget.Source install --exact --id $PackageId --source winget --silent `
        --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        throw "Could not install $PackageId with WinGet."
    }
    Refresh-ProcessPath
}

$pythonRunner = Get-PythonRunner
if (-not $pythonRunner) {
    Write-Host "Installing Python 3.13..."
    Install-WinGetPackage "Python.Python.3.13"
    $pythonRunner = Get-PythonRunner
}
if (-not $pythonRunner) {
    throw "Python 3.10 or newer could not be found after installation."
}
$pythonArguments = @($pythonRunner.Arguments)

$node = Get-Command node.exe -ErrorAction SilentlyContinue
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $node -or -not $npm) {
    Write-Host "Installing Node.js LTS..."
    Install-WinGetPackage "OpenJS.NodeJS.LTS"
    $node = Get-Command node.exe -ErrorAction SilentlyContinue
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
}
if (-not $node -or -not $npm) {
    throw "Node.js 20.9 or newer and npm could not be found after installation."
}
$nodeVersion = & $node.Source -p "process.versions.node"
$nodeVersionParts = $nodeVersion.Trim().Split(".")
if ([int]$nodeVersionParts[0] -lt 20 -or
    ([int]$nodeVersionParts[0] -eq 20 -and [int]$nodeVersionParts[1] -lt 9)) {
    throw "Node.js 20.9 or newer is required; update Node.js and run this launcher again."
}

function Test-LocalService {
    param([string]$Url)

    try {
        $response = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

$backendAlreadyRunning = $false
$frontendAlreadyRunning = $false
foreach ($service in @(
    @{ Port = 8000; Url = "http://127.0.0.1:8000/api/products/"; Name = "Django" },
    @{ Port = 3000; Url = "http://127.0.0.1:3000/"; Name = "Next.js" }
)) {
    $connection = [System.Net.Sockets.TcpClient]::new()
    $portIsInUse = $false
    try {
        $connection.Connect("127.0.0.1", $service.Port)
        $portIsInUse = $true
    } catch [System.Net.Sockets.SocketException] {
        $portIsInUse = $false
    } finally {
        $connection.Dispose()
    }
    if ($portIsInUse) {
        if (-not (Test-LocalService $service.Url)) {
            throw "Port $($service.Port) is already in use by another application, not $($service.Name)."
        }
        if ($service.Port -eq 8000) {
            $backendAlreadyRunning = $true
        } else {
            $frontendAlreadyRunning = $true
        }
    }
}

if (-not (Test-Path $venvPython)) {
    Push-Location $backendRoot
    try {
        & $pythonRunner.Executable @pythonArguments -m venv .venv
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
    & $venvPython manage.py seed_demo_accounts
    if ($LASTEXITCODE -ne 0) {
        throw "The demo accounts could not be prepared."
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

    if (-not $backendAlreadyRunning) {
        $backendProcess = Start-Process `
            -FilePath $shell.Source `
            -ArgumentList $backendArguments `
            -WorkingDirectory $backendRoot `
            -PassThru
        Wait-ForLocalService `
            -Url "http://127.0.0.1:8000/api/products/" `
            -Process $backendProcess `
            -Name "Django"
    }

    if (-not $frontendAlreadyRunning) {
        $frontendProcess = Start-Process `
            -FilePath $shell.Source `
            -ArgumentList $frontendArguments `
            -WorkingDirectory $appRoot `
            -PassThru
        Wait-ForLocalService `
            -Url "http://127.0.0.1:3000/" `
            -Process $frontendProcess `
            -Name "Next.js"
    }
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
Write-Host "Demo accounts: see the verification guide in the project folder."
Write-Host "Email confirmation codes appear in the Django terminal."
Start-Process "http://localhost:3000"
