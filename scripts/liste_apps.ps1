$sortie = @()

# 1. Programmes installés (registre : machine 64, machine 32, utilisateur)
$cles = @(
  "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
  "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"
)
$prog = Get-ItemProperty $cles -ErrorAction SilentlyContinue |
  Where-Object { $_.DisplayName } |
  Sort-Object DisplayName -Unique |
  ForEach-Object { "{0} | {1}" -f $_.DisplayName, $_.InstallLocation }
$sortie += "=== PROGRAMMES (registre) ==="
$sortie += $prog

# 2. Apps du menu démarrer (inclut Store et exécution par AppID)
$sortie += ""
$sortie += "=== APPS DU MENU DEMARRER ==="
$sortie += (Get-StartApps | ForEach-Object { "{0} | {1}" -f $_.Name, $_.AppID })

# 3. Packages Store installés pour l'utilisateur
$sortie += ""
$sortie += "=== APPX (STORE) ==="
$sortie += (Get-AppxPackage | Sort-Object Name | ForEach-Object { "{0} | {1}" -f $_.Name, $_.PackageFamilyName })

$fichier = Join-Path $PSScriptRoot "..\docs\apps-installees.txt"
New-Item -ItemType Directory -Force -Path (Split-Path $fichier) | Out-Null
$sortie | Out-File -FilePath $fichier -Encoding utf8
Write-Output ("ecrit : {0} ({1} lignes)" -f $fichier, $sortie.Count)
