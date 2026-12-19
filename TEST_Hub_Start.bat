@echo off
chcp 65001 >nul
cd /d "%~dp0"
title RE:F Hub - Starttest
echo.
echo  RE:F Hub Starttest - zeigt Fehler direkt hier im Fenster.
echo  Protokoll: hub_starttest_log.txt
echo.
echo ===== Starttest %date% %time% ===== > hub_starttest_log.txt
if not exist ".venv-build\Scripts\python.exe" (
  echo  [FEHLER] .venv-build fehlt - erst build.bat ausfuehren.
  pause & exit /b 1
)
echo  [1/2] Starte Hub aus dem Quellcode mit Konsole ...
echo        (Wenn das Hub-Fenster aufgeht: einfach wieder schliessen.)
".venv-build\Scripts\python.exe" -X faulthandler hub\start.py >> hub_starttest_log.txt 2>&1
echo        Rueckgabewert: %errorlevel% >> hub_starttest_log.txt
echo.
echo  [2/2] Ergebnis:
type hub_starttest_log.txt
echo.
echo  Fertig. Claude kann hub_starttest_log.txt jetzt selbst lesen.
pause
