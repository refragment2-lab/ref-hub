@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Zum Testen ohne EXE-Build. Braucht einmal build.bat (fuer die Build-Umgebung) ODER: pip install PySide6
if exist ".venv-build\Scripts\pythonw.exe" (
  start "" ".venv-build\Scripts\pythonw.exe" hub\start.py
) else (
  echo Bitte zuerst build.bat einmal ausfuehren (legt die Python-Umgebung an).
  pause
)
