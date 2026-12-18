@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_local.ps1"
if errorlevel 1 (
    echo.
    echo PIRAT could not be started. Read the error above.
    pause
)
