@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" %*
if errorlevel 1 (
    echo FastCapture build failed.
    pause
    exit /b 1
)
echo FastCapture build complete.
exit /b 0
