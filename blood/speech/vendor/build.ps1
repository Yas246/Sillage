# Construit les bibliothèques statiques de transcribe.cpp pour Windows (x64) :
# Vulkan pour toutes les cartes graphiques, le processeur (AVX2) sinon.
#
#   pwsh speech/vendor/build.ps1
#
# La même version que `build.sh`. Il faut Visual Studio (C++), cmake, ninja et le
# kit Vulkan (VULKAN_SDK).
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$version = '0.6.0'
$sha256 = '7f20aca77f01e07a7080ee850286b03518e65514b7478348287d2c7a7c69473e'
if (-not $env:VULKAN_SDK) { throw 'VULKAN_SDK manque : installe le kit Vulkan de LunarG' }

$work = Join-Path ([IO.Path]::GetTempPath()) "transcribe-$PID"
New-Item -ItemType Directory -Force "$work/dl", "$work/crate" | Out-Null
try {
    $crate = "$work/dl/src.crate"
    Invoke-WebRequest "https://static.crates.io/crates/transcribe-cpp-sys/transcribe-cpp-sys-$version.crate" -OutFile $crate
    if ((Get-FileHash $crate -Algorithm SHA256).Hash -ne $sha256) { throw "empreinte de $crate inattendue" }
    tar -xzf $crate -C "$work/crate"

    # L'environnement du compilateur de Microsoft, pour ninja.
    $where = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    $studio = & $where -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    cmd /c "`"$studio\VC\Auxiliary\Build\vcvars64.bat`" >nul && set" | ForEach-Object {
        $name, $value = $_ -split '=', 2
        if ($value) { Set-Item "env:$name" $value }
    }

    # GGML_NATIVE=OFF : sinon le programme ne marcherait que sur un processeur
    # comme celui qui construit. ggml garde alors AVX2, présent depuis 2013.
    cmake -S "$work/crate/transcribe-cpp-sys-$version" -B "$work/build" -G Ninja `
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl `
        -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreadedDLL -DCMAKE_INSTALL_LIBDIR=lib `
        -DTRANSCRIBE_INSTALL=ON -DTRANSCRIBE_BUILD_TESTS=OFF -DTRANSCRIBE_BUILD_EXAMPLES=OFF `
        -DTRANSCRIBE_BUILD_TOOLS=OFF -DTRANSCRIBE_BUILD_SHARED=OFF -DTRANSCRIBE_METAL=OFF `
        -DTRANSCRIBE_VULKAN=ON -DGGML_NATIVE=OFF -DTRANSCRIBE_USE_OPENMP=OFF -DTRANSCRIBE_USE_SYSTEM_BLAS=OFF
    cmake --build "$work/build" --parallel
    cmake --install "$work/build" --prefix "$work/prefix"
    # Si cette liste change avec la version, package.blood doit suivre.
    Get-Content "$work/prefix/lib/transcribe-link.json"

    $out = Join-Path $PSScriptRoot 'win'
    if (Test-Path $out) { Remove-Item "$out/*.lib" }
    New-Item -ItemType Directory -Force $out | Out-Null
    Copy-Item "$work/prefix/lib/*.lib" $out
    Copy-Item "$env:VULKAN_SDK/Lib/vulkan-1.lib" $out
    Get-ChildItem $out | Format-Table Name, Length
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
