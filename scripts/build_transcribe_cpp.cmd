@echo off
setlocal
set VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat
cd /d "%~dp0..\tools"
call "%VCVARS%" >nul 2>&1
if not exist src-transcribe\transcribe-cli.exe (
  git clone --depth 1 https://github.com/handy-computer/transcribe.cpp.git src-transcribe
)
echo === configure ===
"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe" -S src-transcribe -B build-transcribe -G Ninja -DCMAKE_BUILD_TYPE=Release -DTRANSCRIBE_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF
if errorlevel 1 goto :fin
echo === build ===
ninja -C build-transcribe transcribe-cli
:fin
echo BUILD_TRANSCRIBE_FINI
