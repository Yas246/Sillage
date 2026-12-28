; L'installateur de ZeDriver pour Windows : un double-clic, et l'app s'ouvre. Aucune
; question, aucun mot de passe d'administrateur. Appelé par `installeur.ps1`, avec
; /DVERSION=0.4.12 /DAPP=<dossier de l'app> /DOUT=<dossier d'arrivée>.

[Setup]
; Ne change jamais : c'est à lui que Windows reconnaît une mise à jour.
AppId={{7B0E5A53-6C1B-4B7E-9C55-2D1F0B8E9A41}
AppName=ZeDriver
AppVersion={#VERSION}
AppVerName=ZeDriver {#VERSION}
AppPublisher=ZeDriver
AppPublisherURL=https://zedriver.zecreator.com
VersionInfoVersion={#VERSION}
PrivilegesRequired=lowest
DefaultDirName={autopf}\ZeDriver
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
; Une mise à jour ferme l'app ouverte : ses fichiers sont pris.
CloseApplications=force
RestartApplications=no
SetupIconFile=app\assets\icons\icon.ico
UninstallDisplayIcon={app}\zedriver.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OUT}
OutputBaseFilename=ZeDriver-{#VERSION}-Windows

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[InstallDelete]
; Ce qu'une version d'avant livrait et que celle-ci ne livre plus.
Type: filesandordirs; Name: "{app}\llama"
Type: filesandordirs; Name: "{app}\Resources"

[Files]
Source: "{#APP}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\ZeDriver"; Filename: "{app}\zedriver.exe"
Name: "{autodesktop}\ZeDriver"; Filename: "{app}\zedriver.exe"

[Registry]
; « Démarrer avec Windows », que l'app inscrit elle-même : s'en va avec elle.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "ZeDriver"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\zedriver.exe"; Flags: nowait

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /t /im zedriver.exe"; Flags: runhidden; RunOnceId: "fermer"

[Code]
// Les modèles pèsent 3 Go : ils ne restent pas sans qu'on le dise.
procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  Data := ExpandConstant('{userappdata}\ZeDriver');
  if (Step = usPostUninstall) and DirExists(Data) and not UninstallSilent then
    if MsgBox('Supprimer aussi tes réglages, ton historique et les modèles (environ 3 Go) ?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Data, True, True, True);
end;
