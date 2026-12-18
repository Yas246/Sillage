@echo off
setlocal
set VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat
cd /d "%~dp0..\tools"
call "%VCVARS%" >nul 2>&1
ninja -C build-ninja whisper-server
echo BUILD_SERVER_FINI
