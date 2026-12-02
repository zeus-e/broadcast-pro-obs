@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" "MCCS_Broadcast_Pro.py"
  exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "MCCS_Broadcast_Pro.py"
  exit /b 0
)
echo Python est introuvable. Lancez python -m venv .venv puis pip install -r requirements.txt
pause
