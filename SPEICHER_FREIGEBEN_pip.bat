@echo off
chcp 65001 >nul
title RE:F - pip-Zwischenspeicher leeren
echo.
echo  Der pip-Zwischenspeicher enthaelt nur heruntergeladene Installationsdateien
echo  (z. B. PyTorch, ca. 2,5 GB). Programme, Projekte und Einstellungen sind dort NICHT.
echo  Nach dem Leeren laedt eine neue Installation diese Dateien einfach neu aus dem Internet.
echo.
py -3.10 -m pip cache info
echo.
choice /C JN /M " Zwischenspeicher jetzt leeren? J = ja, N = nein"
if errorlevel 2 (echo  Nichts geaendert. & pause & exit /b 0)
py -3.10 -m pip cache purge
echo.
echo  Fertig.
pause
