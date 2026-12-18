# Interrupteurs radio de Windows (Wi-Fi, Bluetooth) : API Windows.Devices.Radios.
# Appele par src/actions.py : tools/radio.ps1 [-Kind WiFi|Bluetooth] [-State On|Off]
#
# Sans -State : lecture seule. Sortie, une ligne par radio 'genre|nom|etat', puis,
# apres une demande, 'statut|Allowed' (ou DeniedByUser, DeniedBySystem,
# Unspecified, AucuneRadio). Fichier en ASCII pur : Windows PowerShell 5.1 le
# relit en ANSI (un accent dans le code casse le script, mesure le 19/12).
param([string]$Kind = "", [string]$State = "")

[void][Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime]
[void][Windows.Devices.Radios.RadioState,Windows.System.Devices,ContentType=WindowsRuntime]
[void][Windows.Devices.Radios.RadioAccessStatus,Windows.System.Devices,ContentType=WindowsRuntime]
Add-Type -AssemblyName System.Runtime.WindowsRuntime

# Une operation WinRT attendue comme une tache (pas d'autre SDK ici)
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
  })[0]
function Await($WinRtTask, $ResultType) {
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(-1) | Out-Null
  $netTask.Result
}

function LesRadios {
  Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
}

$radios = LesRadios
if ($State -ne "") {
  $statuts = @()
  foreach ($r in $radios) {
    if ($Kind -eq "" -or "$($r.Kind)" -eq $Kind) {
      $statuts += "$(Await ($r.SetStateAsync([Windows.Devices.Radios.RadioState]::$State)) ([Windows.Devices.Radios.RadioAccessStatus]))"
    }
  }
  if ($statuts.Count -eq 0) { "statut|AucuneRadio" } else { "statut|" + ($statuts -join ",") }
  Start-Sleep -Milliseconds 600
  $radios = LesRadios
}
foreach ($r in $radios) { "$($r.Kind)|$($r.Name)|$($r.State)" }
