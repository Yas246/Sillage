param(
    [Parameter(Mandatory)][string]$Version,
    [string]$App = (Join-Path $PSScriptRoot 'build/windows/ZeDriver')
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location $PSScriptRoot

if (-not (Test-Path "$App/zedriver.exe")) { throw "zedriver.exe absent de $App" }
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup --yes --no-progress | Out-Null }
$out = Join-Path $PSScriptRoot 'build'
& $iscc /Qp "/DVERSION=$Version" "/DAPP=$((Resolve-Path $App).Path)" "/DOUT=$out" installeur.iss
$exe = "$out\ZeDriver-$Version-Windows.exe"
"$exe, $([int]((Get-Item $exe).Length / 1MB)) Mo"
