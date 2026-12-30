@echo off
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" (where python >nul 2>nul && set PY=python)
if "%PY%"=="" (
  echo Python was not found.
  pause
  exit /b 1
)
echo === Installing requirements ===
%PY% -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
  echo Failed to install requirements.
  pause
  exit /b 1
)
echo === Building Nazaraty.exe (folder mode = fast startup) ===
%PY% -m PyInstaller --noconfirm --clean --windowed --onedir --name Nazaraty --icon assets\icon.ico --add-data "assets;assets" --exclude-module tkinter app.py
if errorlevel 1 (
  echo Build failed. Copy the message above and send it to Claude.
  pause
  exit /b 1
)
echo === Creating desktop shortcut ===
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'Nazaraty.lnk')); $s.TargetPath='%CD%\dist\Nazaraty\Nazaraty.exe'; $s.WorkingDirectory='%CD%\dist\Nazaraty'; $s.Save()"
echo.
echo Done. Program: %CD%\dist\Nazaraty\Nazaraty.exe  (a shortcut was added to your Desktop)
pause
