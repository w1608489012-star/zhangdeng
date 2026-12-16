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
AppId={{6E5838D0-9C91-4BE5-AC07-2341F87A5D20}
UsePreviousAppDir=yes
AppName=掌灯 V2
AppVersion=工程诊断候选
AppPublisher=掌灯
VersionInfoVersion=0.0.0.0
VersionInfoProductVersion=0.0.0.0
VersionInfoDescription=掌灯 V2 工程诊断安装程序
VersionInfoProductName=掌灯 V2
SetupMutex=Local\ZhangdengV2InstallerUninstaller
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
WizardSmallImageFile={#WizardSmallImage}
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
Source: "owner.txt"; DestDir: "{app}"; DestName: ".zhangdeng-install-owner"; Flags: onlyifdoesntexist; BeforeInstall: PreflightInstallWrite; AfterInstall: MarkInstallOwnerCreated
Source: "{#PayloadDir}\*"; DestDir: "{app}\versions\{#PayloadId}"; Flags: ignoreversion recursesubdirs createallsubdirs; BeforeInstall: PreflightInstallFile

[Icons]
Name: "{userprograms}\掌灯 V2（图形安装）"; Filename: "{app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe"; WorkingDir: "{app}\versions\{#PayloadId}\payload\app"; BeforeInstall: PreflightInstallPublication
Name: "{userprograms}\掌灯资料迁移（图形安装）"; Filename: "{app}\versions\{#PayloadId}\payload\migration\MigrationWizard.exe"; WorkingDir: "{app}\versions\{#PayloadId}\payload\migration"; BeforeInstall: PreflightInstallPublication
Name: "{userdesktop}\掌灯 V2（图形安装）"; Filename: "{app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe"; Tasks: desktopicon; WorkingDir: "{app}\versions\{#PayloadId}\payload\app"; BeforeInstall: PreflightInstallPublication

[Run]
Filename: "{app}\versions\{#PayloadId}\payload\app\ZhangdengV2.exe"; Description: "启动掌灯 V2"; WorkingDir: "{app}\versions\{#PayloadId}\payload\app"; Flags: nowait postinstall skipifsilent runasoriginaluser
[Code]
const
  OwnerText = 'ZhangdengV2.Inno.UserInstall.v1';
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E5838D0-9C91-4BE5-AC07-2341F87A5D20}_is1';
  InvalidAttributes = $FFFFFFFF;
  FileAttributeDirectory = $10;
  ReparsePoint = $400;
  ErrorFileNotFound = 2;
  ErrorPathNotFound = 3;
  ErrorNoMoreFiles = 18;
  ErrorAlreadyExists = 183;
  DriveTypeFixed = 3;
  ShareRead = $1;
  ShareWrite = $2;
  ShareDelete = $4;
  OpenExisting = 3;
  FileFlagBackupSemantics = $02000000;
  FileFlagOpenReparsePoint = $00200000;
  ToolhelpSnapProcess = $2;
  ProcessQueryLimitedInformation = $1000;
  MaxProcessImageChars = 32768;
  ExpectedProcessEntry32WSize = 556;
  InstallerUninstallerMutexName = 'Local\ZhangdengV2InstallerUninstaller';

type
  TByHandleFileInformation = record
    dwFileAttributes: LongWord;
    ftCreationTimeLow: LongWord;
    ftCreationTimeHigh: LongWord;
    ftLastAccessTimeLow: LongWord;
    ftLastAccessTimeHigh: LongWord;
    ftLastWriteTimeLow: LongWord;
    ftLastWriteTimeHigh: LongWord;
    dwVolumeSerialNumber: LongWord;
    nFileSizeHigh: LongWord;
    nFileSizeLow: LongWord;
    nNumberOfLinks: LongWord;
    nFileIndexHigh: LongWord;
    nFileIndexLow: LongWord;
  end;
  TProcessEntry32W = record
    dwSize: LongWord;
    cntUsage: LongWord;
    th32ProcessID: LongWord;
    th32DefaultHeapID: THandle;
    th32ModuleID: LongWord;
    cntThreads: LongWord;
    th32ParentProcessID: LongWord;
    pcPriClassBase: LongInt;
    dwFlags: LongWord;
    szExeFile: array[0..259] of Char;
  end;

var
  CapturedInstallRootIdentity: String;
  InstallRootIdentityCaptured: Boolean;
  CapturedTargetDirectoryIdentity: String;
  TargetDirectoryIdentityCaptured: Boolean;
  InstallInProgress: Boolean;
  ExistingInstallAccepted: Boolean;
  OwnerMarkerCreatedThisTransaction: Boolean;
  FormalRegistrationComplete: Boolean;
  PublicationPreflightComplete: Boolean;
  LastVerifiedDestinationDirectory: String;
  LastVerifiedDestinationIdentity: String;
  CapturedVersionsDirectoryIdentity: String;
  VersionsDirectoryIdentityCaptured: Boolean;
  UninstallMutexHandle: THandle;
  UninstallMutexReleaseAttempted: Boolean;
  UninstallMutexCloseAttempted: Boolean;

function GetFileAttributesW(const FileName: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';
function GetLastError: LongWord;
  external 'GetLastError@kernel32.dll stdcall';
function GetDriveTypeW(const lpRootPathName: String): LongWord;
  external 'GetDriveTypeW@kernel32.dll stdcall';
procedure SetLastError(dwErrCode: LongWord);
  external 'SetLastError@kernel32.dll stdcall';
function CreateFileW(const FileName: String; DesiredAccess, ShareMode: LongWord;
    SecurityAttributes: THandle; CreationDisposition, FlagsAndAttributes: LongWord;
    TemplateFile: THandle): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function GetFileInformationByHandle(hFile: THandle;
    var lpFileInformation: TByHandleFileInformation): LongBool;
  external 'GetFileInformationByHandle@kernel32.dll stdcall';
function CloseHandle(hObject: THandle): LongBool;
  external 'CloseHandle@kernel32.dll stdcall';
function CreateToolhelp32Snapshot(dwFlags, th32ProcessID: LongWord): THandle;
  external 'CreateToolhelp32Snapshot@kernel32.dll stdcall';
function Process32FirstW(hSnapshot: THandle; var lppe: TProcessEntry32W): LongBool;
  external 'Process32FirstW@kernel32.dll stdcall';
function Process32NextW(hSnapshot: THandle; var lppe: TProcessEntry32W): LongBool;
  external 'Process32NextW@kernel32.dll stdcall';
function OpenProcess(dwDesiredAccess: LongWord; bInheritHandle: LongBool;
    dwProcessId: LongWord): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function QueryFullProcessImageNameW(hProcess: THandle; dwFlags: LongWord;
    lpExeName: String; var lpdwSize: LongWord): LongBool;
  external 'QueryFullProcessImageNameW@kernel32.dll stdcall';
function CreateMutexW(SecurityAttributes: THandle; InitialOwner: LongBool;
    const Name: String): THandle;
  external 'CreateMutexW@kernel32.dll stdcall';
function ReleaseMutex(hMutex: THandle): LongBool;
  external 'ReleaseMutex@kernel32.dll stdcall';

function DirectoryIdentity(const Dir: String; var Identity: String): Boolean;
var H: THandle; Info: TByHandleFileInformation; Ok: Boolean;
begin
  Result := False;
  Identity := '';
  H := CreateFileW(Dir, 0, ShareRead or ShareWrite or ShareDelete, 0,
    OpenExisting, FileFlagBackupSemantics or FileFlagOpenReparsePoint, 0);
  if H = THandle(-1) then Exit;
  Ok := False;
  try
    if not GetFileInformationByHandle(H, Info) then Exit;
    if ((Info.dwFileAttributes and FileAttributeDirectory) = 0)
      or ((Info.dwFileAttributes and ReparsePoint) <> 0) then Exit;
    Identity := IntToStr(Info.dwVolumeSerialNumber) + ':'
      + IntToStr(Info.nFileIndexHigh) + ':' + IntToStr(Info.nFileIndexLow);
    Ok := Identity <> '';
  finally
    if not CloseHandle(H) then Ok := False;
  end;
  Result := Ok;
end;

function ValidAbsoluteDirectoryPath(const Path: String): Boolean;
begin
  Result := (Length(Path) >= 3)
    and ((Path[1] >= 'A') and (Path[1] <= 'Z') or (Path[1] >= 'a') and (Path[1] <= 'z'))
    and (Path[2] = ':') and (Path[3] = '\')
    and (Copy(Path, 1, 2) <> '\\');
end;

function ValidRelativeTail(const Tail: String): Boolean; forward;

function InspectDirectoryPath(const Path: String; Identities: TStringList;
    var Exists: Boolean; var FinalIdentity, NearestIdentity, MissingSuffix: String): Boolean;
var P, Current, Remaining, Segment, Id: String; Sep, Attr, ErrorCode: LongWord;
begin
  Result := False;
  Exists := False;
  FinalIdentity := '';
  NearestIdentity := '';
  MissingSuffix := '';
  Identities.Clear;
  if not ValidAbsoluteDirectoryPath(Path) then Exit;
  P := RemoveBackslashUnlessRoot(ExpandFileName(Path));
  if not ValidAbsoluteDirectoryPath(P) or (Length(P) >= 240) then Exit;
  Current := Copy(P, 1, 3);
  if not DirectoryIdentity(Current, Id) then Exit;
  Identities.Add(Id);
  NearestIdentity := Id;
  Remaining := Copy(P, 4, Length(P));
  while Remaining <> '' do begin
    Sep := Pos('\', Remaining);
    if Sep = 0 then begin Segment := Remaining; Remaining := ''; end
    else begin Segment := Copy(Remaining, 1, Sep - 1); Remaining := Copy(Remaining, Sep + 1, Length(Remaining)); end;
    if Segment <> '' then begin
      if (Segment[Length(Segment)] = '.') or (Segment[Length(Segment)] = ' ')
        or (Pos(':', Segment) > 0) then Exit;
      Current := AddBackslash(Current) + Segment;
      Attr := GetFileAttributesW(Current);
      if Attr = InvalidAttributes then begin
        ErrorCode := GetLastError;
        if (ErrorCode <> ErrorFileNotFound) and (ErrorCode <> ErrorPathNotFound) then Exit;
        Exists := False;
        MissingSuffix := Segment;
        if Remaining <> '' then MissingSuffix := MissingSuffix + '\' + Remaining;
        if not ValidRelativeTail(MissingSuffix) then Exit;
        Result := True;
        Exit;
      end;
      if ((Attr and FileAttributeDirectory) = 0) or ((Attr and ReparsePoint) <> 0) then Exit;
      if not DirectoryIdentity(Current, Id) then Exit;
      Identities.Add(Id);
      NearestIdentity := Id;
    end;
  end;
  Exists := True;
  FinalIdentity := NearestIdentity;
  Result := FinalIdentity <> '';
end;

function SafeDirectoryPath(const Dir: String): Boolean;
var Identities: TStringList; Exists: Boolean; FinalIdentity, NearestIdentity, MissingSuffix: String;
begin
  Identities := TStringList.Create;
  try
    Result := InspectDirectoryPath(Dir, Identities, Exists, FinalIdentity, NearestIdentity, MissingSuffix);
  finally
    Identities.Free;
  end;
end;

function ValidRelativeTail(const Tail: String): Boolean;
var Remaining, Segment: String; Sep: Integer;
begin
  Result := False;
  Remaining := Tail;
  while Remaining <> '' do begin
    Sep := Pos('\', Remaining);
    if Sep = 0 then begin Segment := Remaining; Remaining := ''; end
    else begin Segment := Copy(Remaining, 1, Sep - 1); Remaining := Copy(Remaining, Sep + 1, Length(Remaining)); end;
    if Segment <> '' then begin
      if (Segment = '.') or (Segment = '..') or (Segment[Length(Segment)] = '.')
        or (Segment[Length(Segment)] = ' ') or (Pos(':', Segment) > 0) then Exit;
    end;
  end;
  Result := True;
end;

function SafeAncestors(const Path: String): Boolean;
begin
  Result := SafeDirectoryPath(Path);
end;

function IsIdentityInList(const Identity: String; Identities: TStringList): Boolean;
var I: Integer;
begin
  Result := False;
  if Identity = '' then Exit;
  for I := 0 to Identities.Count - 1 do
    if Identities[I] = Identity then begin Result := True; Exit; end;
end;

function IsSuffixWithin(const Child, Parent: String): Boolean;
var C, P: String;
begin
  C := RemoveBackslashUnlessRoot(Child);
  P := RemoveBackslashUnlessRoot(Parent);
  if CompareText(C, P) = 0 then begin Result := True; Exit; end;
  P := AddBackslash(P);
  Result := (Length(C) >= Length(P)) and (CompareText(Copy(C, 1, Length(P)), P) = 0);
end;

function IsPathWithinVerified(const Child, Parent: String; var Verified: Boolean): Boolean;
var ChildIds, ParentIds: TStringList; ChildExists, ParentExists: Boolean;
    ChildFinal, ParentFinal, ChildNearest, ParentNearest, ChildMissing, ParentMissing: String;
begin
  Result := False;
  Verified := False;
  ChildIds := TStringList.Create;
  ParentIds := TStringList.Create;
  try
    if not InspectDirectoryPath(Child, ChildIds, ChildExists, ChildFinal, ChildNearest, ChildMissing) then Exit;
    if not InspectDirectoryPath(Parent, ParentIds, ParentExists, ParentFinal, ParentNearest, ParentMissing) then Exit;
    Verified := True;
    if ParentExists and IsIdentityInList(ParentFinal, ChildIds) then begin Result := True; Exit; end;
    if (not ChildExists) and (not ParentExists) and (ChildNearest = ParentNearest)
      and IsSuffixWithin(ChildMissing, ParentMissing) then Result := True;
  finally
    ChildIds.Free;
    ParentIds.Free;
  end;
end;

function PathsOverlapVerified(const A, B: String; var Verified: Boolean): Boolean;
var FirstVerified, SecondVerified: Boolean;
begin
  Result := IsPathWithinVerified(A, B, FirstVerified);
  if not FirstVerified then begin Verified := False; Exit; end;
  if Result then begin Verified := True; Exit; end;
  Result := IsPathWithinVerified(B, A, SecondVerified);
  Verified := SecondVerified;
end;

function SameDirectoryVerified(const A, B: String; var Verified: Boolean): Boolean;
var IdsA, IdsB: TStringList; ExistsA, ExistsB: Boolean;
    FinalA, FinalB, NearestA, NearestB, MissingA, MissingB: String;
begin
  Result := False;
  Verified := False;
  IdsA := TStringList.Create;
  IdsB := TStringList.Create;
  try
    if not InspectDirectoryPath(A, IdsA, ExistsA, FinalA, NearestA, MissingA) then Exit;
    if not InspectDirectoryPath(B, IdsB, ExistsB, FinalB, NearestB, MissingB) then Exit;
    Verified := True;
    if ExistsA and ExistsB then Result := FinalA = FinalB
    else Result := CompareText(RemoveBackslashUnlessRoot(ExpandFileName(A)),
      RemoveBackslashUnlessRoot(ExpandFileName(B))) = 0;
  finally
    IdsA.Free;
    IdsB.Free;
  end;
end;

function SafeFileIfExists(const FileName: String): Boolean;
var Attr, ErrorCode: LongWord;
begin
  Result := False;
  if not SafeDirectoryPath(ExtractFileDir(FileName)) then Exit;
  Attr := GetFileAttributesW(FileName);
  if Attr = InvalidAttributes then begin
    ErrorCode := GetLastError;
    Result := (ErrorCode = ErrorFileNotFound) or (ErrorCode = ErrorPathNotFound);
    Exit;
  end;
  Result := ((Attr and ReparsePoint) = 0) and ((Attr and FileAttributeDirectory) = 0);
end;

function SafeTree(const Dir: String): Boolean;
var F: TFindRec; Child: String;
begin
  Result := False;
  if not SafeDirectoryPath(Dir) then Exit;
  if not DirExists(Dir) then begin Result := True; Exit; end;
  if FindFirst(AddBackslash(Dir) + '*', F) then begin
    try
      repeat
        if (F.Name <> '.') and (F.Name <> '..') then begin
          if (F.Attributes and ReparsePoint) <> 0 then Exit;
          Child := AddBackslash(Dir) + F.Name;
          if ((F.Attributes and FileAttributeDirectory) <> 0) and not SafeTree(Child) then Exit;
        end;
      until not FindNext(F);
    finally
      FindClose(F);
    end;
  end else Exit;
  Result := True;
end;

function IsOwned(const Dir: String): Boolean;
var S: AnsiString; Marker: String;
begin
  Result := False;
  Marker := AddBackslash(Dir) + '.zhangdeng-install-owner';
  if not SafeDirectoryPath(Dir) or not SafeFileIfExists(Marker) then Exit;
  if LoadStringFromFile(Marker, S) then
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
var AppExe, MigrationExe, StorageFile, UninstallScript: String;
begin
  AppExe := AddBackslash(Dir) + 'app\ZhangdengV2.exe';
  MigrationExe := AddBackslash(Dir) + 'migration\MigrationWizard.exe';
  StorageFile := AddBackslash(Dir) + 'src\super_brain\storage.py';
  UninstallScript := AddBackslash(Dir) + 'Uninstall-V2.ps1';
  Result := SafeDirectoryPath(Dir)
    and SafeFileIfExists(AppExe)
    and SafeFileIfExists(MigrationExe)
    and SafeFileIfExists(StorageFile)
    and SafeFileIfExists(UninstallScript)
    and FileExists(AppExe)
    and FileExists(MigrationExe)
    and FileExists(StorageFile)
    and FileExists(UninstallScript)
    and not DirExists(AddBackslash(Dir) + 'versions')
    and not DirExists(AddBackslash(Dir) + 'uninstall')
    and not FileExists(AddBackslash(Dir) + '.zhangdeng-install-owner');
end;

function ProcessName(const Entry: TProcessEntry32W): String;
var I: Integer;
begin
  Result := '';
  for I := 0 to 259 do begin
    if Entry.szExeFile[I] = #0 then Exit;
    Result := Result + Entry.szExeFile[I];
  end;
end;

function PathHasLegacyInstallAncestor(const Path: String): Boolean;
var Current, Parent: String;
begin
  Result := False;
  Current := RemoveBackslashUnlessRoot(ExpandFileName(Path));
  while Current <> '' do begin
    if LegacyRecognized(Current) then begin Result := True; Exit; end;
    Parent := ExtractFileDir(Current);
    if (Parent = '') or (CompareText(Parent, Current) = 0) then Break;
    Current := RemoveBackslashUnlessRoot(Parent);
  end;
end;

function ProcessImageUnderRoot(const ImagePath, Root: String; var Verified: Boolean): Boolean;
var ImageDirectory: String; Same, SameVerified: Boolean;
begin
  Result := False;
  Verified := False;
  ImageDirectory := ExtractFileDir(ImagePath);
  Same := SameDirectoryVerified(ImageDirectory, Root, SameVerified);
  if not SameVerified then Exit;
  Verified := True;
  if Same then Exit;
  Result := IsPathWithinVerified(ImageDirectory, Root, Verified);
end;

function ProcessBelongsToProduct(const ImagePath, CandidateRoot, LegacyRoot, RegisteredRoot: String;
    var Verified: Boolean): Boolean;
var OneVerified: Boolean;
begin
  Result := False;
  Verified := True;
  if CandidateRoot <> '' then begin
    Result := ProcessImageUnderRoot(ImagePath, CandidateRoot, OneVerified);
    if not OneVerified then begin Verified := False; Exit; end;
    if Result then Exit;
  end;
  if LegacyRoot <> '' then begin
    Result := ProcessImageUnderRoot(ImagePath, LegacyRoot, OneVerified);
    if not OneVerified then begin Verified := False; Exit; end;
    if Result then Exit;
  end;
  if RegisteredRoot <> '' then begin
    Result := ProcessImageUnderRoot(ImagePath, RegisteredRoot, OneVerified);
    if not OneVerified then begin Verified := False; Exit; end;
  end;
end;

function RegisteredInstallRoot(var Registered: String; var HasRegistration: Boolean): Boolean;
begin
  Registered := '';
  HasRegistration := RegKeyExists(HKCU, UninstallKey);
  if not HasRegistration then begin Result := True; Exit; end;
  Result := RegQueryStringValue(HKCU, UninstallKey, 'InstallLocation', Registered)
    and (Registered <> '');
end;

function ProductStopped(const CandidateRoot: String; var Reason: String): Boolean;
var Snapshot: THandle; Entry: TProcessEntry32W; Name, ImagePath, Registered, LegacyRoot: String;
    Buffer: String; BufferSize, ErrorCode: LongWord; ProcessHandle: THandle;
    HasRegistration, Verified, ContinueScan, Ok, FirstFound, NextFound: Boolean;
begin
  Result := False;
  Reason := '无法确认掌灯及资料迁移向导的进程状态。';
  if SizeOf(Entry) <> ExpectedProcessEntry32WSize then begin
    Log('PROCESSENTRY32W x86 ABI size mismatch: actual=' + IntToStr(SizeOf(Entry))
      + ', expected=' + IntToStr(ExpectedProcessEntry32WSize) + '; process state is unknown.');
    Exit;
  end;
  if not RegisteredInstallRoot(Registered, HasRegistration) then begin
    Log('Product registration is present but its InstallLocation is missing.');
    Exit;
  end;
  LegacyRoot := ExpandConstant('{localappdata}\Programs\ZhangdengV2');
  Snapshot := CreateToolhelp32Snapshot(ToolhelpSnapProcess, 0);
  if Snapshot = THandle(-1) then begin Log('CreateToolhelp32Snapshot failed: ' + IntToStr(GetLastError)); Exit; end;
  Ok := True;
  try
    Entry.dwSize := SizeOf(Entry);
    SetLastError(0);
    FirstFound := Process32FirstW(Snapshot, Entry);
    if not FirstFound then begin
      ErrorCode := GetLastError;
      Ok := ErrorCode = ErrorNoMoreFiles;
      if not Ok then Reason := '无法完整读取Windows进程列表，安装或卸载已停止。';
    end;
    if FirstFound and (Entry.dwSize <> SizeOf(Entry)) then begin
      Reason := 'Windows进程条目大小不匹配，已停止安装或卸载。';
      Ok := False;
    end;
    ContinueScan := Ok and FirstFound;
    while ContinueScan do begin
      Name := ProcessName(Entry);
      if (CompareText(Name, 'ZhangdengV2.exe') = 0)
        or (CompareText(Name, 'MigrationWizard.exe') = 0) then begin
        ProcessHandle := OpenProcess(ProcessQueryLimitedInformation, False, Entry.th32ProcessID);
        if ProcessHandle = 0 then begin
          Reason := '发现掌灯或迁移向导同名进程，但无法核实其文件身份。请关闭该程序后重试。';
          Ok := False;
          Break;
        end;
        try
          Buffer := StringOfChar(#0, MaxProcessImageChars);
          BufferSize := MaxProcessImageChars;
          if not QueryFullProcessImageNameW(ProcessHandle, 0, Buffer, BufferSize) then begin
            Reason := '发现掌灯或迁移向导同名进程，但无法核实其路径。请关闭该程序后重试。';
            Ok := False;
          end else if (BufferSize = 0) or (BufferSize >= MaxProcessImageChars)
            or (Buffer[BufferSize + 1] <> #0) then begin
            Reason := '发现掌灯或迁移向导同名进程，但无法核实其路径。请关闭该程序后重试。';
            Ok := False;
          end else begin
            ImagePath := Copy(Buffer, 1, BufferSize);
            if not ProcessBelongsToProduct(ImagePath, CandidateRoot, LegacyRoot, Registered, Verified) then begin
              if not Verified then begin
                Reason := '发现掌灯或迁移向导同名进程，但无法核实其路径身份。请关闭该程序后重试。';
                Ok := False;
              end;
            end else begin
              Reason := '掌灯或资料迁移向导仍在运行，请先正常退出后重试。';
              Ok := False;
            end;
          end;
        finally
          if not CloseHandle(ProcessHandle) then begin
            Reason := '进程身份句柄未能确认关闭，安装或卸载已停止。';
            Ok := False;
          end;
        end;
        if not Ok then Break;
      end;
      Entry.dwSize := SizeOf(Entry);
      SetLastError(0);
      NextFound := Process32NextW(Snapshot, Entry);
      if NextFound then begin
        if Entry.dwSize <> SizeOf(Entry) then begin
          Reason := 'Windows进程条目大小不匹配，已停止安装或卸载。';
          Ok := False;
          ContinueScan := False;
        end;
      end else begin
        ErrorCode := GetLastError;
        ContinueScan := False;
        if ErrorCode <> ErrorNoMoreFiles then begin
          Reason := '无法完整读取Windows进程列表，安装或卸载已停止。';
          Ok := False;
        end;
      end;
    end;
  finally
    if not CloseHandle(Snapshot) then begin
      Reason := 'Windows进程快照句柄未能确认关闭，安装或卸载已停止。';
      Ok := False;
    end;
  end;
  if Ok then begin Reason := ''; Result := True; end;
end;

function ValidateInstallPaths(const D: String; DuringInstall: Boolean;
    var RootIdentity: String; var Reason: String): Boolean;
var DataDir, ProfileDir, LegacyRoot, WinDir, SystemDir, VersionDir, Target, UninstallDir,
    ProgramsDir, DesktopDir, TempDir, Registered: String;
    HasRegistration, Exists: Boolean; Ids: TStringList; FinalId, NearestId, MissingSuffix: String;
    Verified, SameRoot, CheckDesktop: Boolean;
begin
  Result := False;
  Reason := '安装路径或必要的Windows目录身份无法安全确认。';
  RootIdentity := '';
  if GetEnv('USERPROFILE') = '' then begin Reason := '无法读取当前用户目录，已停止安装。'; Exit; end;
  ProfileDir := GetEnv('USERPROFILE');
  DataDir := ExpandConstant('{localappdata}\ZhangdengV2');
  LegacyRoot := ExpandConstant('{localappdata}\Programs\ZhangdengV2');
  WinDir := ExpandConstant('{win}');
  SystemDir := ExpandConstant('{sys}');
  ProgramsDir := ExpandConstant('{userprograms}');
  DesktopDir := ExpandConstant('{userdesktop}');
  TempDir := ExpandConstant('{tmp}');
  VersionDir := AddBackslash(D) + 'versions';
  Target := AddBackslash(VersionDir) + '{#PayloadId}';
  UninstallDir := AddBackslash(D) + 'uninstall';
  if not ValidAbsoluteDirectoryPath(D) or (Length(D) + 1 + Length('versions\{#PayloadId}\')
      + {#MaxRelativeLength} >= 240) then begin
    Reason := '请选择独立、可写且路径长度合适的本地程序目录。'; Exit;
  end;
  if CompareText(D, ExtractFileDrive(D) + '\') = 0 then begin Reason := '不能将驱动器根目录作为安装目录。'; Exit; end;
  if GetDriveTypeW(AddBackslash(ExtractFileDrive(D))) <> DriveTypeFixed then begin
    Reason := '安装目录必须位于可确认的本地固定磁盘。'; Exit;
  end;
  if not SafeDirectoryPath(D) or not SafeDirectoryPath(DataDir) or not SafeDirectoryPath(ProfileDir)
    or not SafeDirectoryPath(LegacyRoot) or not SafeDirectoryPath(WinDir) or not SafeDirectoryPath(SystemDir)
    or not SafeDirectoryPath(VersionDir) or not SafeDirectoryPath(Target) or not SafeDirectoryPath(UninstallDir)
    or not SafeDirectoryPath(ProgramsDir) or not SafeDirectoryPath(TempDir) then Exit;
  CheckDesktop := WizardIsTaskSelected('desktopicon');
  if CheckDesktop and not SafeDirectoryPath(DesktopDir) then Exit;
  Ids := TStringList.Create;
  try
    if not InspectDirectoryPath(D, Ids, Exists, FinalId, NearestId, MissingSuffix) then Exit;
    if Exists then RootIdentity := FinalId;
  finally Ids.Free; end;
  if not PathsOverlapVerified(D, DataDir, Verified) then begin if not Verified then Exit; end
  else begin Reason := '安装目录与掌灯个人资料目录重叠，已停止安装。'; Exit; end;
  if not PathsOverlapVerified(D, LegacyRoot, Verified) then begin if not Verified then Exit; end
  else begin Reason := '安装目录与旧PowerShell版目录重叠。请改选独立目录；旧版和个人资料将保留。'; Exit; end;
  if not PathsOverlapVerified(D, WinDir, Verified) then begin if not Verified then Exit; end
  else begin Reason := '安装目录与Windows系统目录重叠，已停止安装。'; Exit; end;
  if not PathsOverlapVerified(D, SystemDir, Verified) then begin if not Verified then Exit; end
  else begin Reason := '安装目录与Windows系统目录重叠，已停止安装。'; Exit; end;
  if not PathsOverlapVerified(D, ProgramsDir, Verified) then begin if not Verified then Exit; end
  else begin Reason := '安装目录与开始菜单目录重叠，已停止安装。'; Exit; end;
  if not PathsOverlapVerified(D, TempDir, Verified) then begin if not Verified then Exit; end
  else begin Reason := '安装目录与临时目录重叠，已停止安装。'; Exit; end;
  if CheckDesktop then begin
    if not PathsOverlapVerified(D, DesktopDir, Verified) then begin if not Verified then Exit; end
    else begin Reason := '安装目录与桌面快捷方式目录重叠，已停止安装。'; Exit; end;
  end;
  if SameDirectoryVerified(D, ProfileDir, Verified) then begin
    if not Verified then Exit;
    Reason := '不能将整个用户目录作为安装目录。'; Exit;
  end else if not Verified then Exit;
  if not RegisteredInstallRoot(Registered, HasRegistration) then begin
    Reason := '现有安装登记不完整，已停止安装以保护旧版本。'; Exit;
  end;
  if HasRegistration then begin
    SameRoot := SameDirectoryVerified(Registered, D, Verified);
    if not Verified then begin Reason := '已有安装目录身份无法确认。'; Exit; end;
    if not SameRoot then begin Reason := '已有图形安装版位于其他目录。请使用原安装目录升级。'; Exit; end;
    if not IsOwned(D) then begin Reason := '已有安装目录标记与系统登记不匹配。'; Exit; end;
  end else if DuringInstall then begin
    if not InstallInProgress or not OwnerMarkerCreatedThisTransaction
      or (RootIdentity = '') or not IsOwned(D) then begin
      Reason := '当前安装目录未由本次安装事务建立有效归属，已停止安装。'; Exit;
    end;
    if InstallRootIdentityCaptured and (RootIdentity <> CapturedInstallRootIdentity) then begin
      Reason := '当前安装目录对象身份与本次安装前核验不一致，已停止安装。'; Exit;
    end;
  end;
  if PathHasLegacyInstallAncestor(D) then begin
    Reason := '检测到旧PowerShell版安装目录或其子目录。为避免旧卸载程序误删图形版，请改选独立目录。'; Exit;
  end;
  if DirExists(D) and not DirectoryEmpty(D) then begin
    if DuringInstall then begin
      if HasRegistration then begin
        if not IsOwned(D) then begin
          Reason := '当前已登记安装的归属标记无法确认，已停止安装。'; Exit;
        end;
      end else if not OwnerMarkerCreatedThisTransaction or not InstallInProgress
        or not InstallRootIdentityCaptured or (RootIdentity <> CapturedInstallRootIdentity)
        or not IsOwned(D) then begin
        Reason := '当前安装事务无法确认目录内文件的归属，已停止安装。'; Exit;
      end;
    end else begin
      if not HasRegistration or not IsOwned(D) then begin
        Reason := '此目录含有无法确认归属的文件。请选择空目录或已登记的掌灯图形版目录。'; Exit;
      end;
      if not SafeTree(VersionDir) or not SafeTree(UninstallDir) then begin
        Reason := '已有版本或卸载目录含重解析点或无法核验对象，已停止升级。'; Exit;
      end;
    end;
  end;
  if not DuringInstall and (DirExists(Target) or FileExists(Target)) then begin
    Reason := '此诊断载荷已存在。为避免覆盖，请使用已安装版本或先通过其卸载程序卸载。'; Exit;
  end;
  if DuringInstall and FileExists(Target) and not DirExists(Target) then begin
    Reason := '当前载荷目标不是安全目录，已停止安装。'; Exit;
  end;
  if not SafeFileIfExists(AddBackslash(ProgramsDir) + '掌灯 V2（图形安装）.lnk')
    or not SafeFileIfExists(AddBackslash(ProgramsDir) + '掌灯资料迁移（图形安装）.lnk') then begin
    Reason := '开始菜单中的掌灯快捷方式路径含链接或无法核验。'; Exit;
  end;
  if CheckDesktop and not SafeFileIfExists(AddBackslash(DesktopDir) + '掌灯 V2（图形安装）.lnk') then begin
    Reason := '桌面掌灯快捷方式路径含链接或无法核验。'; Exit;
  end;
  if not HasRegistration and not DuringInstall then begin
    if FileExists(AddBackslash(ProgramsDir) + '掌灯 V2（图形安装）.lnk')
      or FileExists(AddBackslash(ProgramsDir) + '掌灯资料迁移（图形安装）.lnk')
      or (CheckDesktop and FileExists(AddBackslash(DesktopDir) + '掌灯 V2（图形安装）.lnk')) then begin
      Reason := '发现同名快捷方式且无法确认归属。请先核对现有快捷方式。'; Exit;
    end;
  end;
  Result := True;
  Reason := '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var D, Reason, RootIdentity, Registered: String; HasRegistration: Boolean;
begin
  Result := '';
  InstallRootIdentityCaptured := False;
  CapturedInstallRootIdentity := '';
  TargetDirectoryIdentityCaptured := False;
  CapturedTargetDirectoryIdentity := '';
  InstallInProgress := False;
  ExistingInstallAccepted := False;
  OwnerMarkerCreatedThisTransaction := False;
  FormalRegistrationComplete := False;
  PublicationPreflightComplete := False;
  LastVerifiedDestinationDirectory := '';
  LastVerifiedDestinationIdentity := '';
  CapturedVersionsDirectoryIdentity := '';
  VersionsDirectoryIdentityCaptured := False;
  D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  if not ValidateInstallPaths(D, False, RootIdentity, Reason) then begin Result := Reason; Exit; end;
  if RootIdentity <> '' then begin CapturedInstallRootIdentity := RootIdentity; InstallRootIdentityCaptured := True; end;
  if not RegisteredInstallRoot(Registered, HasRegistration) then begin
    Result := '无法确认现有安装登记状态，已停止安装。'; Exit;
  end;
  ExistingInstallAccepted := HasRegistration;
  if not ProductStopped(D, Reason) then begin Result := Reason; Exit; end;
end;

procedure PreflightInstallWrite;
var D, Reason, RootIdentity: String;
begin
  D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  if not ValidateInstallPaths(D, InstallInProgress, RootIdentity, Reason) then
    RaiseException('安装期间路径安全检查未通过。' + #13#10 + Reason);
  if not InstallInProgress and not ProductStopped(D, Reason) then
    RaiseException('安装开始前进程安全检查未通过。' + #13#10 + Reason);
  if RootIdentity <> '' then begin
    if InstallRootIdentityCaptured and (RootIdentity <> CapturedInstallRootIdentity) then
      RaiseException('安装目录对象身份在安装过程中发生变化，已停止安装。');
    if not InstallRootIdentityCaptured then begin
      CapturedInstallRootIdentity := RootIdentity;
      InstallRootIdentityCaptured := True;
    end;
  end else if InstallRootIdentityCaptured then
    RaiseException('安装目录在安装过程中消失或无法核验，已停止安装。');
  if DirExists(AddBackslash(D) + 'versions\{#PayloadId}') then begin
    if not DirectoryIdentity(AddBackslash(D) + 'versions\{#PayloadId}', RootIdentity) then
      RaiseException('载荷目录对象身份无法确认，已停止安装。');
    if TargetDirectoryIdentityCaptured and (RootIdentity <> CapturedTargetDirectoryIdentity) then
      RaiseException('载荷目录对象身份在安装过程中发生变化，已停止安装。');
    if not TargetDirectoryIdentityCaptured then begin
      CapturedTargetDirectoryIdentity := RootIdentity;
      TargetDirectoryIdentityCaptured := True;
    end;
  end else if TargetDirectoryIdentityCaptured then
    RaiseException('载荷目录在安装过程中消失，已停止安装。');
  InstallInProgress := True;
end;

procedure MarkInstallOwnerCreated;
var D, Marker, Identity: String;
begin
  D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  Marker := AddBackslash(D) + '.zhangdeng-install-owner';
  if not InstallInProgress or not InstallRootIdentityCaptured
    or not SafeFileIfExists(Marker) or not IsOwned(D)
    or not DirectoryIdentity(D, Identity)
    or (Identity <> CapturedInstallRootIdentity) then
    RaiseException('本次安装归属标记写入后无法核验，已停止安装。');
  OwnerMarkerCreatedThisTransaction := True;
  Log('Current install transaction created and verified its owner marker.');
end;

procedure PreflightInstallFile;
var D, VersionsDirectory, Target, DestinationFile, DestinationDirectory,
    RootIdentity, VersionsIdentity, TargetIdentity, ParentIdentity, Reason: String;
    Verified: Boolean; Attr, ErrorCode: LongWord;
begin
  if not InstallInProgress then PreflightInstallWrite;
  if not InstallInProgress then
    RaiseException('安装文件写入前事务状态无法确认，已停止安装。');
  if not ExistingInstallAccepted and not OwnerMarkerCreatedThisTransaction then
    RaiseException('当前安装事务尚未建立可核验的目录归属，已停止载荷写入。');

  D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  VersionsDirectory := AddBackslash(D) + 'versions';
  Target := AddBackslash(D) + 'versions\{#PayloadId}';
  if not InstallRootIdentityCaptured or not DirectoryIdentity(D, RootIdentity)
    or (RootIdentity <> CapturedInstallRootIdentity) then
    RaiseException('安装根目录对象身份发生变化，已停止载荷写入。');

  if DirExists(VersionsDirectory) then begin
    if not DirectoryIdentity(VersionsDirectory, VersionsIdentity) then
      RaiseException('版本父目录对象身份无法确认，已停止载荷写入。');
    if VersionsDirectoryIdentityCaptured
      and (VersionsIdentity <> CapturedVersionsDirectoryIdentity) then
      RaiseException('版本父目录对象身份发生变化，已停止载荷写入。');
    if not VersionsDirectoryIdentityCaptured then begin
      CapturedVersionsDirectoryIdentity := VersionsIdentity;
      VersionsDirectoryIdentityCaptured := True;
    end;
  end else if VersionsDirectoryIdentityCaptured then
    RaiseException('版本父目录在载荷写入期间消失，已停止安装。');

  if DirExists(Target) then begin
    if not DirectoryIdentity(Target, TargetIdentity) then
      RaiseException('版本目录对象身份无法确认，已停止载荷写入。');
    if TargetDirectoryIdentityCaptured and (TargetIdentity <> CapturedTargetDirectoryIdentity) then
      RaiseException('版本目录对象身份发生变化，已停止载荷写入。');
    if not TargetDirectoryIdentityCaptured then begin
      CapturedTargetDirectoryIdentity := TargetIdentity;
      TargetDirectoryIdentityCaptured := True;
    end;
  end else if TargetDirectoryIdentityCaptured then
    RaiseException('版本目录在载荷写入期间消失，已停止安装。');

  DestinationFile := CurrentFilename;
  if (Length(DestinationFile) >= 5)
    and (CompareText(Copy(DestinationFile, 1, 5), '{app}') = 0) then
    DestinationFile := ExpandConstant(DestinationFile);
  if not PathIsRooted(DestinationFile) then
    DestinationFile := AddBackslash(Target) + DestinationFile;
  DestinationDirectory := RemoveBackslashUnlessRoot(ExpandFileName(ExtractFileDir(DestinationFile)));
  if DestinationDirectory = '' then
    RaiseException('当前载荷目标目录路径为空，已停止安装。');

  if CompareText(DestinationDirectory, LastVerifiedDestinationDirectory) <> 0 then begin
    if not SafeDirectoryPath(Target) or not SafeDirectoryPath(DestinationDirectory) then
      RaiseException('载荷目录边界或祖先路径无法安全核验，已停止安装。');
    if not IsPathWithinVerified(DestinationDirectory, Target, Verified)
      or not Verified then
      RaiseException('当前载荷目标目录不属于本次版本目录，已停止安装。');
    if not ValidateInstallPaths(D, True, RootIdentity, Reason) then
      RaiseException('载荷目录变更时完整安全复核未通过。' + #13#10 + Reason);
    if not InstallRootIdentityCaptured or (RootIdentity <> CapturedInstallRootIdentity) then
      RaiseException('载荷目录变更时安装根目录身份不一致，已停止安装。');
    LastVerifiedDestinationDirectory := DestinationDirectory;
    LastVerifiedDestinationIdentity := '';
    if DirectoryIdentity(DestinationDirectory, ParentIdentity) then
      LastVerifiedDestinationIdentity := ParentIdentity
    else if DirExists(DestinationDirectory) then
      RaiseException('当前载荷目标目录存在但对象身份无法核验。');
  end;

  if DirectoryIdentity(DestinationDirectory, ParentIdentity) then begin
    if (LastVerifiedDestinationIdentity <> '')
      and (ParentIdentity <> LastVerifiedDestinationIdentity) then
      RaiseException('当前载荷目标目录对象身份发生变化，已停止安装。');
    if LastVerifiedDestinationIdentity = '' then begin
      LastVerifiedDestinationIdentity := ParentIdentity;
      Attr := GetFileAttributesW(DestinationDirectory);
      if Attr = InvalidAttributes then begin
        ErrorCode := GetLastError;
        if (ErrorCode <> ErrorFileNotFound) and (ErrorCode <> ErrorPathNotFound) then
          RaiseException('当前载荷目标目录状态无法确认，已停止安装。');
      end;
    end;
  end else begin
    Attr := GetFileAttributesW(DestinationDirectory);
    if (Attr <> InvalidAttributes) or (LastVerifiedDestinationIdentity <> '') then
      RaiseException('当前载荷目标目录消失、包含重解析点或对象身份无法确认，已停止安装。');
    ErrorCode := GetLastError;
    if (ErrorCode <> ErrorFileNotFound) and (ErrorCode <> ErrorPathNotFound) then
      RaiseException('当前载荷目标目录状态无法确认，已停止安装。');
  end;
end;

procedure PreflightInstallPublication;
var D, Target, TargetIdentity, Reason, RootIdentity: String;
begin
  PreflightInstallWrite;
  D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  Target := AddBackslash(D) + 'versions\{#PayloadId}';
  if not PublicationPreflightComplete then begin
    if not DirExists(Target) or not SafeTree(Target)
      or not DirectoryIdentity(Target, TargetIdentity) then
      RaiseException('发布快捷方式前无法确认完整载荷目录及其重解析点状态。');
    if TargetDirectoryIdentityCaptured
      and (TargetIdentity <> CapturedTargetDirectoryIdentity) then
      RaiseException('发布快捷方式前载荷目录对象身份发生变化。');
    CapturedTargetDirectoryIdentity := TargetIdentity;
    TargetDirectoryIdentityCaptured := True;
    if not ValidateInstallPaths(D, True, RootIdentity, Reason)
      or not InstallRootIdentityCaptured
      or (RootIdentity <> CapturedInstallRootIdentity) then
      RaiseException('发布快捷方式前完整路径复核未通过。' + #13#10 + Reason);
    PublicationPreflightComplete := True;
    Log('Final payload tree and path identity checked before shortcut publication.');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var D, Registered, Identity: String; HasRegistration, Verified, SameRoot: Boolean;
begin
  if CurStep = ssPostInstall then begin
    FormalRegistrationComplete := False;
    D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
    if RegisteredInstallRoot(Registered, HasRegistration) and HasRegistration then begin
      SameRoot := SameDirectoryVerified(Registered, D, Verified);
      if Verified and SameRoot and IsOwned(D)
        and InstallRootIdentityCaptured
        and DirectoryIdentity(D, Identity)
        and (Identity = CapturedInstallRootIdentity) then begin
        FormalRegistrationComplete := True;
        InstallInProgress := False;
        Log('Install lifecycle state: formal registration completed and matches the verified install root.');
      end;
    end;
    if not FormalRegistrationComplete then begin
      Log('Install lifecycle state is incomplete or unknown: formal registration did not match the verified root.');
      MsgBox('安装载荷已处理，但无法确认正式安装登记与目录身份一致。请勿启动此安装，保留现场并联系支持。', mbError, MB_OK);
    end;
  end;
end;

function ConfirmUninstallText: Boolean;
var Form: TSetupForm; Prompt: TNewStaticText; Edit: TNewEdit;
    AcceptButton, CancelButton: TNewButton;
begin
  Result := False;
  Form := CreateCustomForm(430, 176, True, True);
  try
    Form.Caption := '确认卸载掌灯';
    Form.Position := poScreenCenter;
    Prompt := TNewStaticText.Create(Form);
    Prompt.Parent := Form;
    Prompt.Left := ScaleX(16);
    Prompt.Top := ScaleY(14);
    Prompt.Width := ScaleX(398);
    Prompt.Height := ScaleY(44);
    Prompt.WordWrap := True;
    Prompt.Caption := '仅移除本图形安装登记的程序文件和快捷方式。个人资料、工作空间及迁移来源将保留。请输入“确认卸载掌灯”。';
    Edit := TNewEdit.Create(Form);
    Edit.Parent := Form;
    Edit.Left := ScaleX(16);
    Edit.Top := ScaleY(68);
    Edit.Width := ScaleX(398);
    AcceptButton := TNewButton.Create(Form);
    AcceptButton.Parent := Form;
    AcceptButton.Caption := '确认';
    AcceptButton.Left := ScaleX(238);
    AcceptButton.Top := ScaleY(120);
    AcceptButton.Width := ScaleX(82);
    AcceptButton.ModalResult := mrOk;
    AcceptButton.Default := True;
    CancelButton := TNewButton.Create(Form);
    CancelButton.Parent := Form;
    CancelButton.Caption := '取消';
    CancelButton.Left := ScaleX(330);
    CancelButton.Top := ScaleY(120);
    CancelButton.Width := ScaleX(84);
    CancelButton.ModalResult := mrCancel;
    CancelButton.Cancel := True;
    Form.ActiveControl := Edit;
    Result := (Form.ShowModal = mrOk) and (Edit.Text = '确认卸载掌灯');
  finally
    Form.Free;
  end;
end;

procedure ReleaseUninstallMutex; forward;

function AcquireUninstallMutex: Boolean;
var H: THandle; ErrorCode: LongWord;
begin
  Result := False;
  if UninstallMutexHandle <> 0 then begin
    Log('Uninstall mutex state was already initialized; refusing a second acquisition.');
    Exit;
  end;
  UninstallMutexReleaseAttempted := False;
  UninstallMutexCloseAttempted := False;
  SetLastError(0);
  H := CreateMutexW(0, True, InstallerUninstallerMutexName);
  ErrorCode := GetLastError;
  if H = 0 then begin
    Log('CreateMutexW failed for uninstaller coordination: ' + IntToStr(ErrorCode));
    Exit;
  end;
  if ErrorCode = ErrorAlreadyExists then begin
    Log('A setup or uninstaller already owns the shared coordination name; uninstall refused.');
    if not CloseHandle(H) then
      Log('Existing coordination object handle close was not confirmed.');
    Exit;
  end;
  if ErrorCode <> 0 then begin
    Log('CreateMutexW returned an unexpected last-error value: ' + IntToStr(ErrorCode));
    UninstallMutexHandle := H;
    ReleaseUninstallMutex;
    Exit;
  end;
  UninstallMutexHandle := H;
  Result := True;
  Log('Uninstaller acquired the shared session-local installation mutex.');
end;

procedure ReleaseUninstallMutex;
var H: THandle;
begin
  H := UninstallMutexHandle;
  if H = 0 then Exit;
  if not UninstallMutexReleaseAttempted then begin
    UninstallMutexReleaseAttempted := True;
    if not ReleaseMutex(H) then
      Log('ReleaseMutex failed; ownership will be resolved by process termination.');
  end;
  if not UninstallMutexCloseAttempted then begin
    UninstallMutexCloseAttempted := True;
    if CloseHandle(H) then
      UninstallMutexHandle := 0
    else
      Log('CloseHandle for the uninstaller mutex was not confirmed; process exit remains the final cleanup boundary.');
  end;
end;

function ValidateUninstallIdentity(const D: String; var Reason: String): Boolean;
var Registered, RegisteredUninstall, ExpectedUninstall, DisplayName: String;
    HasRegistration, Verified: Boolean;
begin
  Result := False;
  Reason := '安装目录身份或路径无法安全确认，已停止卸载。';
  if not RegisteredInstallRoot(Registered, HasRegistration) or not HasRegistration then Exit;
  if not SameDirectoryVerified(Registered, D, Verified) or not Verified then Exit;
  if not IsOwned(D) or not SafeTree(AddBackslash(D) + 'versions')
    or not SafeTree(AddBackslash(D) + 'uninstall') then Exit;
  if not RegQueryStringValue(HKCU, UninstallKey, 'UninstallString', RegisteredUninstall)
    or not RegQueryStringValue(HKCU, UninstallKey, 'DisplayName', DisplayName) then Exit;
  ExpectedUninstall := ExpandConstant('{uninstallexe}');
  if (Length(RegisteredUninstall) >= 2) and (RegisteredUninstall[1] = '"')
    and (RegisteredUninstall[Length(RegisteredUninstall)] = '"') then
    RegisteredUninstall := Copy(RegisteredUninstall, 2, Length(RegisteredUninstall) - 2);
  if (CompareText(RemoveBackslashUnlessRoot(ExpandFileName(RegisteredUninstall)),
      RemoveBackslashUnlessRoot(ExpandFileName(ExpectedUninstall))) <> 0)
    or (DisplayName <> '掌灯 V2（工程诊断）') then begin
    Reason := '卸载程序与当前产品登记不匹配，已停止卸载。'; Exit;
  end;
  if not SafeDirectoryPath(ExpandConstant('{userprograms}')) then begin
    Reason := '开始菜单目录含重解析点或无法核验，已停止卸载。'; Exit;
  end;
  if not SafeFileIfExists(AddBackslash(ExpandConstant('{userprograms}')) + '掌灯 V2（图形安装）.lnk')
    or not SafeFileIfExists(AddBackslash(ExpandConstant('{userprograms}')) + '掌灯资料迁移（图形安装）.lnk') then begin
    Reason := '开始菜单快捷方式路径含重解析点或无法核验，已停止卸载。'; Exit;
  end;
  if FileExists(AddBackslash(ExpandConstant('{userdesktop}')) + '掌灯 V2（图形安装）.lnk')
    and not SafeFileIfExists(AddBackslash(ExpandConstant('{userdesktop}')) + '掌灯 V2（图形安装）.lnk') then begin
    Reason := '桌面快捷方式路径含重解析点或无法核验，已停止卸载。'; Exit;
  end;
  Result := True;
  Reason := '';
end;

function InitializeUninstall: Boolean;
var D, Reason: String;
begin
  Result := False;
  if not AcquireUninstallMutex then begin
    MsgBox('无法安全取得安装与卸载互斥锁。请确认没有其他掌灯安装或卸载正在运行，然后重试。', mbError, MB_OK);
    Exit;
  end;
  try
    D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
    if not ValidateUninstallIdentity(D, Reason) then begin MsgBox(Reason, mbError, MB_OK); Exit; end;
    if not ProductStopped(D, Reason) then begin MsgBox(Reason, mbError, MB_OK); Exit; end;
    if UninstallSilent then begin MsgBox('静默卸载不受支持。请使用图形卸载并输入确认短语。', mbError, MB_OK); Exit; end;
    if not ConfirmUninstallText then Exit;
    if not ValidateUninstallIdentity(D, Reason) then begin MsgBox(Reason, mbError, MB_OK); Exit; end;
    if not ProductStopped(D, Reason) then begin MsgBox(Reason, mbError, MB_OK); Exit; end;
    Result := True;
  finally
    if not Result then ReleaseUninstallMutex;
  end;
end;

procedure DeinitializeUninstall;
begin
  ReleaseUninstallMutex;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var D, Reason: String;
begin
  if CurUninstallStep = usUninstall then begin
    if UninstallMutexHandle = 0 then
      RaiseException('卸载互斥状态无法确认，已停止卸载。');
    D := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
    if not ValidateUninstallIdentity(D, Reason) then
      RaiseException('卸载开始前身份复核未通过。' + #13#10 + Reason);
    if not ProductStopped(D, Reason) then
      RaiseException('卸载开始前进程复核未通过。' + #13#10 + Reason);
  end;
end;
