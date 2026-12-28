# Construit « ZeDriver » pour Windows et le range dans
# build/ZeDriver-<version>-Windows.zip, puis en fait l'installateur (`installeur.ps1`),
# build/ZeDriver-<version>-Windows.exe : c'est lui qu'on donne.
#
#   pwsh bundle.ps1
#
# Il faut d'abord les bibliothèques de `speech/vendor/build.ps1`.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location $PSScriptRoot

$found = Select-String -Path core/types.blood -Pattern '^pub const VERSION: str = "(.*)"$'
if (-not $found) { throw 'version introuvable dans core/types.blood' }
$version = $found.Matches[0].Groups[1].Value

$app = Join-Path $PSScriptRoot 'build/windows/ZeDriver'
if (Test-Path $app) { Remove-Item -Recurse -Force $app }
New-Item -ItemType Directory -Force "$app/Resources/fonts", "$app/Resources/icons", "$app/llama" | Out-Null

blood build app --release -o "$app/zedriver.exe"
Remove-Item "$app/*.pdb" -ErrorAction SilentlyContinue

Copy-Item app/assets/fonts/* "$app/Resources/fonts/"
Copy-Item app/assets/icons/tray-*.png "$app/Resources/icons/"

# Le programme qui fait réfléchir le modèle : la même version que `llama.sh`,
# prête chez ses auteurs. Seul ce dont le serveur a besoin est livré.
$tag = 'b12359'
$sha256 = 'e8d18c6e4210cca87e7307c2ea78363ac8d158e4e1397358ec96ab70b53a0d5e'
$zip = "build/llama-$tag-win-vulkan-x64.zip"
if (-not (Test-Path $zip)) {
    Invoke-WebRequest "https://github.com/ggml-org/llama.cpp/releases/download/$tag/llama-$tag-bin-win-vulkan-x64.zip" -OutFile $zip
}
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha256) { throw "empreinte de $zip inattendue" }
$raw = 'build/llama-win'
if (Test-Path $raw) { Remove-Item -Recurse -Force $raw }
Expand-Archive $zip -DestinationPath $raw
$server = Get-ChildItem $raw -Recurse -Filter llama-server.exe | Select-Object -First 1
if (-not $server) { throw 'llama-server.exe absent de l''archive' }
Copy-Item $server.FullName "$app/llama/"
Copy-Item "$($server.DirectoryName)/*.dll" "$app/llama/"
Get-ChildItem $raw -Recurse -Filter 'LICENSE*' | Copy-Item -Destination "$app/llama/"
Invoke-WebRequest "https://raw.githubusercontent.com/ggml-org/llama.cpp/$tag/LICENSE" -OutFile "$app/llama/LICENSE-llama.cpp"

# Les bibliothèques C++ de Microsoft : absentes d'un Windows tout neuf.
$where = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$studio = & $where -latest -products * -property installationPath
$redist = Get-ChildItem "$studio/VC/Redist/MSVC/*/x64/Microsoft.VC*.CRT" -Directory | Sort-Object FullName | Select-Object -Last 1
if (-not $redist) { throw 'bibliothèques C++ de Microsoft introuvables' }
foreach ($dll in 'vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll') {
    Copy-Item "$($redist.FullName)/$dll" $app
    Copy-Item "$($redist.FullName)/$dll" "$app/llama/"
}

$out = "build/ZeDriver-$version-Windows.zip"
if (Test-Path $out) { Remove-Item $out }
Compress-Archive -Path $app -DestinationPath $out
./installeur.ps1 -Version $version
Get-ChildItem $app -Recurse -File | Measure-Object Length -Sum | ForEach-Object { "$($_.Count) fichiers, $([int]($_.Sum / 1MB)) Mo" }
$out
