@echo off
setlocal
call "%~dp0build_pkg.bat" %*
exit /b %ERRORLEVEL%
