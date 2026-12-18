@echo off
setlocal
set VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat
set CMAKE=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe
cd /d "%~dp0..\tools"
call "%VCVARS%" >nul 2>&1
echo === configure ===
"%CMAKE%" -S src -B build-ninja -G Ninja -DGGML_CUDA=1 -DCMAKE_CUDA_ARCHITECTURES=75 -DWHISPER_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF -DCMAKE_BUILD_TYPE=Release
if errorlevel 1 goto :fin
echo === build ===
ninja -C build-ninja whisper-cli
:fin
echo BUILD_FINI
