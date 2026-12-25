@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_dashboard.ps1" %*
endlocal
