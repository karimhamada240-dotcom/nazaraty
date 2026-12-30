@echo off
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
  echo Python was not found. Install it from python.org and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install PySide6.
  pause
  exit /b 1
)
%PY% app.py
if errorlevel 1 (
  echo The program crashed. Copy the message above and send it to Claude.
  pause
)
