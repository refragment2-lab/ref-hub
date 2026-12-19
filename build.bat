@echo off
chcp 65001 >nul
cd /d "%~dp0"
set LOG=%~dp0build_log.txt
title RE:F Hub Build 0%%
echo ===== Build %date% %time% ===== > "%LOG%"
echo.
echo  RE:F Hub - EXE bauen (Internet noetig beim ersten Mal)
echo.
set PY=
for %%V in (3.12 3.11 3.10) do if not defined PY (py -%%V -c "1" >nul 2>&1 && set PY=py -%%V)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if not defined PY (echo  [FEHLER] Kein Python 3.10-3.12 gefunden. & echo kein Python >> "%LOG%" & (if not "%~1"=="/auto" pause) & exit /b 1)
echo Python: %PY% >> "%LOG%"

title RE:F Hub Build 10%%
echo  [1/5]  10%%  Build-Umgebung ...
if not exist ".venv-build\Scripts\python.exe" %PY% -m venv .venv-build >> "%LOG%" 2>&1 || goto :err
set VPY=.venv-build\Scripts\python.exe
title RE:F Hub Build 25%%
echo  [2/5]  25%%  Pakete (PySide6, PyInstaller) ...
"%VPY%" -m pip install --upgrade pip >> "%LOG%" 2>&1
"%VPY%" -m pip install -r requirements-hub.txt >> "%LOG%" 2>&1 || goto :err

title RE:F Hub Build 50%%
echo  [3/5]  50%%  EXE bauen ...
if exist "dist\RE-F Hub" (
  echo         Alter Build wird nach dist\alt_... verschoben, nicht geloescht ...
  move "dist\RE-F Hub" "dist\alt_%date:~-4%%date:~3,2%%date:~0,2%_%time:~0,2%%time:~3,2%" >> "%LOG%" 2>&1
)
"%VPY%" -m PyInstaller --noconfirm --clean --windowed --name "RE-F Hub" --icon assets\icon.ico --paths hub ^
  --exclude-module tkinter --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml --exclude-module PySide6.QtPdf ^
  hub\start.py >> "%LOG%" 2>&1 || goto :err

title RE:F Hub Build 80%%
echo  [4/5]  80%%  Logos, Farben, Patches dazulegen ...
xcopy /E /I /Y assets "dist\RE-F Hub\assets" >> "%LOG%" 2>&1
xcopy /E /I /Y patches "dist\RE-F Hub\patches" >> "%LOG%" 2>&1
copy /Y LIESMICH.txt "dist\RE-F Hub\" >> "%LOG%" 2>&1
copy /Y CHANGELOG.txt "dist\RE-F Hub\" >> "%LOG%" 2>&1

title RE:F Hub Build 90%%
echo  [5/5]  90%%  Paket packen ...
if exist "dist\RE-F_Hub_Windows.zip" del "dist\RE-F_Hub_Windows.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\RE-F Hub' -DestinationPath 'dist\RE-F_Hub_Windows.zip'" >> "%LOG%" 2>&1 || goto :err
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set ISCC="%ProgramFiles%\Inno Setup 6\ISCC.exe"
if defined ISCC (
  echo         Inno Setup gefunden - baue RE-F_Hub_Setup.exe ...
  %ISCC% installer\hub_setup.iss >> "%LOG%" 2>&1
) else (
  echo         Inno Setup nicht installiert - nur ZIP gebaut (Setup-EXE optional, siehe VEROEFFENTLICHEN.txt^)
)
title RE:F Hub Build 100%%
echo.
echo  FERTIG:
echo    dist\RE-F Hub\RE-F Hub.exe        (zum Testen doppelklicken)
echo    dist\RE-F_Hub_Windows.zip         (zum Hochladen)
if exist "dist\RE-F_Hub_Setup.exe" echo    dist\RE-F_Hub_Setup.exe           (Installer zum Hochladen)
echo FERTIG >> "%LOG%"
if not "%~1"=="/auto" pause
exit /b 0
:err
echo.
echo  [FEHLER] Abgebrochen. Letzte Zeilen aus build_log.txt:
powershell -NoProfile -Command "Get-Content -Tail 20 '%LOG%'"
if not "%~1"=="/auto" pause
exit /b 1
