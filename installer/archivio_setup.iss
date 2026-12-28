; Script Inno Setup 6 — Installer / Aggiornamento Windows per Archivio Documenti Pro
; Aggiorna solo il programma in {localappdata}\ArchivioDocumentiPro_App
; senza mai toccare i dati aziendali ({localappdata}\ArchivioDocumentiPro) ne' la cartella Sync.

#ifndef MyAppVersion
  #define MyAppVersion "0.1.2"
#endif
#ifndef MySourceDir
  #define MySourceDir "..\dist\_stage"
#endif
#ifndef MyOutputDir
  #define MyOutputDir "..\dist"
#endif

[Setup]
AppId={{8E9A2F41-3C14-4C91-9B18-7F2B4D61A011}
AppName=Archivio Documenti Pro
AppVersion={#MyAppVersion}
AppVerName=Archivio Documenti Pro v{#MyAppVersion}
AppPublisher=Archivio Documenti Pro
DefaultDirName={localappdata}\ArchivioDocumentiPro_App
DefaultGroupName=Archivio Documenti Pro
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#MyOutputDir}
OutputBaseFilename=Setup_ArchivioDocumentiPro_v{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Archivio Documenti Pro

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un collegamento sul &Desktop"; GroupDescription: "Collegamenti:"

[InstallDelete]
; Pulisce solo il codice applicativo precedente; conserva .venv e NON tocca mai i dati aziendali
Type: filesandordirs; Name: "{app}\backend"
Type: filesandordirs; Name: "{app}\frontend"

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Archivio Documenti Pro"; Filename: "{app}\avvia.bat"; WorkingDir: "{app}"
Name: "{group}\Disinstalla Archivio Documenti Pro"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Archivio Documenti Pro"; Filename: "{app}\avvia.bat"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\setup_venv.bat"; WorkingDir: "{app}"; StatusMsg: "Configurazione ambiente Python e dipendenze..."
Filename: "{app}\avvia.bat"; WorkingDir: "{app}"; Description: "Avvia Archivio Documenti Pro"; Flags: nowait postinstall skipifsilent shellexec
