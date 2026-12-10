#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif

[Setup]
AppId={{D9D4A1E4-1B5D-4F8D-9B8A-6F1D3A2C7E50}
AppName=VODRIFT
AppVersion={#AppVersion}
AppPublisher=VODRIFT
DefaultDirName={localappdata}\Programs\VODRIFT
DefaultGroupName=VODRIFT
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\dist\installer
OutputBaseFilename=VODRIFT-Setup
SetupIconFile=..\assets\icons\vodrift.ico
UninstallDisplayIcon={app}\VODRIFT.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
Uninstallable=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\VODRIFT\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\VODRIFT"; Filename: "{app}\VODRIFT.exe"
Name: "{autodesktop}\VODRIFT"; Filename: "{app}\VODRIFT.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\VODRIFT.exe"; Description: "Launch VODRIFT"; Flags: postinstall nowait skipifsilent
