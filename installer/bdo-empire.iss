; Inno Setup script: self-contained per-user installer for bdo-empire.
; Built by CI: ISCC /DAppVersion=<version> installer\bdo-empire.iss
; Expects dist\bdo-empire.exe, dist\bdo-goals-wizard.exe and installer\blight.ico.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{7B6D3C1E-2F4A-4E8B-9C1D-BD0E3A1F5C21}
AppName=BDO Empire
AppVersion={#AppVersion}
AppVerName=BDO Empire {#AppVersion}
AppPublisher=Huezenberg
DefaultDirName={localappdata}\Programs\BDO Empire
DefaultGroupName=BDO Empire
DisableProgramGroupPage=yes
; per-user install: no admin prompt, and the data folder next to the exe stays writable
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\output
OutputBaseFilename=bdo-empire-instalador
SetupIconFile=blight.ico
UninstallDisplayIcon={app}\bdo-goals-wizard.exe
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

[Files]
Source: "..\dist\bdo-goals-wizard.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\bdo-empire.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\PORTABLE.md"; DestDir: "{app}"; DestName: "LEIA-ME.md"; Flags: ignoreversion

[Icons]
Name: "{group}\Assistente de Metas (Blight)"; Filename: "{app}\bdo-goals-wizard.exe"; WorkingDir: "{app}"
Name: "{group}\Otimizador BDO Empire"; Filename: "{app}\bdo-empire.exe"; WorkingDir: "{app}"
Name: "{group}\Pasta dos planos"; Filename: "{app}"
Name: "{group}\{cm:UninstallProgram,BDO Empire}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Assistente de Metas (Blight)"; Filename: "{app}\bdo-goals-wizard.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\bdo-goals-wizard.exe"; Description: "{cm:LaunchProgram,Assistente de Metas}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; caches and downloaded data; the user's plans folder is kept
Type: filesandordirs; Name: "{app}\bdo-empire-data"
Type: files; Name: "{app}\assistente-erros.log"
