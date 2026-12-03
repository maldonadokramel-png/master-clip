; Inno Setup: crea MasterClipSetup.exe a partir de dist\MasterClip
#define AppName "Master Clip"
#define AppVersion "2.0.0"
#define AppExe "MasterClip.exe"

[Setup]
AppId={{6F1C2B8E-3A57-4D3B-9E0A-4C8E7B1D2F90}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Master Clip
DefaultDirName={autopf}\Master Clip
DefaultGroupName=Master Clip
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=salida
OutputBaseFilename=MasterClipSetup
SetupIconFile=masterclip.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
DiskSpanning=no
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "dist\MasterClip\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Master Clip"; Filename: "{app}\{#AppExe}"
Name: "{group}\Carpeta de clips"; Filename: "{%USERPROFILE}\Videos\Master Clip\proyectos"
Name: "{group}\Desinstalar Master Clip"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Master Clip"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Dirs]
Name: "{%USERPROFILE}\Videos\Master Clip\proyectos"; Flags: uninsneveruninstall

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir Master Clip ahora"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "KillApp"

[Messages]
es.WelcomeLabel2=Esto instalará [name/ver] en tu PC.%n%nMaster Clip convierte videos largos en clips verticales con subtítulos, gratis y sin internet.%n%nLa primera vez que proceses un video se descargará el modelo de transcripción (unos 1,5 GB).
