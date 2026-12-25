; Inno Setup script: self-contained installer for BDO Empire.
; Built by CI: ISCC /DAppVersion=<version> installer\bdo-empire.iss
; Expects the PyInstaller folder in "dist\BDO Empire" (exe + _internal, with Python,
; the optimizer, the game data and the Workerman site inside), installer\logo.ico and
; installer\MicrosoftEdgeWebview2Setup.exe (runs only where WebView2 is missing).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{7B6D3C1E-2F4A-4E8B-9C1D-BD0E3A1F5C21}
AppName=BDO Empire
AppVersion={#AppVersion}
AppVerName=BDO Empire {#AppVersion}
AppPublisher=Huezenberg
AppPublisherURL=https://github.com/Huezenberg/bdo-empire
VersionInfoVersion={#AppVersion}
VersionInfoCompany=Huezenberg
VersionInfoProductName=BDO Empire
VersionInfoDescription=Instalador do BDO Empire
; Program Files by default; everything the app writes stays in subfolders made writable below
DefaultDirName={autopf}\BDO Empire
; an update always proposes the standard folder, even where an older copy was put elsewhere;
; that copy is removed below
UsePreviousAppDir=no
DefaultGroupName=BDO Empire
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=..\output
OutputBaseFilename=bdo-empire-instalador
SetupIconFile=logo.ico
UninstallDisplayIcon={app}\BDO Empire.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
; makes Windows draw the icons again, instead of the ones it remembers
ChangesAssociations=yes

; the program itself is only in Portuguese, so the installer offers no other language
[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
; downloads and caches: writable without running as administrator
Name: "{app}\bdo-empire-data"; Permissions: users-modify

[InstallDelete]
; files of the older two-program layout
Type: files; Name: "{app}\bdo-goals-wizard.exe"
Type: files; Name: "{app}\bdo-empire.exe"
Type: filesandordirs; Name: "{app}\_internal"
; plans now live in one folder per journey, copied from {app}\planos, which is kept
Type: files; Name: "{group}\Pasta dos planos.lnk"

[Files]
Source: "..\dist\BDO Empire\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; a file name of its own for the icon: Windows keeps showing the old picture for a name it knows
Source: "logo.ico"; DestDir: "{app}"; DestName: "bdo-empire-h.ico"; Flags: ignoreversion
Source: "..\PORTABLE.md"; DestDir: "{app}"; DestName: "LEIA-ME.md"; Flags: ignoreversion
Source: "MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView2

[Icons]
Name: "{group}\BDO Empire"; Filename: "{app}\BDO Empire.exe"; WorkingDir: "{app}"; IconFilename: "{app}\bdo-empire-h.ico"
Name: "{group}\{cm:UninstallProgram,BDO Empire}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\BDO Empire"; Filename: "{app}\BDO Empire.exe"; WorkingDir: "{app}"; IconFilename: "{app}\bdo-empire-h.ico"; Tasks: desktopicon

[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Instalando o WebView2 da Microsoft..."; Flags: waituntilterminated; Check: NeedsWebView2
Filename: "{app}\BDO Empire.exe"; Description: "{cm:LaunchProgram,BDO Empire}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
; caches and downloaded data; the plans folder is kept
Type: filesandordirs; Name: "{app}\bdo-empire-data"

[Code]
function HasVersion(Root: Integer; Key: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, Key + '\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version)
    and (Version <> '') and (Version <> '0.0.0.0');
end;

function PreviousDir: String;
begin
  Result := '';
  if not RegQueryStringValue(HKLM64, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B6D3C1E-2F4A-4E8B-9C1D-BD0E3A1F5C21}_is1', 'Inno Setup: App Path', Result) then
    Result := '';
  Result := RemoveBackslash(Result);
end;

{ Closes the copy that runs from another folder, together with the ones Setup finds by itself }
procedure RegisterExtraCloseApplicationsResources;
begin
  if (PreviousDir <> '') and FileExists(PreviousDir + '\BDO Empire.exe') then
    RegisterExtraCloseApplicationsResource(False, PreviousDir + '\BDO Empire.exe');
end;

{ One copy only: its uninstaller takes away what it installed and leaves every other file.
  Journeys and the profile are in the user's AppData, and are not touched }
procedure CurStepChanged(CurStep: TSetupStep);
var
  Old: String;
  Code: Integer;
begin
  if CurStep <> ssInstall then
    exit;
  Old := PreviousDir;
  if (Old = '') or (CompareText(Old, RemoveBackslash(ExpandConstant('{app}'))) = 0) then
    exit;
  if FileExists(Old + '\unins000.exe') then
    if not Exec(Old + '\unins000.exe', '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code) then
      Log('previous copy not removed: ' + SysErrorMessage(Code));
end;

function NeedsWebView2: Boolean;
begin
  Result := not (HasVersion(HKLM32, 'SOFTWARE') or HasVersion(HKLM64, 'SOFTWARE') or HasVersion(HKCU, 'Software'));
end;
