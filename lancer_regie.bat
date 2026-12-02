@echo off
chcp 65001 >nul
title Regie OBS — Lancement tout-en-un
cd /d "%~dp0"

set "PYW="
if exist ".venv\Scripts\pythonw.exe" set "PYW=.venv\Scripts\pythonw.exe"
if "%PYW%"=="" (
  where pythonw >nul 2>nul && set "PYW=pythonw"
)
if "%PYW%"=="" (
  echo Python est introuvable. Installez Python 3 ou creez .venv.
  pause
  exit /b 1
)

powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8800/bibles/index.json; exit 0 } catch { exit 1 }"
if errorlevel 1 (
  start "" "%PYW%" "%~dp0serveur.py" --port 8800
  powershell -NoProfile -Command "for($i=0;$i -lt 25;$i++){ try{ $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 http://127.0.0.1:8800/bibles/index.json; if($r.StatusCode -eq 200){ exit 0 } }catch{}; Start-Sleep -Milliseconds 400 }; exit 1"
  if errorlevel 1 (
    echo Le serveur local n'a pas demarre a temps.
    pause
    exit /b 1
  )
)

tasklist /FI "IMAGENAME eq obs64.exe" | find /I "obs64.exe" >nul
if errorlevel 1 (
  if exist "C:\Program Files\obs-studio\bin\64bit\obs64.exe" (
    pushd "C:\Program Files\obs-studio\bin\64bit"
    start "" "obs64.exe"
    popd
  ) else (
    echo Serveur pret sur http://127.0.0.1:8800/dock.html ^(OBS introuvable dans Program Files^).
  )
)
exit /b 0
