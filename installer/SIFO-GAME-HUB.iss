; Inno Setup 6 script. Build the app first (build_windows.bat), then:
;   ISCC.exe /DMyAppVersion=2.3.0 installer\SIFO-GAME-HUB.iss
#ifndef MyAppVersion
  #define MyAppVersion "2.3.0"
#endif
#define MyAppName "SIFO GAME HUB"
#define MyAppExe "SIFO GAME HUB.exe"

[Setup]
AppId={{B6F3C1D2-7A4E-4C55-9E21-5D8A2F6E1A90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=SIFO
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=SIFO-GAME-HUB-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\SIFO GAME HUB\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

; User data (%APPDATA%\SIFOGameHub: library, log, covers) is intentionally kept on uninstall.
