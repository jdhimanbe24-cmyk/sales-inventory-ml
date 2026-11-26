@echo off
rem Starts the Ketro ML service and the Cloudflare tunnel (ketro.in) in two windows.
rem Start the web app in IntelliJ first. Close the two windows to take the site offline.
cd /d "%~dp0"

set "CF="
if exist "%~dp0cloudflared.exe" set "CF=%~dp0cloudflared.exe"
if not defined CF if exist "%USERPROFILE%\cloudflared.exe" set "CF=%USERPROFILE%\cloudflared.exe"
if not defined CF where cloudflared >nul 2>nul && set "CF=cloudflared"
if not defined CF (
  echo cloudflared.exe not found. Download it into this folder with:
  echo curl -L -o cloudflared.exe https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
  pause
  exit /b 1
)

start "Ketro ML service" cmd /k python ml_service\app.py
start "Ketro tunnel - ketro.in" cmd /k ""%CF%" tunnel --config "%~dp0cloudflared-ketro.yml" run"
echo Started the ML service and the tunnel (ketro.in). Keep both windows open.
echo Make sure the web app is running in IntelliJ.
