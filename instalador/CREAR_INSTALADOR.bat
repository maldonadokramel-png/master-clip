@echo off
title Master Clip - crear instalador
cd /d "%~dp0"

set ISCC=
for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%USERPROFILE%\Tools\InnoSetup\ISCC.exe") do (
  if exist %%P set ISCC=%%P
)
if not defined ISCC (
  echo No encuentro Inno Setup. Instalalo primero y vuelve a abrir este archivo.
  pause
  exit /b 1
)

if not exist "dist\MasterClip\MasterClip.exe" (
  echo Empaquetando la app con PyInstaller...
  "..\.venv\Scripts\python.exe" -m PyInstaller MasterClip.spec --noconfirm || (pause & exit /b 1)
)

echo.
echo Creando MasterClipSetup.exe (comprimir 2,5 GB tarda varios minutos)...
%ISCC% MasterClip.iss || (pause & exit /b 1)
echo.
echo LISTO: el instalador esta en %~dp0salida\MasterClipSetup.exe
explorer "%~dp0salida"
pause
