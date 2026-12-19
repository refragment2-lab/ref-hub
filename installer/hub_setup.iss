; RE:F Hub – Windows-Installer (Inno Setup 6, kostenlos: https://jrsoftware.org/isinfo.php)
#define AppVer "1.0.0"
[Setup]
AppId={{5A0A1FA4-48EE-4DD2-A549-D1F11B41F57E}
AppName=RE:F Hub
AppVersion={#AppVer}
AppPublisher=RE:F
AppPublisherURL=https://refragment2-lab.github.io/ref-hub/
DefaultDirName={localappdata}\Programs\RE-F Hub
DefaultGroupName=RE-F Hub
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RE-F_Hub_Setup
SetupIconFile=..\assets\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\RE-F Hub.exe
[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
[Files]
Source: "..\dist\RE-F Hub\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{group}\RE:F Hub"; Filename: "{app}\RE-F Hub.exe"
Name: "{autodesktop}\RE:F Hub"; Filename: "{app}\RE-F Hub.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\RE-F Hub.exe"; Description: "RE:F Hub starten"; Flags: nowait postinstall skipifsilent
