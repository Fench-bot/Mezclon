; Instalador de Mezclón (Inno Setup 6, https://jrsoftware.org/isinfo.php).
; Se compila con build_installer.bat después de build.bat (usa la carpeta dist\Mezclon).
; No se pudo compilar ni probar donde se programó Mezclón (no es Windows): probalo en tu PC antes de publicarlo.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6B0C3E5A-4D2F-4F55-9B0E-3A6A7C1D0E21}
AppName=Mezclón
AppVersion={#AppVersion}
AppPublisher=Nzzo
AppPublisherURL=https://github.com/Fench-bot/mezclon
DefaultDirName={autopf}\Mezclon
DefaultGroupName=Mezclón
UninstallDisplayIcon={app}\Mezclon.exe
SetupIconFile=..\assets\mezclon.ico
OutputDir=..\dist
OutputBaseFilename=Mezclon-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern
LicenseFile=..\LICENSE
MinVersion=10.0.17763
DisableProgramGroupPage=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Mezclon\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Mezclón"; Filename: "{app}\Mezclon.exe"
Name: "{autodesktop}\Mezclón"; Filename: "{app}\Mezclon.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Mezclon.exe"; Description: "{cm:LaunchProgram,Mezclón}"; Flags: nowait postinstall skipifsilent

; Al desinstalar NO se borra la carpeta de datos (.mezclon: biblioteca, configuración, Paquete IA), para no perder nada.
