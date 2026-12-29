#ifndef AppVersion
#define AppVersion "1.0.0"
#endif
[Setup]
AppId={{C63CFDD0-7C80-49FB-B5AF-74A4C2C46320}
AppName=Market Pulse
AppVersion={#AppVersion}
AppPublisher=UDM_07
AppPublisherURL=https://github.com/ThienNguyen0210/UDM_07
AppUpdatesURL=https://github.com/ThienNguyen0210/UDM_07/releases/latest
DefaultDirName={localappdata}\Programs\Market Pulse
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableDirPage=auto
UninstallDisplayIcon={app}\MarketPulse.exe
OutputDir=..\dist
OutputBaseFilename=MarketPulse-Setup
SetupIconFile=..\build\market.ico
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
[Files]
Source: "..\dist\MarketPulse\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{userdesktop}\Market Pulse"; Filename: "{app}\MarketPulse.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Market Pulse\Market Pulse"; Filename: "{app}\MarketPulse.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Market Pulse\Market Pulse - Demo"; Filename: "{app}\MarketPulse.exe"; Parameters: "--demo"; WorkingDir: "{app}"
[Run]
Filename: "{app}\MarketPulse.exe"; Description: "Open Market Pulse"; Flags: postinstall nowait skipifsilent
Filename: "{app}\MarketPulse.exe"; Flags: nowait; Check: IsUpdate

[Code]
function IsUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:UPDATE|0}') = '1');
end;
