@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3.12 build_pkg.py %*
set "BUILD_RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %BUILD_RESULT%
