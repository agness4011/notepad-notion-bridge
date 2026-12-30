@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0memo_bridge.py"
  if errorlevel 1 pause
  exit /b
)
where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0memo_bridge.py"
  if errorlevel 1 pause
  exit /b
)
echo Python 3 with tkinter is required.
echo https://www.python.org/downloads/windows/
pause
