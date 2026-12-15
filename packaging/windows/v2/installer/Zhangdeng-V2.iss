#ifndef PayloadDir
  #error "PayloadDir is required"
#endif
#ifndef PayloadId
  #error "PayloadId is required"
#endif
#ifndef OutputPath
  #error "OutputPath is required"
#endif
#ifndef MaxRelativeLength
  #error "MaxRelativeLength is required"
#endif

[Setup]
#ifdef IsolationProbe
AppId={{2F2E6336-3994-4F7C-A62C-599CD42B53D1}
CreateUninstallRegKey=no
UsePreviousAppDir=no
#else
AppId={{6E5838D0-9C91-4BE5-AC07-2341F87A5D20}
UsePreviousAppDir=yes
#endif
AppName=掌灯 V2（工程诊断）
AppVersion=工程诊断候选
AppPublisher=掌灯
VersionInfoVersion=0.0.0.0
VersionInfoProductVersion=0.0.0.0
VersionInfoDescription=掌灯 V2 工程诊断安装程序
VersionInfoProductName=掌灯 V2
DefaultDirName={localappdata}\Programs\ZhangdengV2-Desktop
DefaultGroupName=掌灯 V2
PrivilegesRequired=lowest
UsePreviousGroup=no
DisableProgramGroupPage=yes
DisableDirPage=no
UninstallFilesDir={app}\uninstall
UninstallLogMode=append
UninstallDisplayName=掌灯 V2（工程诊断）
UninstallDisplayIcon={app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe
CloseApplications=no
RestartApplications=no
WizardImageFile={#WizardImage}
SetupIconFile={#PayloadDir}\payload\src\super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico
OutputDir={#OutputPath}
OutputBaseFilename=Zhangdeng-V2-Setup
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
InfoBeforeFile=before.txt
DisableWelcomePage=no
AllowNoIcons=yes

[Languages]
Name: "zhcn"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; Flags: unchecked

[Files]
Source: "owner.txt"; DestDir: "{app}"; DestName: ".zhangdeng-install-owner"; Flags: onlyifdoesntexist
Source: "{#PayloadDir}\*"; DestDir: "{app}\versions\{#PayloadId}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef InjectFailure
Source: "before.txt"; DestDir: "{app}\versions\{#PayloadId}"; DestName: "probe-failure.txt"; AfterInstall: FailProbe
#endif

#ifndef IsolationProbe
[Icons]
Name: "{userprograms}\掌灯 V2（图形安装）"; Filename: "{app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe"; WorkingDir: "{app}\versions\{#PayloadId}\payload\app"
Name: "{userprograms}\掌灯资料迁移（图形安装）"; Filename: "{app}\versions\{#PayloadId}\payload\migration\MigrationWizard.exe"
Name: "{userdesktop}\掌灯 V2（图形安装）"; Filename: "{app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe"; Tasks: desktopicon; WorkingDir: "{app}\versions\{#PayloadId}\payload\app"

[Run]
Filename: "{app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe"; Description: "启动掌灯 V2"; Flags: nowait postinstall skipifsilent runasoriginaluser

#endif
[Code]
const
  OwnerText = 'ZhangdengV2.Inno.UserInstall.v1';
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E5838D0-9C91-4BE5-AC07-2341F87A5D20}_is1';
  InvalidAttributes = $FFFFFFFF;
  ReparsePoint = $400;

function GetFileAttributesW(const FileName: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function SafeAncestors(Path: String): Boolean;
var P, Parent: String; Attr: LongWord;
begin
  Result := False;
  P := ExpandFileName(Path);
  while P <> '' do begin
    Attr := GetFileAttributesW(P);
    if (Attr <> InvalidAttributes) and ((Attr and ReparsePoint) <> 0) then Exit;
    Parent := ExtractFileDir(P);
    if (Parent = P) or (Parent = '') then Break;
    P := Parent;
  end;
  Result := True;
end;

function SafeTree(const Dir: String): Boolean;
var F: TFindRec; Child: String;
begin
  Result := False;
  if not SafeAncestors(AddBackslash(Dir) + '.zhangdeng-install-owner') then Exit;
  if not DirExists(Dir) then begin Result := True; Exit; end;
  if FindFirst(AddBackslash(Dir) + '*', F) then begin
    try
      repeat
        if (F.Name <> '.') and (F.Name <> '..') then begin
          if (F.Attributes and ReparsePoint) <> 0 then Exit;
          Child := AddBackslash(Dir) + F.Name;
          if ((F.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and not SafeTree(Child) then Exit;
        end;
      until not FindNext(F);
    finally
      FindClose(F);
    end;
  end else Exit;
  Result := True;
end;

function IsOwned(const Dir: String): Boolean;
var S: AnsiString;
begin
  Result := False;
  if not SafeAncestors(AddBackslash(Dir) + '.zhangdeng-install-owner') then Exit;
  if LoadStringFromFile(AddBackslash(Dir) + '.zhangdeng-install-owner', S) then
    Result := String(S) = OwnerText;
end;

function DirectoryEmpty(const Dir: String): Boolean;
var F: TFindRec;
begin
  Result := False;
  if FindFirst(AddBackslash(Dir) + '*', F) then begin
    Result := True;
    try
      repeat
        if (F.Name <> '.') and (F.Name <> '..') then begin Result := False; Exit; end;
      until not FindNext(F);
    finally FindClose(F); end;
  end;
end;

function LegacyRecognized(const Dir: String): Boolean;
begin
  Result := (CompareText(Dir, ExpandConstant('{localappdata}\Programs\ZhangdengV2')) = 0)
    and SafeAncestors(AddBackslash(Dir) + 'app\ZhangdengV2.exe')
    and SafeAncestors(AddBackslash(Dir) + 'migration\MigrationWizard.exe')
    and SafeAncestors(AddBackslash(Dir) + 'src\super_brain\storage.py')
    and FileExists(AddBackslash(Dir) + 'app\ZhangdengV2.exe')
    and FileExists(AddBackslash(Dir) + 'migration\MigrationWizard.exe')
    and FileExists(AddBackslash(Dir) + 'src\super_brain\storage.py')
    and FileExists(AddBackslash(Dir) + 'Uninstall-V2.ps1')
    and not DirExists(AddBackslash(Dir) + 'versions')
    and not DirExists(AddBackslash(Dir) + 'uninstall')
    and not FileExists(AddBackslash(Dir) + '.zhangdeng-install-owner');
end;

function ProductStopped: Boolean;
var Locator, Service, Processes: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\cimv2');
    Processes := Service.ExecQuery('SELECT Name FROM Win32_Process WHERE Name = "ZhangdengV2.exe" OR Name = "MigrationWizard.exe"');
    Result := Processes.Count = 0;
  except
    Log('Cannot verify product process state.');
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var D, Registered, Target, DataDir: String;
begin
  Result := '';
  D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  DataDir := RemoveBackslashUnlessRoot(ExpandConstant('{localappdata}\ZhangdengV2'));
  Target := AddBackslash(D) + 'versions\{#PayloadId}';
#ifdef IsolationProbe
  if (CompareText(D, '{#ProbeRoot}') <> 0) or not FileExists('{#ProbeMarker}') then begin
    Result := '隔离测试目录身份不匹配。'; Exit;
  end;
#endif
  if not ProductStopped then begin
    Result := '无法确认掌灯和迁移向导已关闭。请正常退出后重试。'; Exit;
  end;
  if (D = ExtractFileDrive(D) + '\') or (Pos('\\', D) = 1)
    or (CompareText(D, DataDir) = 0)
    or (Pos(Lowercase(AddBackslash(DataDir)), Lowercase(AddBackslash(D))) = 1)
    or (CompareText(D, ExpandConstant('{win}')) = 0)
    or (CompareText(D, ExpandConstant('{userprofile}')) = 0)
    or (Length(D) + 1 + Length('versions\{#PayloadId}\') + {#MaxRelativeLength} >= 240) then begin
    Result := '请选择独立、可写且路径长度合适的本地程序目录。'; Exit;
  end;
  if not SafeAncestors(Target) then begin
    Result := '安装路径包含链接或系统映射，已停止安装。'; Exit;
  end;
  if RegQueryStringValue(HKCU, UninstallKey, 'InstallLocation', Registered) then
    if CompareText(RemoveBackslashUnlessRoot(Registered), D) <> 0 then begin
      Result := '已有图形安装版位于其他目录。请使用原安装目录升级。'; Exit;
    end;
  if DirExists(D) and not DirectoryEmpty(D) then begin
    if LegacyRecognized(D) then begin
      Result := '检测到旧版脚本安装。其卸载脚本会移除整个旧目录；请选择另一个空目录安装图形版。旧版及个人资料将保留。'; Exit;
    end;
    if not IsOwned(D) then begin
      Result := '此目录含有无法确认归属的文件。请选择空目录或已有掌灯安装目录。'; Exit;
    end;
    if IsOwned(D) and (not SafeTree(AddBackslash(D) + 'versions') or not SafeTree(AddBackslash(D) + 'uninstall')) then begin
      Result := '已有版本目录含链接或无法核验，已停止升级。'; Exit;
    end;
  end;
  if DirExists(Target) or FileExists(Target) then begin
    Result := '此诊断载荷已存在。为避免覆盖，请使用已安装版本或先通过其卸载程序卸载。'; Exit;
  end;
  if not IsOwned(D) then begin
    if FileExists(ExpandConstant('{userprograms}\掌灯 V2（图形安装）.lnk'))
      or FileExists(ExpandConstant('{userprograms}\掌灯资料迁移（图形安装）.lnk'))
      or FileExists(ExpandConstant('{userdesktop}\掌灯 V2（图形安装）.lnk')) then begin
      Result := '发现同名快捷方式且无法确认归属。请先核对现有快捷方式。'; Exit;
    end;
  end;
end;

#ifdef InjectFailure
procedure FailProbe;
begin
  RaiseException('Synthetic installation failure');
end;
#endif

function ConfirmUninstallText: Boolean;
var Form: TSetupForm; Prompt: TNewStaticText; Edit: TNewEdit;
    AcceptButton, CancelButton: TNewButton;
begin
  Result := False;
  Form := CreateCustomForm(410, 130, True, True);
  try
    Form.Caption := '确认卸载掌灯';


    Form.Position := poScreenCenter;
    Prompt := TNewStaticText.Create(Form);
    Prompt.Parent := Form;
    Prompt.Left := ScaleX(16);
    Prompt.Top := ScaleY(14);
    Prompt.Caption := '仅移除本安装器登记的程序文件。请输入“确认卸载掌灯”。';
    Edit := TNewEdit.Create(Form);
    Edit.Parent := Form;
    Edit.Left := ScaleX(16);
    Edit.Top := ScaleY(43);
    Edit.Width := ScaleX(375);
    AcceptButton := TNewButton.Create(Form);
    AcceptButton.Parent := Form;
    AcceptButton.Caption := '确认';
    AcceptButton.Left := ScaleX(223);
    AcceptButton.Top := ScaleY(83);
    AcceptButton.Width := ScaleX(80);
    AcceptButton.ModalResult := mrOk;
    CancelButton := TNewButton.Create(Form);
    CancelButton.Parent := Form;
    CancelButton.Caption := '取消';
    CancelButton.Left := ScaleX(311);
    CancelButton.Top := ScaleY(83);
    CancelButton.Width := ScaleX(80);
    CancelButton.ModalResult := mrCancel;
    Result := (Form.ShowModal = mrOk) and (Edit.Text = '确认卸载掌灯');
  finally
    Form.Free;
  end;
end;

function InitializeUninstall: Boolean;
var D: String;
begin
  Result := False;
  D := ExpandConstant('{app}');
  if not IsOwned(D) or not SafeTree(AddBackslash(D) + 'versions')
    or not SafeTree(AddBackslash(D) + 'uninstall') then begin
    MsgBox('安装目录身份或路径无法安全确认，已停止卸载。', mbError, MB_OK); Exit;
  end;
  if not ProductStopped then begin
    MsgBox('请先正常关闭掌灯和迁移向导，再卸载。', mbError, MB_OK); Exit;
  end;
#ifdef IsolationProbe
  if (CompareText(RemoveBackslashUnlessRoot(D), '{#ProbeRoot}') <> 0) or not FileExists('{#ProbeMarker}') then Exit;
  if UninstallSilent then begin Result := True; Exit; end;
#else
  if UninstallSilent then Exit;
#endif
  Result := ConfirmUninstallText;
end;