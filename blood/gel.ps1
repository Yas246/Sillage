# Transcrit un fichier puis ferme la fenêtre, bien des fois, en changeant de modèle. Si l'app se fige, dit où chaque fil attend.
#
#   pwsh gel.ps1 <dossier de l'app> [fois]
param([Parameter(Mandatory)][string]$App, [int]$Times = 25)
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path (Join-Path $App 'zedriver.exe')).Path
$out = Join-Path $PSScriptRoot 'build/gel'
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
$env:APPDATA = Join-Path $out 'donnees'
$home_ = Join-Path $env:APPDATA 'ZeDriver'
New-Item -ItemType Directory -Force "$home_/models" | Out-Null

$voice = (Resolve-Path "$PSScriptRoot/../test-assets/test_dictation.wav").Path.Replace('\', '/')
$light = 'ggml-base.bin'; $flow = 'nemotron-3.5-asr-streaming-0.6b-Q8_0.gguf'
foreach ($m in $light, $flow) { New-Item -ItemType HardLink -Path "$home_/models/$m" -Target (Join-Path $PSScriptRoot "build/modeles/$m") | Out-Null }
$script = @('wait ready 30', 'sleep 4000')
# Le même fichier, fenêtre ouverte puis fermée, en alternant : ce que coûte la page.
for ($i = 0; $i -lt 5; $i++) { $script += "drop $voice", 'wait file 200', 'sleep 1200', 'close', 'wait closed 5', 'sleep 1200', "drop $voice", 'wait file 200', 'sleep 500', 'open', 'sleep 1200' }
# Vécu : figée en fermant, après une dictée (sa bande, Échap pris puis rendu) et un
# fichier lu par un modèle qu'on venait de choisir.
for ($i = 0; $i -lt $Times; $i++) {
    $m = if ($i % 2) { $light } else { $flow }
    $script += "say $voice", 'key dictate tap', 'sleep 1500', 'windows', 'sleep 1500', 'key dictate tap', 'wait done 120', 'sleep 500'
    $script += "set model_name $m", 'sleep 800', "drop $voice", 'wait file 120', 'sleep 1000', 'close', 'wait closed 5', 'sleep 300', 'open', 'sleep 500'
}
$script += 'close', 'wait closed 5', 'quit'
'{"welcomed":true,"log_level":"debug","model_name":"' + $light + '"}' | Set-Content "$home_/settings.json"
$env:FLASH_SAFE = '1'
$env:FLASH_SCRIPT = Join-Path $out 'scenario.txt'
$script | Set-Content $env:FLASH_SCRIPT
$log = "$home_/logs/flashstt.log"

$run = Start-Process $exe -PassThru -WorkingDirectory $env:SystemRoot -RedirectStandardError (Join-Path $out 'erreurs.txt')
$size = 0; $still = 0; $frozen = $false
while (-not $run.WaitForExit(5000)) {
    $now = if (Test-Path $log) { (Get-Item $log).Length } else { 0 }
    # Une transcription se tait longtemps, un aller-retour de fenêtre jamais.
    if ($now -eq $size) { $still++ } else { $still = 0; $size = $now }
    if ($still -ge 24) { $frozen = $true; break }
}
if ($frozen) {
    Write-Output '::error::app figée'
    $cdb = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\Debuggers\x64\cdb.exe" -ErrorAction SilentlyContinue
    if ($cdb) {
        $env:_NT_SYMBOL_PATH = "srv*$env:TEMP\sym*https://msdl.microsoft.com/download/symbols"
        & $cdb.FullName -pv -p $run.Id -c '~*kc 40; lm m flash*; ~*kb 12; q' 2>&1 | Tee-Object (Join-Path $out 'fils.txt') | Select-Object -First 400
    } else { 'cdb absent' }
    rundll32.exe C:\Windows\System32\comsvcs.dll, MiniDump $run.Id (Join-Path $out 'fige.dmp') full
    Start-Sleep 5
    $run.Kill()
}
Copy-Item $log (Join-Path $out 'gel.log')
Get-Content $log | Select-String 'transcri|chargé|EXPIR|ERROR' | Select-Object -First 30
Get-Content $log -Tail 8
"allers-retours : $((Select-String -Path $log -Pattern 'fenêtre fermée').Count)"
Remove-Item -Recurse -Force $env:APPDATA -ErrorAction SilentlyContinue
if ($frozen -or $run.ExitCode -ne 0) { "code $($run.ExitCode)"; exit 1 }
'tout est bon'
