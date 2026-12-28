; Inno Setup. 관리자 권한 없이 내 계정에만 설치한다.
[Setup]
AppId={{6B7E0C51-6C0B-4C0E-9B0B-5B1E4F0B7A21}
AppName=유튜브 다운로더
AppVersion={#Version}
AppPublisher=commst
AppPublisherURL=https://github.com/commst/youtube_downloader
DefaultDirName={localappdata}\Programs\YoutubeDownloader
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=YoutubeDownloader-windows-setup
SetupIconFile=..\build\icon.ico
; 새로 설치한 뒤 바탕 화면에 옛 아이콘이 남지 않게 한다.
ChangesAssociations=yes
UninstallDisplayIcon={app}\YoutubeDownloader.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\YoutubeDownloader\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\유튜브 다운로더"; Filename: "{app}\YoutubeDownloader.exe"
Name: "{autodesktop}\유튜브 다운로더"; Filename: "{app}\YoutubeDownloader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\YoutubeDownloader.exe"; Description: "{cm:LaunchProgram,유튜브 다운로더}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /T /IM YoutubeDownloader.exe"; Flags: runhidden; RunOnceId: "Stop"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\YoutubeDownloader"
