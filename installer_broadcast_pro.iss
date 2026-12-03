; Script Inno Setup 6 — Broadcast Pro (Régie Culte & OBS)
; Compile avec Inno Setup : "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer_broadcast_pro.iss
; Pour signer automatiquement : passez /Ssigntool="signtool.exe sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a $f"

#define MyAppName "Broadcast Pro — Régie Culte & OBS"
#define MyAppShort "Broadcast Pro"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "MCCS Broadcast Pro"
#define MyAppExeName "MCCS_Broadcast_Pro.exe"

[Setup]
AppId={{7B4E1A93-4F2A-4D7F-9A61-9F1A8E3D21B0}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\BroadcastPro
DefaultGroupName={#MyAppShort}
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=dist
OutputBaseFilename=Setup_Broadcast_Pro
SetupIconFile=icone_mccs.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\MCCS_Broadcast_Pro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppShort}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autoprograms}\{#MyAppShort} — Mode Tablette Wi-Fi"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--tablette"
Name: "{autodesktop}\{#MyAppShort}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppShort, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
