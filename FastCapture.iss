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
[Registry]
; A per-user Explorer verb applies to image files and other files. Remove only our own key.
Root: HKCU; Subkey: "Software\Classes\*\shell\FastCapture.SaveToClipboard"; ValueType: string; ValueName: ""; ValueData: "保存到剪贴板"; Flags: uninsdeletekey; Check: not IsPortableUpdate
Root: HKCU; Subkey: "Software\Classes\*\shell\FastCapture.SaveToClipboard"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\FastCapture.exe,0"; Check: not IsPortableUpdate
Root: HKCU; Subkey: "Software\Classes\*\shell\FastCapture.SaveToClipboard"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Document"; Check: not IsPortableUpdate
Root: HKCU; Subkey: "Software\Classes\*\shell\FastCapture.SaveToClipboard\command"; ValueType: string; ValueName: ""; ValueData: """{app}\FastCapture.exe"" --clipboard-add ""%1"""; Check: not IsPortableUpdate
; Keep an existing FastCapture startup preference pointed at the newly installed copy.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "FastCapture"; ValueData: "{code:StartupCommand}"; Check: HasFastCaptureStartup
; Register image handlers during installation, without changing the user's default apps.
#include "build\file-associations.iss"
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
function GetCurrentProcessId(): LongWord;
  external 'GetCurrentProcessId@kernel32.dll stdcall';
function ProcessIdToSessionId(Pid: LongWord; var Session: LongWord): Boolean;
  external 'ProcessIdToSessionId@kernel32.dll stdcall';
procedure ShellChangeNotify(EventId: LongInt; Flags: LongWord; Item1, Item2: THandle);
  external 'SHChangeNotify@shell32.dll stdcall';

function StartupCommand(Param: String): String;
begin
  Result := ExpandConstant('{app}\FastCapture.exe');
  if Pos(' ', Result) > 0 then Result := '"' + Result + '"';
end;

function HasFastCaptureStartup(): Boolean;
var
  Value: String;
begin
  Result := (ExpandConstant('{param:FCPORTABLE|}') <> '1') and
    RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'FastCapture', Value);
  if Result then Result := Pos('fastcapture.exe', Lowercase(Value)) > 0;
end;

function FastCaptureRunning(): Boolean;
var
  Locator, Service, Processes: Variant;
  Session: LongWord;
begin
  if not ProcessIdToSessionId(GetCurrentProcessId(), Session) then
    RaiseException('Cannot determine the current Windows session.');
  Locator := CreateOleObject('WbemScripting.SWbemLocator');
  Service := Locator.ConnectServer('.', 'root\cimv2');
  Processes := Service.ExecQuery(
    'SELECT ProcessId FROM Win32_Process WHERE Name="FastCapture.exe" AND SessionId=' + IntToStr(Session));
  Result := Processes.Count > 0;
end;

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
  if Result <> '' then exit;
  { A resident instance from any installation can receive requests from the new executable.
    Ask the user to close it before copying files so the new code actually starts. }
  try
    while FastCaptureRunning() do begin
      if WizardSilent then begin
        Result := 'Close FastCapture before installing.';
        exit;
      end;
      if MsgBox('请先保存工作并从托盘退出所有 FastCapture 实例，然后选择重试。' + #13#10 +
        '安装后重新启动以启用剪贴板功能。', mbConfirmation, MB_RETRYCANCEL) <> IDRETRY then begin
        Result := 'FastCapture is still running.';
        exit;
      end;
    end;
  except
    Result := 'Cannot check for running FastCapture instances: ' + GetExceptionMessage;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not IsPortableUpdate() then
    ShellChangeNotify($08000000, 0, 0, 0);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Value: String;
begin
  if CurUninstallStep = usUninstall then begin
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'FastCapture', Value)
      and (CompareText(Value, StartupCommand('')) = 0) then
      RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'FastCapture');
  end;
  if CurUninstallStep = usPostUninstall then ShellChangeNotify($08000000, 0, 0, 0);
end;
