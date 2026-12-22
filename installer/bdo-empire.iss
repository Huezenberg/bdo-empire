; Inno Setup script: self-contained installer for BDO Empire.
; Built by CI: ISCC /DAppVersion=<version> installer\bdo-empire.iss
; Expects the PyInstaller folder in "dist\BDO Empire" (exe + _internal, with Python,
; the optimizer, the game data and the Workerman site inside) and installer\logo.ico.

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

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
; downloads, caches, plans and logs: writable without running as administrator
Name: "{app}\bdo-empire-data"; Permissions: users-modify
Name: "{app}\planos"; Permissions: users-modify

[InstallDelete]
; files of the older two-program layout
Type: files; Name: "{app}\bdo-goals-wizard.exe"
Type: files; Name: "{app}\bdo-empire.exe"
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\BDO Empire\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\PORTABLE.md"; DestDir: "{app}"; DestName: "LEIA-ME.md"; Flags: ignoreversion

[Icons]
Name: "{group}\BDO Empire"; Filename: "{app}\BDO Empire.exe"; WorkingDir: "{app}"
Name: "{group}\Pasta dos planos"; Filename: "{app}\planos"
Name: "{group}\{cm:UninstallProgram,BDO Empire}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\BDO Empire"; Filename: "{app}\BDO Empire.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\BDO Empire.exe"; Description: "{cm:LaunchProgram,BDO Empire}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
; caches and downloaded data; the plans folder is kept
Type: filesandordirs; Name: "{app}\bdo-empire-data"
