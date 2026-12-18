$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$backendRoot = Join-Path $projectRoot "backend"
$python = Join-Path $backendRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Python environment not found. Run .\run_local.ps1 from the project root first."
}

$env:DJANGO_DEBUG = "true"
$env:DJANGO_SECRET_KEY = "local-development-only"
$env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1,testserver"

Set-Location $backendRoot
Write-Host ""
Write-Host "Локальный демонстрационный сервер PIRAT запущен."
Write-Host "Письма регистрации, восстановления пароля и заказов, включая коды, выводятся в это окно."
Write-Host "Реальные письма не отправляются. Не закрывайте это окно во время проверки."
Write-Host ""
& $python manage.py runserver 127.0.0.1:8000
if ($LASTEXITCODE -ne 0) {
    throw "Django stopped with exit code $LASTEXITCODE."
}
