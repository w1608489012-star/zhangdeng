param([string]$PythonExe='D:\codex\skill-core01-validation01-env01\venv\Scripts\python.exe')
# Read-only preflight; does not launch application tests or create files.
# Does not change system permissions. Native stderr from the Python probe is
# not treated as a terminating PowerShell error.
$ErrorActionPreference='Stop'
$native=@'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
public static class TrackX01Preflight {
 [StructLayout(LayoutKind.Sequential)] struct SAA { public IntPtr Sid; public uint Attributes; }
 const uint SE_GROUP_ENABLED = 0x00000004;
 const uint SE_GROUP_USE_FOR_DENY_ONLY = 0x00000010;
 const int WinBuiltinAdministratorsSid = 26;
 [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
 [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr h);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool OpenProcessToken(IntPtr p,uint a,out IntPtr t);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool GetTokenInformation(IntPtr t,int c,IntPtr b,uint n,out uint r);
 [DllImport("advapi32.dll")] static extern bool IsTokenRestricted(IntPtr t);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool CheckTokenMembership(IntPtr token,IntPtr sid,out bool member);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool DuplicateToken(IntPtr t,int level,out IntPtr d);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool CreateWellKnownSid(int type,IntPtr domain,IntPtr sid,ref uint size);
 [DllImport("kernel32.dll")] static extern uint WTSGetActiveConsoleSessionId();
 [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr h);
 [DllImport("advapi32.dll",EntryPoint="ConvertSidToStringSidW",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool ConvertSidToStringSid(IntPtr sid,out IntPtr s);
 [DllImport("user32.dll")] static extern IntPtr GetProcessWindowStation();
 [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint id);
 [DllImport("user32.dll",EntryPoint="GetUserObjectInformationW",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool GetUserObjectInformation(IntPtr h,int i,IntPtr b,uint n,out uint r);
 static IntPtr Tok(){IntPtr t;if(!OpenProcessToken(GetCurrentProcess(),8|2,out t))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());return t;}
 static IntPtr Info(IntPtr t,int c){uint n;GetTokenInformation(t,c,IntPtr.Zero,0,out n);if(n==0)throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());IntPtr b=Marshal.AllocHGlobal((int)n);if(!GetTokenInformation(t,c,b,n,out n)){int e=Marshal.GetLastWin32Error();Marshal.FreeHGlobal(b);throw new System.ComponentModel.Win32Exception(e);}return b;}
 static string Sid(IntPtr p){IntPtr s;if(!ConvertSidToStringSid(p,out s))return "UNKNOWN";try{return Marshal.PtrToStringUni(s)??"UNKNOWN";}finally{LocalFree(s);}}
 static string Obj(IntPtr h){if(h==IntPtr.Zero)return "UNKNOWN";uint n;GetUserObjectInformation(h,2,IntPtr.Zero,0,out n);if(n==0)return "UNKNOWN";IntPtr b=Marshal.AllocHGlobal((int)n+2);try{for(int i=0;i<(int)n+2;i++)Marshal.WriteByte(b,i,0);if(!GetUserObjectInformation(h,2,b,n,out n))return "DENIED";return Marshal.PtrToStringUni(b)??"UNKNOWN";}finally{Marshal.FreeHGlobal(b);}}
 static SAA FindGroup(string sid){IntPtr t=Tok();try{IntPtr b=Info(t,2);try{uint count=(uint)Marshal.ReadInt32(b);int stride=Marshal.SizeOf<SAA>();int off=IntPtr.Size==8?8:4;for(uint i=0;i<count;i++){var g=Marshal.PtrToStructure<SAA>(IntPtr.Add(b,off+(int)i*stride));if(Sid(g.Sid)==sid)return g;}return new SAA();}finally{Marshal.FreeHGlobal(b);}}finally{CloseHandle(t);}}
 public static bool AppContainer(){IntPtr t=Tok();try{IntPtr b=Info(t,29);try{return Marshal.ReadInt32(b)!=0;}finally{Marshal.FreeHGlobal(b);}}finally{CloseHandle(t);}}
 public static bool Elevated(){IntPtr t=Tok();try{IntPtr b=Info(t,20);try{return Marshal.ReadInt32(b)!=0;}finally{Marshal.FreeHGlobal(b);}}finally{CloseHandle(t);}}
 public static int ElevationType(){IntPtr t=Tok();try{IntPtr b=Info(t,18);try{return Marshal.ReadInt32(b);}finally{Marshal.FreeHGlobal(b);}}finally{CloseHandle(t);}}
 public static bool AdminSidPresent(){var g=FindGroup("S-1-5-32-544");return g.Sid!=IntPtr.Zero;}
 public static bool AdminGroupDenyOnly(){var g=FindGroup("S-1-5-32-544");return g.Sid!=IntPtr.Zero && (g.Attributes & SE_GROUP_USE_FOR_DENY_ONLY)!=0;}
 public static bool AdminGroupEnabled(){var g=FindGroup("S-1-5-32-544");return g.Sid!=IntPtr.Zero && (g.Attributes & SE_GROUP_ENABLED)!=0;}
 public static bool AdminEffective(){
  uint sz=0;CreateWellKnownSid(WinBuiltinAdministratorsSid,IntPtr.Zero,IntPtr.Zero,ref sz);
  IntPtr sid=Marshal.AllocHGlobal((int)sz);
  try{
   if(!CreateWellKnownSid(WinBuiltinAdministratorsSid,IntPtr.Zero,sid,ref sz))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
   IntPtr t=Tok();
   try{
    IntPtr imp;
    if(!DuplicateToken(t,2,out imp))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
    try{bool member;if(!CheckTokenMembership(imp,sid,out member))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());return member;}
    finally{CloseHandle(imp);}
   }finally{CloseHandle(t);}
  }finally{Marshal.FreeHGlobal(sid);}
 }
 public static string Integrity(){IntPtr t=Tok();try{IntPtr b=Info(t,25);try{return Sid(Marshal.ReadIntPtr(b));}finally{Marshal.FreeHGlobal(b);}}finally{CloseHandle(t);}}
 public static bool Restricted(){IntPtr t=Tok();try{return IsTokenRestricted(t);}finally{CloseHandle(t);}}
 public static int Session(){return Process.GetCurrentProcess().SessionId;}
 public static uint ActiveConsole(){return WTSGetActiveConsoleSessionId();}
 public static string Station(){return Obj(GetProcessWindowStation());}
 public static string Desktop(){return Obj(GetThreadDesktop(GetCurrentThreadId()));}
}
'@
Add-Type -TypeDefinition $native -ErrorAction Stop
$os=$null
try { $os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop } catch {}
$osCaption='UNKNOWN';$osVersion=[Environment]::OSVersion.Version.ToString();$osBuild=[Environment]::OSVersion.Version.Build
if($os){$osCaption=$os.Caption;$osVersion=$os.Version;$osBuild=$os.BuildNumber}
$sid=[TrackX01Preflight]::Integrity();$rid=0;if($sid -match '-(\d+)$'){$rid=[int]$Matches[1]}
$integrity=if($rid -lt 8192){'low'}elseif($rid -lt 12288){'medium'}elseif($rid -lt 16384){'high'}else{'system_or_higher'}
$app=[TrackX01Preflight]::AppContainer();$elev=[TrackX01Preflight]::Elevated()
$elevType=[TrackX01Preflight]::ElevationType()
$elevTypeName=switch($elevType){1{'Default'}2{'Full'}3{'Limited'}default{"Unknown_$elevType"}}
$adminSidPresent=[TrackX01Preflight]::AdminSidPresent()
$adminDenyOnly=[TrackX01Preflight]::AdminGroupDenyOnly()
$adminEnabled=[TrackX01Preflight]::AdminGroupEnabled()
$adminEffective=$null
$adminEffectiveError=$null
if(-not $app){
 try { $adminEffective=[TrackX01Preflight]::AdminEffective() }
 catch { $adminEffectiveError=$_.Exception.Message }
}
# Legacy field: true only when the Administrators group is present AND enabled
# (not deny-only). A UAC-filtered token must report false here.
$adminLegacy=if($app){'UNKNOWN_appcontainer'}else{[bool]($adminSidPresent -and $adminEnabled -and -not $adminDenyOnly -and $adminEffective)}
$qt=if(-not $env:QT_QPA_PLATFORM){'unset'}elseif($env:QT_QPA_PLATFORM -eq 'offscreen'){'offscreen'}else{'set_other'}
$fs='UNKNOWN';$driveType='UNKNOWN'
try{$d=[System.IO.DriveInfo]::new([System.IO.Path]::GetPathRoot($env:TEMP));$fs=$d.DriveFormat;$driveType=[string]$d.DriveType}catch{}
$python=$null
$python_probe_error=$null
if(Test-Path -LiteralPath $PythonExe -PathType Leaf){
 $probe = @'
import importlib.metadata as m, json, pathlib, sys
p = pathlib.Path(sys.prefix).resolve()
c = pathlib.Path(sys.executable).parent.parent / "pyvenv.cfg"
include = None
if c.is_file():
    for line in c.read_text(encoding="utf-8").splitlines():
        if line.lower().startswith("include-system-site-packages"):
            include = line.split("=", 1)[1].strip().lower() == "true"
            break
names = ("pytest", "PySide6", "shiboken6")
packages = {}
for n in names:
    version = m.version(n)
    inside = pathlib.Path(m.distribution(n).locate_file("")).resolve().is_relative_to(p)
    packages[n] = {"version": version, "inside_venv": inside}
print(json.dumps({
    "python": sys.version.split()[0],
    "venv_active": sys.prefix != sys.base_prefix,
    "include_system_site_packages": include,
    "packages": packages,
}))
'@
 $prev = $ErrorActionPreference
 $ErrorActionPreference = 'Continue'
 try {
  $raw = $probe | & $PythonExe -B - 2>&1
  $exit = $LASTEXITCODE
  $text = @($raw | ForEach-Object { if ($_ -is [System.Management.Automation.ErrorRecord]) { [string]$_ } else { [string]$_ } }) -join [Environment]::NewLine
  if($exit -eq 0){
   $jsonLine = ($text -split "[`r`n]" | Where-Object { $_.Trim().StartsWith("{") } | Select-Object -Last 1)
   if($jsonLine){ try { $python = $jsonLine | ConvertFrom-Json } catch { $python_probe_error = "json:$($_.Exception.Message)" } }
   else { $python_probe_error = "no_json_on_stdout" }
  } else {
   $python_probe_error = "exit_$exit"
  }
 } catch {
  $python_probe_error = $_.Exception.Message
 } finally {
  $ErrorActionPreference = $prev
 }
}
[pscustomobject]@{
 check='FINAL_TRACK_X01_READ_ONLY_PREFLIGHT';os_caption=$osCaption;os_version=$osVersion;os_build=$osBuild
 process_session_id=[TrackX01Preflight]::Session();active_console_session_id=[TrackX01Preflight]::ActiveConsole()
 elevated=$elev;elevation_type=$elevType;elevation_type_name=$elevTypeName
 appcontainer=$app;restricted_token=[TrackX01Preflight]::Restricted()
 integrity=$integrity;integrity_sid=$sid
 admin_sid_present=$adminSidPresent
 admin_group_used_for_deny_only=$adminDenyOnly
 admin_group_enabled=$adminEnabled
 admin_effective=$adminEffective
 admin_effective_error=$adminEffectiveError
 admin_group_member=$adminLegacy
 window_station=[TrackX01Preflight]::Station();desktop=[TrackX01Preflight]::Desktop()
 qt_qpa_platform=$qt;temp_volume_filesystem=$fs;temp_volume_type=$driveType
 python=$python;python_probe_error=$python_probe_error
 tests_run=$false;files_written=$false
}|ConvertTo-Json -Depth 6
