@echo off
chcp 65001 >nul
cd /d "%~dp0"
title RE:F Hub - Bauen und Starten
echo.
echo  RE:F Hub: neue EXE bauen und danach starten
echo  ===========================================
echo.

rem --- laeuft der Hub noch? Dann kann die EXE nicht ersetzt werden.
:checkrun
tasklist /FI "IMAGENAME eq RE-F Hub.exe" 2>nul | find /I "RE-F Hub.exe" >nul
if not errorlevel 1 (
  echo  Der RE:F Hub ist noch offen. Bitte das Hub-Fenster schliessen,
  echo  dann hier eine Taste druecken.
  pause >nul
  goto :checkrun
)

call build.bat /auto
if errorlevel 1 (
  echo.
  echo  [FEHLER] Bauen hat nicht geklappt - die alte EXE wird NICHT gestartet.
  echo  Details: build_log.txt  ^(Claude kann die Datei selbst lesen^)
  pause
  exit /b 1
)

if not exist "dist\RE-F Hub\RE-F Hub.exe" (
  echo  [FEHLER] dist\RE-F Hub\RE-F Hub.exe fehlt nach dem Bauen.
  pause
  exit /b 1
)
echo.
echo  Starte RE:F Hub ...
echo %date% %time% gebaut und gestartet >> start_log.txt
start "" "dist\RE-F Hub\RE-F Hub.exe"
timeout /t 3 >nul
exit /b 0
