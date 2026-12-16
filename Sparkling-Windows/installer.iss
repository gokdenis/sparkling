[Setup]
AppId=io.github.gokdenis.sparkling
AppName=Sparkling
AppVersion={#Version}
AppPublisher=Gökdeniz Kaymaz
AppPublisherURL=https://github.com/gokdenis/sparkling
DefaultDirName={localappdata}\Programs\Sparkling
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\Sparkling.exe
SetupIconFile=.build\Sparkling.ico
OutputDir=.build
OutputBaseFilename=Sparkling-{#Version}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplicationsFilter=Sparkling.exe,pythonw.exe,fingerprint.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: ".build\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\Sparkling"; Filename: "{app}\Sparkling.exe"
Name: "{autodesktop}\Sparkling"; Filename: "{app}\Sparkling.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\Sparkling.exe"; Description: "Open Sparkling"; Flags: postinstall nowait skipifsilent

[Code]
function InitializeSetup(): Boolean;
var
  Release: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM32, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Release) and (Release >= 528040);
  if not Result then
    MsgBox('Install .NET Framework 4.8 via Windows Update and run Setup again.', mbError, MB_OK);
end;
