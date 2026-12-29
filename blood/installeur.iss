[Setup]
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
CloseApplications=no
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
Type: filesandordirs; Name: "{app}\llama"
Type: filesandordirs; Name: "{app}\Resources"

[Files]
Source: "{#APP}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\ZeDriver"; Filename: "{app}\zedriver.exe"
Name: "{autodesktop}\ZeDriver"; Filename: "{app}\zedriver.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "ZeDriver"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\zedriver.exe"; Flags: nowait

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /t /im zedriver.exe"; Flags: runhidden; RunOnceId: "fermer"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  if Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /t /im zedriver.exe', '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0) then
    Sleep(1000);
  Result := '';
end;

function SetTimer(Wnd, Id, Elapse, Proc: LongWord): LongWord; external 'SetTimer@user32.dll stdcall';
function KillTimer(Wnd, Id: LongWord): LongWord; external 'KillTimer@user32.dll stdcall';

procedure Tick(Wnd, Msg, Id, Time: LongWord);
begin
  if WizardForm.Visible and (WizardForm.CurPageID = wpReady) then begin
    KillTimer(0, Id);
    WizardForm.NextButton.OnClick(WizardForm.NextButton);
  end;
end;

procedure InitializeWizard;
begin
  if not WizardSilent then
    SetTimer(0, 0, 100, CreateCallback(@Tick));
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  Data := ExpandConstant('{userappdata}\ZeDriver');
  if (Step = usPostUninstall) and DirExists(Data) and not UninstallSilent then
    if MsgBox('Supprimer aussi tes réglages, ton historique et les modèles (environ 3 Go) ?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Data, True, True, True);
end;
