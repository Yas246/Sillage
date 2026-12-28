# Ouvre l'app construite par `bundle.ps1` sur cette machine et regarde ce qu'elle
# fait. Fait pour la machine prêtée par GitHub : personne n'y travaille.
#
#   pwsh essai.ps1
#
# Tout ce qu'elle voit va dans build/essai : photos de l'écran et journaux.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$app = Join-Path $PSScriptRoot 'build/windows/ZeDriver'
$exe = Join-Path $app 'zedriver.exe'
$out = Join-Path $PSScriptRoot 'build/essai'
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null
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

function Use-Folder($name) {
    $env:APPDATA = Join-Path $out "donnees-$name"
    New-Item -ItemType Directory -Force $env:APPDATA | Out-Null
}

function Save-Log($name) {
    $log = Join-Path $env:APPDATA 'ZeDriver/logs/flashstt.log'
    if (Test-Path $log) { Copy-Item $log (Join-Path $out "$name.log"); Get-Content $log -Tail 60 } else { "pas de journal ($name)" }
}

Write-Output '== 1. La vraie app, comme au premier lancement'
Use-Folder 'vraie'
# Lancée d'ailleurs, comme depuis le menu Démarrer : elle doit trouver ses fichiers.
$real = Start-Process $exe -PassThru -WorkingDirectory $env:SystemRoot -RedirectStandardError (Join-Path $out 'vraie-erreurs.txt')
Start-Sleep 12
Save-Screen 'vraie-1'
if ($real.HasExited) {
    $failures += "l'app s'est arrêtée toute seule (code $($real.ExitCode))"
    Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'Application Error' } -MaxEvents 2 -ErrorAction SilentlyContinue | ForEach-Object Message
} else {
    $real.Refresh()
    "fenêtre : « $($real.MainWindowTitle) », mémoire $([int]($real.WorkingSet64 / 1MB)) Mo, processeur $([math]::Round($real.CPU, 1)) s"
    if ($real.MainWindowTitle -ne 'ZeDriver') { $failures += 'la fenêtre principale ne s''est pas ouverte' }
    # Une seconde copie réveille la première et s'en va.
    $second = Start-Process $exe -PassThru
    if (-not $second.WaitForExit(10000)) { $failures += 'une seconde copie reste ouverte'; $second.Kill() }
    # Au repos, elle ne doit presque rien coûter.
    $real.Refresh(); $before = $real.CPU
    Start-Sleep 10
    $real.Refresh()
    "au repos : $([math]::Round(($real.CPU - $before) * 10, 1)) % d'un processeur"
    # Fenêtre fermée, elle reste près de l'horloge.
    $real.CloseMainWindow() | Out-Null
    Start-Sleep 3
    if ($real.HasExited) { $failures += "fermer la fenêtre arrête l'app (code $($real.ExitCode))" } else {
        $real.Refresh(); $before = $real.CPU
        Start-Sleep 10
        $real.Refresh()
        "fenêtre fermée : $([math]::Round(($real.CPU - $before) * 10, 1)) % d'un processeur, $([int]($real.WorkingSet64 / 1MB)) Mo"
        Save-Screen 'vraie-2'
        Stop-Process -Id $real.Id
    }
}
Save-Log 'vraie'

Get-Content (Join-Path $out 'vraie-erreurs.txt')

Write-Output '== 2. Le veilleur du modèle'
$start = New-Object System.Diagnostics.ProcessStartInfo $exe
$start.Arguments = "head `"$app/llama/llama-server.exe`" --help"
$start.UseShellExecute = $false
$start.RedirectStandardInput = $true
$head = [System.Diagnostics.Process]::Start($start)
if (-not $head.WaitForExit(30000)) { $failures += 'le veilleur ne rend pas la main'; $head.Kill() }
elseif ($head.ExitCode -ne 0) { $failures += "llama-server ne démarre pas (code $($head.ExitCode))" }

Write-Output '== 3. Les pages, la bande et une dictée, en essai'
Use-Folder 'essai'
$model = 'ggml-large-v3-turbo-q5_0.bin'
$kept = Join-Path $PSScriptRoot "build/modeles/$model"
$models = Join-Path $env:APPDATA 'ZeDriver/models'
New-Item -ItemType Directory -Force $models | Out-Null
$heard = Test-Path $kept
if ($heard) { New-Item -ItemType HardLink -Path (Join-Path $models $model) -Target $kept | Out-Null }
$shots = (Join-Path $out 'pages').Replace('\', '/')
$voice = (Resolve-Path ../test-assets/test_dictation.wav).Path.Replace('\', '/')
# Déjà passée par l'introduction, que la première partie a montrée.
'{"welcomed":true,"log_level":"debug","model_name":"' + $model + '"}' | Set-Content (Join-Path $env:APPDATA 'ZeDriver/settings.json')
$script = @('wait ready 30', 'windows')
foreach ($p in 'home', 'history', 'sessions', 'models', 'settings') { $script += "page $p", 'sleep 700', "shot $shots/$p", 'sleep 500' }
if ($heard) {
    $script += 'page home', "drop $voice", 'wait file 240', 'sleep 800', "shot $shots/fichier", 'sleep 400'
    $script += "say $voice", 'key dictate tap', 'sleep 3000', "shot $shots/ecoute", 'windows', 'sleep 9000', 'key dictate tap', 'wait done 240', 'sleep 500', "shot $shots/dicte", 'sleep 500'
}
# Le même fichier avec les modèles plus légers : ce que vaut un PC sans carte graphique.
foreach ($light in 'ggml-small.bin', 'ggml-base.bin', 'nemotron-3.5-asr-streaming-0.6b-Q8_0.gguf') {
    $kept = Join-Path $PSScriptRoot "build/modeles/$light"
    if (-not (Test-Path $kept)) { continue }
    New-Item -ItemType HardLink -Path (Join-Path $models $light) -Target $kept | Out-Null
    $script += "set model_name $light", 'sleep 8000', "drop $voice", 'wait file 240', 'sleep 1000'
}
$script += 'close', 'wait closed 5', 'quit'
$env:FLASH_SAFE = '1'
$env:FLASH_SCRIPT = Join-Path $out 'scenario.txt'
$script | Set-Content $env:FLASH_SCRIPT
$trial = Start-Process $exe -PassThru -WorkingDirectory $env:SystemRoot -RedirectStandardError (Join-Path $out 'essai-erreurs.txt')
Start-Sleep 8
Save-Screen 'essai-1'
if (-not $trial.WaitForExit(600000)) { $failures += 'le scénario ne finit pas'; Save-Screen 'essai-bloque'; $trial.Kill() }
elseif ($trial.ExitCode -ne 0) { $failures += "le scénario a échoué (code $($trial.ExitCode))" }
Get-Content (Join-Path $out 'essai-erreurs.txt')
Remove-Item Env:FLASH_SAFE, Env:FLASH_SCRIPT
Save-Log 'essai'

# Les données d'essai ne servent plus à rien, et le modèle pèse lourd.
Get-ChildItem $out -Directory -Filter 'donnees-*' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
if ($failures) { $failures | ForEach-Object { Write-Output "::error::$_" }; exit 1 }
'tout est bon'
