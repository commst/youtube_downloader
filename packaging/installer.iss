; Inno Setup. 관리자 권한 없이 내 계정에만 설치한다.
[Setup]
AppId={{6B7E0C51-6C0B-4C0E-9B0B-5B1E4F0B7A21}
AppName=Youtube Downloader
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
; 0.3.3까지 쓰던 이름의 바로가기를 지운다. 새 이름으로 다시 만든다.
Type: files; Name: "{autoprograms}\유튜브 다운로더.lnk"
Type: files; Name: "{autodesktop}\유튜브 다운로더.lnk"; Tasks: desktopicon

[Files]
Source: "..\dist\YoutubeDownloader\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Youtube Downloader"; Filename: "{app}\YoutubeDownloader.exe"
Name: "{autodesktop}\Youtube Downloader"; Filename: "{app}\YoutubeDownloader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\YoutubeDownloader.exe"; Description: "{cm:LaunchProgram,Youtube Downloader}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /T /IM YoutubeDownloader.exe"; Flags: runhidden; RunOnceId: "Stop"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\YoutubeDownloader"
