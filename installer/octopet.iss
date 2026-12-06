; Inno Setup script for the Octopet Windows installer.
; Build dist\octopet.exe first, then: ISCC.exe /DAppVersion=X.Y.Z installer\octopet.iss
;
; Octopet installs for the current user without administrator rights, in a
; folder the user can write to, so its built-in updater can replace octopet.exe.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{FFD65BF0-C868-4EED-A84C-EF484F25ECBA}
AppName=Octopet
AppVersion={#AppVersion}
AppVerName=Octopet {#AppVersion}
AppPublisher=jf3tt
AppPublisherURL=https://github.com/jf3tt/github-workflow-helper
AppSupportURL=https://github.com/jf3tt/github-workflow-helper/issues
AppUpdatesURL=https://github.com/jf3tt/github-workflow-helper/releases
DefaultDirName={localappdata}\Programs\Octopet
DefaultGroupName=Octopet
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
SourceDir=..
OutputDir=dist
OutputBaseFilename=octopet-setup
SetupIconFile=assets\octopet.ico
UninstallDisplayIcon={app}\octopet.exe
UninstallDisplayName=Octopet
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Close a running Octopet before replacing or removing it.
CloseApplications=force
CloseApplicationsFilter=octopet.exe
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
english.StartAtSignIn=Start Octopet when I sign in to Windows
russian.StartAtSignIn=Запускать Octopet при входе в Windows
english.DesktopShortcut=Create a desktop shortcut
russian.DesktopShortcut=Создать ярлык на рабочем столе

[Tasks]
Name: "autostart"; Description: "{cm:StartAtSignIn}"
Name: "desktopicon"; Description: "{cm:DesktopShortcut}"; Flags: unchecked

[Files]
Source: "dist\octopet.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Octopet"; Filename: "{app}\octopet.exe"
Name: "{autodesktop}\Octopet"; Filename: "{app}\octopet.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
    ValueName: "Octopet"; ValueData: """{app}\octopet.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\octopet.exe"; Description: "{cm:LaunchProgram,Octopet}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Backups the updater keeps beside the executable.
Type: filesandordirs; Name: "{app}\.octopet-update-*"

[Code]
// Remove the sign-in entry when an upgrade clears the autostart option.
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not WizardIsTaskSelected('autostart') then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Octopet');
end;
