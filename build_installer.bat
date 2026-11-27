@echo off
setlocal
cd /d "%~dp0"
call build_windows.bat || exit /b 1
set PY=py -3.11
%PY% --version >nul 2>&1 || set PY=py -3
for /f %%v in ('%PY% -c "from sifo_game_hub.config import APP_VERSION as v; print(v)"') do set VER=%%v
set ISCC=
where ISCC.exe >nul 2>&1 && set ISCC=ISCC.exe
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set ISCC="%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (echo Inno Setup 6 not found. Install it from https://jrsoftware.org/isdl.php & exit /b 1)
%ISCC% /DMyAppVersion=%VER% installer\SIFO-GAME-HUB.iss || exit /b 1
echo Installer ready: installer\Output\SIFO-GAME-HUB-Setup-%VER%.exe
endlocal
