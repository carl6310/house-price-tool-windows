@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"

echo Running from: %CD%
echo Log file: %CD%\build-log.txt
echo.

if not exist "scripts\build_windows_exe.ps1" (
  echo.
  echo Missing scripts\build_windows_exe.ps1.
  echo Please run this file from the extracted project folder.
  echo.
  pause
  exit /b 1
)

echo.
echo Building the Windows portable package...
echo Run this once on the Windows packaging computer.
echo.

if exist "installers\python-3.12-amd64.exe" (
  echo Bundled Python installer found.
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Transcript -Path 'build-log.txt' -Force; try { & 'scripts\build_windows_exe.ps1' } finally { Stop-Transcript }"
if errorlevel 1 (
  echo.
  echo Build failed.
  echo Common reason: this computer does not have Python 3.10+ or Node.js 18+ installed.
  echo.
  echo Python: https://www.python.org/downloads/windows/
  echo Node.js: https://nodejs.org/
  echo.
  pause
  exit /b 1
)

echo.
echo Done.
echo Send this final zip to the user:
echo dist\房价整理工作台-Windows-免安装.zip
echo.
pause
