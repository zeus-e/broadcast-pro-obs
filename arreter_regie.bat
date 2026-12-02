@echo off
chcp 65001 >nul
powershell -NoProfile -Command "try { Invoke-RestMethod -Method Post -TimeoutSec 2 http://127.0.0.1:8800/api/shutdown | Out-Null; Write-Host 'Serveur de regie arrete proprement (OBS reste ouvert).' } catch { Write-Host 'Aucun serveur actif sur le port 8800.' }"
timeout /t 2 >nul
