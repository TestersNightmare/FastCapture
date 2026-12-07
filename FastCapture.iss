; Both manual installation and mandatory updates use the exact same complete onedir package.
#define AppVersion Trim(FileRead(FileOpen(SourcePath + "\VERSION")))
[Setup]
AppId={{9D9CC9A9-843D-45B2-968C-44B5D08012D3}
AppName=FastCapture
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName=FastCapture
AppPublisher=FastCapture
AppPublisherURL=https://github.com/TestersNightmare/FastCapture
DefaultDirName={localappdata}\Programs\FastCapture
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputDir=release
OutputBaseFilename=FastCapture-Setup-x64
SetupIconFile=icon\logo-256.ico
UninstallDisplayIcon={app}\FastCapture.exe
Compression=lzma2/fast
SolidCompression=yes
SetupMutex=FastCaptureSetup-9D9CC9A9-843D-45B2-968C-44B5D08012D3
Uninstallable=not IsPortableUpdate
CloseApplications=no
RestartApplications=no
[Files]
Source: "build\package\FastCapture\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userprograms}\FastCapture"; Filename: "{app}\FastCapture.exe"; Check: not IsPortableUpdate
[Run]
Filename: "{app}\FastCapture.exe"; Description: "FastCapture"; Flags: nowait postinstall skipifsilent
Filename: "{app}\FastCapture.exe"; Flags: nowait; Check: IsAppUpdate
[Code]
function OpenProcess(Access: LongWord; Inherit: Boolean; Pid: LongWord): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Handle: THandle; Timeout: LongWord): LongWord;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function IsPortableUpdate(): Boolean;
begin
  Result := ExpandConstant('{param:FCPORTABLE|}') = '1';
end;

function IsAppUpdate(): Boolean;
begin
  Result := ExpandConstant('{param:FCUPDATE|}') = '1';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Parent: THandle;
begin
  Result := '';
  if IsAppUpdate() then begin
    Parent := OpenProcess($00100000, False, StrToIntDef(ExpandConstant('{param:FCPID|0}'),0));
    if Parent <> 0 then begin
      if WaitForSingleObject(Parent, 30000) <> 0 then
        Result := 'FastCapture is still running. Close it and retry.';
      CloseHandle(Parent);
    end;
  end;
end;
