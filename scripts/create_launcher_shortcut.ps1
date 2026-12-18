$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$launcherPath = Join-Path $projectRoot "run_local.ps1"
$iconPath = Join-Path $projectRoot "pirat-launcher.ico"
$desktopPath = [Environment]::GetFolderPath("Desktop")

if (-not (Test-Path $launcherPath)) {
    throw "Launcher script was not found: $launcherPath"
}
if (-not (Test-Path $iconPath)) {
    throw "Launcher icon was not found: $iconPath"
}
if (-not $desktopPath -or -not (Test-Path $desktopPath)) {
    throw "The current user's Desktop folder was not found."
}

$powerShell = Get-Command powershell.exe -ErrorAction SilentlyContinue
if (-not $powerShell) {
    $powerShell = Get-Command pwsh.exe -ErrorAction SilentlyContinue
}
if (-not $powerShell) {
    throw "PowerShell executable was not found."
}

$shortcutPath = Join-Path $desktopPath "Запустить PIRAT.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $powerShell.Source
$shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$launcherPath`""
$shortcut.WorkingDirectory = $projectRoot
$shortcut.IconLocation = "$iconPath,0"
$shortcut.Description = "Запуск локального проекта PIRAT"
$shortcut.Save()

Write-Host "Ярлык PIRAT с иконкой создан на рабочем столе."
