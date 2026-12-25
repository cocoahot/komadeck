#define MyAppName "KomaDeck"
#ifndef MyAppVersion
#define MyAppVersion "1.0.1"
#endif
#define MyAppPublisher "KomaDeck Project"
#define MyAppExeName "KomaDeck.exe"

[Setup]
AppId={{8F6E2C41-3B9A-4D72-9A15-6E4C0B2D7F10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\KomaDeck
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=LICENSE_TERMS.txt
OutputDir=..\release\v{#MyAppVersion}
OutputBaseFilename=KomaDeck-Setup-{#MyAppVersion}
SetupIconFile=..\data\komadeck.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=zip/9
SolidCompression=no
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "デスクトップにショートカットを作成する"; GroupDescription: "追加タスク:"; Flags: unchecked
Name: "startup"; Description: "Windows 起動時にトレイ常駐で自動起動する"; GroupDescription: "追加タスク:"

[Files]
; Clean distribution: excludes personal data/ folder so every user starts fresh
Source: "..\dist\KomaDeck\KomaDeck.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\KomaDeck\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE_TERMS.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--tray"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} を起動する"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\data"
