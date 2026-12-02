@echo off
chcp 65001 >nul
title Regie OBS — Mode Tablette Wi-Fi securise
cd /d "%~dp0"

powershell -NoProfile -Command "try { Invoke-RestMethod -Method Post -TimeoutSec 1 http://127.0.0.1:8800/api/shutdown | Out-Null; Start-Sleep -Milliseconds 500 } catch {}"

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" serveur.py --port 8800 --tablette
) else (
  python serveur.py --port 8800 --tablette
)
pause
