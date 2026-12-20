@echo off
title Sillage
cd /d "%~dp0"
set "SILLAGE_EXE=%~dp0sillage\target\release\sillage.exe"
if not exist "%SILLAGE_EXE%" (
    set "SILLAGE_EXE=%LOCALAPPDATA%\Sillage\Sillage.exe"
)
if not exist "%SILLAGE_EXE%" (
    echo Sillage est introuvable. Compilez d'abord avec : cd sillage ^&^& npm run tauri build
    pause
    exit /b 1
)
rem SILLAGE_RACINE : dossier qui contient models\ et sillage\config.json (jamais embarqués)
set "SILLAGE_RACINE=%~dp0"
rem Arguments transmis a l'application, par exemple : lance_sillage.cmd --texte "Ouvre les parametres"
start "" "%SILLAGE_EXE%" %*
