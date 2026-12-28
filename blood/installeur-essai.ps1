# Installe ZeDriver comme une personne, sur la machine prêtée par GitHub, puis le met à
# jour pendant qu'il tourne, puis le désinstalle. Photos dans build/installeur.
#
#   pwsh installeur-essai.ps1 -Setup build/ZeDriver-0.4.12-Windows.exe
param([Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$out = Join-Path $PSScriptRoot 'build/installeur'
New-Item -ItemType Directory -Force $out | Out-Null
$dir = Join-Path $env:LOCALAPPDATA 'Programs/ZeDriver'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'ZeDriver.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ZeDriver.lnk'
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$failures = @()

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Save-Screen($name) {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $image = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $on = [System.Drawing.Graphics]::FromImage($image)
    $on.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $image.Save((Join-Path $out "$name.png"))
    $on.Dispose(); $image.Dispose()
}
function Wait-Until($seconds, $check) {
    for ($i = 0; $i -lt $seconds * 4; $i++) { if (& $check) { return $true }; Start-Sleep -Milliseconds 250 }
    $false
}
# Vrai si l'installateur finit seul. Sinon, un appui sur Entrée pour voir la suite.
function Install-It($photo) {
    $it = Start-Process $Setup -PassThru
    Start-Sleep 2
    Save-Screen "$photo-pendant"
    $alone = $it.WaitForExit(30000)
    if (-not $alone) {
        Save-Screen "$photo-bloque"
        (New-Object -ComObject WScript.Shell).AppActivate('Installation - ZeDriver') | Out-Null
        [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
        if (-not $it.WaitForExit(30000)) { Save-Screen "$photo-perdu"; $it.Kill() }
    }
    if ($it.HasExited -and $it.ExitCode -ne 0) { $script:failures += "$photo a échoué (code $($it.ExitCode))" }
    $alone
}
function Get-App { Get-Process zedriver -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq 'ZeDriver' } | Select-Object -First 1 }

Write-Output '== 1. Un double-clic, aucune question'
if (-not (Install-It 'installation')) { $failures += "l'installateur attend quelque chose" }
if (-not (Wait-Until 30 { Get-App })) { $failures += "l'app ne s'ouvre pas après l'installation" }
Start-Sleep 3
Save-Screen 'ouverte'
foreach ($p in "$dir/zedriver.exe", "$dir/llama/llama-server.exe", "$dir/Resources/fonts/Inter-Regular.ttf", $menu, $desktop) {
    if (-not (Test-Path $p)) { $failures += "absent : $p" }
}
$first = Get-App
if ($first -and $first.Path -ne (Resolve-Path "$dir/zedriver.exe").Path) { $failures += "l'app ouverte n'est pas celle installée : $($first.Path)" }

Write-Output "== 2. Par-dessus, pendant que l'app tourne"
if (Test-Path "$dir/llama") { 'ancien' | Set-Content "$dir/llama/vieux.txt" }
if (-not (Install-It 'mise-a-jour')) { $failures += 'la mise à jour attend quelque chose' }
if (-not (Wait-Until 30 { $now = Get-App; $now -and (-not $first -or $now.Id -ne $first.Id) })) { $failures += "l'app ne se rouvre pas après la mise à jour" }
if (Test-Path "$dir/llama/vieux.txt") { $failures += 'un fichier de la version d''avant est resté' }

Write-Output "== 3. Désinstaller, app ouverte et inscrite au démarrage"
if (-not (Test-Path $run)) { New-Item $run | Out-Null }
Set-ItemProperty $run ZeDriver "`"$dir\zedriver.exe`" --autostart"
$data = Join-Path $env:APPDATA 'ZeDriver'
if (Test-Path "$dir/unins000.exe") { (Start-Process "$dir/unins000.exe" '/VERYSILENT' -PassThru).WaitForExit(60000) | Out-Null }
if (-not (Wait-Until 20 { -not (Test-Path "$dir/zedriver.exe") })) { $failures += "l'app est restée après la désinstallation" }
foreach ($p in $menu, $desktop) { if (Test-Path $p) { $failures += "resté : $p" } }
if (Get-Process zedriver -ErrorAction SilentlyContinue) { $failures += "l'app tourne encore" }
if ((Get-Item $run).GetValue('ZeDriver')) { $failures += 'elle démarre encore avec Windows' }
if (-not (Test-Path $data)) { $failures += 'les réglages sont partis sans qu''on le demande' }

if ($failures) { $failures | ForEach-Object { Write-Output "::error::$_" }; exit 1 }
'tout est bon'
