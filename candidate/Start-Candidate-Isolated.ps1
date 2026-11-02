[CmdletBinding(DefaultParameterSetName = 'Artifact')]
param(
    [Parameter(Mandatory = $true, ParameterSetName = 'Artifact')]
    [string]$GitHubArtifactZip,

    [Parameter(Mandatory = $true, ParameterSetName = 'InnerZip')]
    [string]$CandidateZip,

    [switch]$RunCandidate,
    [switch]$LibraryOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$script:ExpectedInnerZipSha256 = 'f87350413d48913471ea94ed7af542037e1f2ffe4a958353376679ae5e646bfc'
$script:ExpectedSourceSha = '77a680eed69b3e6d721217fcd787029da783aee7'
$script:ExpectedInnerZipName = "SuperBrain-windows-2022-$($script:ExpectedSourceSha).zip"
$script:ExpectedArtifactName = "SuperBrain-windows-2022-$($script:ExpectedSourceSha)"
$script:ConfirmText = '启动隔离候审版'

function Initialize-ZipSupport {
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
}

function Get-PathItemForCheck {
    param([Parameter(Mandatory = $true)][string]$Path)
    Get-Item -LiteralPath $Path -Force -ErrorAction Stop
}

function Get-SuperBrainProcesses {
    @(Get-Process -Name 'SuperBrain' -ErrorAction SilentlyContinue)
}

function Get-StartConfirmation {
    Read-Host "如已审阅路径和哈希，并确实要启动候审 EXE，请输入“$script:ConfirmText”；其他输入均取消"
}

function Get-NormalizedDirectoryPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $full = [System.IO.Path]::GetFullPath($Path)
    $root = [System.IO.Path]::GetPathRoot($full)
    $trimmed = $full.TrimEnd([char[]]@('\', '/'))
    if ([string]::IsNullOrEmpty($trimmed)) { return $root }
    if ($trimmed -match '^[A-Za-z]:$') { return $trimmed + '\' }
    return $trimmed
}

function Test-PathWithinOrEqual {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Directory
    )
    $pathValue = Get-NormalizedDirectoryPath -Path $Path
    $dirValue = Get-NormalizedDirectoryPath -Path $Directory
    if ([string]::Equals($pathValue, $dirValue, [StringComparison]::OrdinalIgnoreCase)) { return $true }
    $prefix = $dirValue
    if (-not $prefix.EndsWith('\') -and -not $prefix.EndsWith('/')) { $prefix += '\' }
    return $pathValue.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)
}

function Test-PathOverlap {
    param(
        [Parameter(Mandatory = $true)][string]$First,
        [Parameter(Mandatory = $true)][string]$Second
    )
    return (Test-PathWithinOrEqual -Path $First -Directory $Second) -or
        (Test-PathWithinOrEqual -Path $Second -Directory $First)
}

function Resolve-CanonicalLongPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not ('ZDUatPrepPathApi' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
public static class ZDUatPrepPathApi {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "GetLongPathNameW")]
    private static extern uint GetLongPathName(string shortPath, StringBuilder longPath, uint bufferLength);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "GetShortPathNameW")]
    private static extern uint GetShortPathName(string longPath, StringBuilder shortPath, uint bufferLength);
    public static string GetLongPath(string path) {
        uint required = GetLongPathName(path, null, 0);
        if (required == 0) throw new Win32Exception(Marshal.GetLastWin32Error());
        StringBuilder result = new StringBuilder(checked((int)required + 1));
        uint written = GetLongPathName(path, result, (uint)result.Capacity);
        if (written == 0 || written >= result.Capacity) throw new Win32Exception(Marshal.GetLastWin32Error());
        return result.ToString();
    }
    public static string GetShortPath(string path) {
        uint required = GetShortPathName(path, null, 0);
        if (required == 0) throw new Win32Exception(Marshal.GetLastWin32Error());
        StringBuilder result = new StringBuilder(checked((int)required + 1));
        uint written = GetShortPathName(path, result, (uint)result.Capacity);
        if (written == 0 || written >= result.Capacity) throw new Win32Exception(Marshal.GetLastWin32Error());
        return result.ToString();
    }
}
'@
    }
    $full = [System.IO.Path]::GetFullPath($Path)
    $cursor = $full
    $tail = New-Object 'System.Collections.Generic.List[string]'
    while (-not (Test-Path -LiteralPath $cursor)) {
        $leaf = [System.IO.Path]::GetFileName($cursor)
        if ([string]::IsNullOrWhiteSpace($leaf)) { throw '无法解析候审路径的现存父目录。' }
        $tail.Insert(0, $leaf)
        $parent = [System.IO.Path]::GetDirectoryName($cursor)
        if ([string]::IsNullOrWhiteSpace($parent) -or [string]::Equals($parent, $cursor, [StringComparison]::OrdinalIgnoreCase)) {
            throw '无法解析候审路径的现存父目录。'
        }
        $cursor = $parent
    }
    $item = Get-PathItemForCheck -Path $cursor
    if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "无法安全规范化经过重解析点的路径：$cursor"
    }
    $canonical = [ZDUatPrepPathApi]::GetLongPath($cursor)
    foreach ($part in $tail) { $canonical = Join-Path $canonical $part }
    return [System.IO.Path]::GetFullPath($canonical)
}

function Get-RelativePathCompat {
    param(
        [Parameter(Mandatory = $true)][string]$BaseDirectory,
        [Parameter(Mandatory = $true)][string]$Path
    )
    $base = Get-NormalizedDirectoryPath -Path $BaseDirectory
    $prefix = $base
    if (-not $prefix.EndsWith('\')) { $prefix += '\' }
    $full = [System.IO.Path]::GetFullPath($Path)
    if (-not $full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw '拒绝计算测试目录之外的相对路径。'
    }
    return $full.Substring($prefix.Length)
}

function Assert-NoReparsePointInPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $current = [System.IO.Path]::GetFullPath($Path)
    while (-not [string]::IsNullOrWhiteSpace($current)) {
        if (Test-Path -LiteralPath $current) {
            $item = Get-PathItemForCheck -Path $current
            if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "检测到重解析点，拒绝使用该路径：$current"
            }
        }
        $parent = [System.IO.Directory]::GetParent($current)
        if ($null -eq $parent) { break }
        $current = $parent.FullName
    }
}

function Assert-WindowsPathLength {
    param([Parameter(Mandatory = $true)][string]$Path)
    try { $full = [System.IO.Path]::GetFullPath($Path) }
    catch { throw '候审路径过长或无效；拒绝依赖未验证的长路径系统设置。' }
    if ($full.Length -ge 250) { throw "候审路径过长（至少 250 个字符），拒绝依赖未验证的长路径系统设置：$full" }
}

function Test-CurrentTokenAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    try {
        $principal = New-Object Security.Principal.WindowsPrincipal($identity)
        $adminRole = [Security.Principal.WindowsBuiltInRole]::Administrator
        if ($principal.IsInRole($adminRole)) { return $true }
        $groupSids = @($identity.Groups | ForEach-Object { $_.Value })
        return Test-TokenContainsAdministratorSid -GroupSidValues $groupSids
    }
    finally { $identity.Dispose() }
}

function Test-TokenContainsAdministratorSid {
    param([string[]]$GroupSidValues)
    return @($GroupSidValues | Where-Object { $_ -eq 'S-1-5-32-544' }).Count -gt 0
}

function Assert-StandardUser {
    if ($env:OS -ne 'Windows_NT') { throw '本脚本仅支持 Windows。' }
    if (Test-CurrentTokenAdministrator) {
        throw '检测到管理员令牌。请关闭此 PowerShell，并以标准用户身份重新打开。'
    }
    if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
        throw '当前用户没有 LOCALAPPDATA；无法证明隔离数据目录与默认目录分离。'
    }
}

function Get-PrecompileSafeDirectoryPath {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Label,
        [switch]$MustExist
    )
    if ([string]::IsNullOrWhiteSpace($Path)) { throw "$Label 未设置，无法安全判定临时目录。" }
    if ($Path -match '^(?i:\\\\[?.]|\\\\\?\\|\\\\\\.\\|\\\?\\)') {
        throw "$Label 使用设备或扩展路径语法，无法在首次编译前可靠判定。"
    }
    try { $full = [System.IO.Path]::GetFullPath($Path) }
    catch { throw "$Label 路径无法规范化，拒绝继续。" }
    if ($full -notmatch '^[A-Za-z]:\\') {
        throw "$Label 不是本地绝对盘符路径，无法在首次编译前可靠判定。"
    }
    if ($full -match '(?i)(?:^|\\)[^\\]*~[^\\]*(?:\\|$)') {
        throw "$Label 含可能的 8.3 短路径别名，无法在首次编译前可靠判定。"
    }
    if ($MustExist -and -not (Test-Path -LiteralPath $full -PathType Container)) {
        throw "$Label 目录不存在或无法访问，拒绝继续。"
    }
    Assert-NoReparsePointInPath -Path $full
    return Get-NormalizedDirectoryPath -Path $full
}

function Assert-SafePrecompileTempPaths {
    if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
        throw 'LOCALAPPDATA 未设置，无法在首次编译前确认正式数据目录。'
    }
    $localAppData = Get-PrecompileSafeDirectoryPath -Path $env:LOCALAPPDATA `
        -Label 'LOCALAPPDATA' -MustExist
    $officialData = Get-NormalizedDirectoryPath -Path (Join-Path $localAppData 'SuperBrain')
    Assert-NoReparsePointInPath -Path $officialData
    $officialRoot = [System.IO.Path]::GetPathRoot($officialData)
    $protectedInstallPaths = @()
    foreach ($variableName in @('ProgramFiles', 'ProgramFiles(x86)')) {
        $programFiles = [Environment]::GetEnvironmentVariable($variableName)
        if (-not [string]::IsNullOrWhiteSpace($programFiles)) {
            $protectedInstallPaths += Join-Path $programFiles 'SuperBrain'
        }
    }
    $protectedInstallPaths += Join-Path $localAppData 'Programs\SuperBrain'

    # Check each source separately. These reads use only already-loaded .NET APIs;
    # no Add-Type, process launch, directory creation, or file write occurs here.
    $tempSources = @(
        [pscustomobject]@{ Name = 'TEMP'; Path = $env:TEMP },
        [pscustomobject]@{ Name = 'TMP'; Path = $env:TMP },
        [pscustomobject]@{ Name = '.NET Path.GetTempPath()'; Path = [System.IO.Path]::GetTempPath() }
    )
    foreach ($source in $tempSources) {
        $tempPath = Get-PrecompileSafeDirectoryPath -Path $source.Path `
            -Label $source.Name -MustExist
        $tempRoot = [System.IO.Path]::GetPathRoot($tempPath)
        if (-not [string]::Equals($tempRoot, $officialRoot, [StringComparison]::OrdinalIgnoreCase)) {
            throw "$($source.Name) 与正式数据目录不在同一盘符；无法在首次编译前排除盘符别名。"
        }
        if (Test-PathOverlap -First $tempPath -Second $officialData) {
            throw "$($source.Name) 与正式数据目录重叠；在创建测试文件或首次编译前停止。"
        }
        foreach ($installPath in $protectedInstallPaths) {
            $normalizedInstall = Get-PrecompileSafeDirectoryPath -Path $installPath `
                -Label '常见安装目录'
            $installRoot = [System.IO.Path]::GetPathRoot($normalizedInstall)
            if ([string]::Equals($tempRoot, $installRoot, [StringComparison]::OrdinalIgnoreCase) -and
                (Test-PathOverlap -First $tempPath -Second $normalizedInstall)) {
                throw "$($source.Name) 与常见安装目录重叠；在创建测试文件或首次编译前停止。"
            }
        }
    }
}

function Assert-NoExistingInstance {
    $processes = @(Get-SuperBrainProcesses)
    if ($processes.Count -gt 0) {
        $ids = ($processes | ForEach-Object { [string]$_.Id }) -join ', '
        throw "检测到现有 SuperBrain 进程（PID: $ids）。请通过原窗口正常关闭后重新预检；不会绕过单实例锁。"
    }
}

function Assert-Sha256 {
    param(
        [Parameter(Mandatory = $true)][string]$Actual,
        [Parameter(Mandatory = $true)][string]$Expected,
        [Parameter(Mandatory = $true)][string]$Label
    )
    if ($Actual -notmatch '^[0-9a-fA-F]{64}$' -or
        -not [string]::Equals($Actual, $Expected, [StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label SHA-256 不匹配；拒绝解压或启动。"
    }
}

function Get-StreamSha256 {
    param([Parameter(Mandatory = $true)][System.IO.Stream]$Stream)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = $sha.ComputeHash($Stream)
        return ([BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant())
    }
    finally { $sha.Dispose() }
}

function Read-ZipEntryText {
    param([Parameter(Mandatory = $true)][System.IO.Compression.ZipArchiveEntry]$Entry)
    $stream = $Entry.Open()
    try {
        $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::ASCII, $true)
        try { return $reader.ReadToEnd() }
        finally { $reader.Dispose() }
    }
    finally { $stream.Dispose() }
}

function Assert-ArtifactInputPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $full = [System.IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { throw "候审 ZIP 不存在：$full" }
    Assert-NoReparsePointInPath -Path $full
    return $full
}

function Get-VerifiedInnerZip {
    param(
        [Parameter(Mandatory = $true)][string]$InputPath,
        [Parameter(Mandatory = $true)][ValidateSet('GitHubArtifact', 'InnerCandidateZip')][string]$InputKind,
        [Parameter(Mandatory = $true)][string]$ExpectedSha256,
        [Parameter(Mandatory = $true)][string]$OutputPath
    )
    Initialize-ZipSupport
    $fullInput = Assert-ArtifactInputPath -Path $InputPath

    if ($InputKind -eq 'InnerCandidateZip') {
        $actual = (Get-FileHash -LiteralPath $fullInput -Algorithm SHA256).Hash.ToLowerInvariant()
        Assert-Sha256 -Actual $actual -Expected $ExpectedSha256 -Label '内部候审 ZIP'
        [System.IO.File]::Copy($fullInput, $OutputPath, $false)
        $staged = (Get-FileHash -LiteralPath $OutputPath -Algorithm SHA256).Hash.ToLowerInvariant()
        Assert-Sha256 -Actual $staged -Expected $ExpectedSha256 -Label '暂存的内部候审 ZIP'
        return [pscustomobject]@{ Kind = '内部候审 ZIP'; InnerSha256 = $staged; Name = [System.IO.Path]::GetFileName($fullInput) }
    }

    $archive = [System.IO.Compression.ZipFile]::OpenRead($fullInput)
    try {
        $entries = @($archive.Entries)
        $expectedSidecarName = "$($script:ExpectedInnerZipName).sha256"
        if ($entries.Count -ne 2 -or
            @($entries | Where-Object { $_.FullName -ceq $script:ExpectedInnerZipName }).Count -ne 1 -or
            @($entries | Where-Object { $_.FullName -ceq $expectedSidecarName }).Count -ne 1) {
            throw '输入不是此版本的 GitHub Actions Artifact 下载包（外层包必须恰含内部候审 ZIP 与 .sha256 文件）。'
        }
        foreach ($entry in $entries) {
            if ($entry.FullName.Contains('/') -or $entry.FullName.Contains('\')) {
                throw 'Artifact 外层 ZIP 含目录或非预期路径；拒绝继续。'
            }
        }

        $innerEntry = $entries | Where-Object { $_.FullName -ceq $script:ExpectedInnerZipName } | Select-Object -First 1
        $sidecarEntry = $entries | Where-Object { $_.FullName -ceq $expectedSidecarName } | Select-Object -First 1
        if ($innerEntry.Length -gt 100MB) { throw '内部候审 ZIP 超过允许大小。' }
        $sidecar = (Read-ZipEntryText -Entry $sidecarEntry).Trim()
        $sidecarPattern = '^([0-9a-fA-F]{64})  ' + [regex]::Escape($script:ExpectedInnerZipName) + '$'
        if ($sidecar -notmatch $sidecarPattern) { throw 'Artifact 侧车校验文件格式或文件名不匹配。' }
        $sidecarHash = $Matches[1].ToLowerInvariant()
        Assert-Sha256 -Actual $sidecarHash -Expected $ExpectedSha256 -Label 'Artifact 侧车声明的内部候审 ZIP'

        $entryStream = $innerEntry.Open()
        try { $actual = Get-StreamSha256 -Stream $entryStream }
        finally { $entryStream.Dispose() }
        Assert-Sha256 -Actual $actual -Expected $ExpectedSha256 -Label 'Artifact 内部候审 ZIP'

        $inputStream = $innerEntry.Open()
        try {
            $outputStream = [System.IO.File]::Open($OutputPath, [System.IO.FileMode]::CreateNew,
                [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
            try { $inputStream.CopyTo($outputStream) }
            finally { $outputStream.Dispose() }
        }
        finally { $inputStream.Dispose() }
        $staged = (Get-FileHash -LiteralPath $OutputPath -Algorithm SHA256).Hash.ToLowerInvariant()
        Assert-Sha256 -Actual $staged -Expected $ExpectedSha256 -Label '暂存的内部候审 ZIP'
        return [pscustomobject]@{ Kind = 'GitHub Artifact 外层下载包'; InnerSha256 = $staged; Name = $script:ExpectedInnerZipName }
    }
    finally { $archive.Dispose() }
}

function Get-SafeZipRelativePath {
    param([Parameter(Mandatory = $true)][string]$EntryName)
    if ([string]::IsNullOrWhiteSpace($EntryName)) { throw 'ZIP 中存在空路径。' }
    $normalized = $EntryName.Replace('\', '/')
    if ($normalized.StartsWith('/') -or $normalized -match '^[A-Za-z]:' -or $normalized.Contains(':')) {
        throw "ZIP 含绝对路径或设备路径：$EntryName"
    }
    $segments = @($normalized.Split('/')) | Where-Object { $_ -ne '' }
    if ($segments.Count -eq 0 -or @($segments | Where-Object { $_ -eq '.' -or $_ -eq '..' }).Count -gt 0) {
        throw "ZIP 含不安全路径段：$EntryName"
    }
    if ($segments[0] -cne 'SuperBrain') { throw '候审 ZIP 含 SuperBrain 根目录之外的文件。' }
    return ($segments -join '\')
}

function Expand-ZipSafely {
    param(
        [Parameter(Mandatory = $true)][string]$ZipPath,
        [Parameter(Mandatory = $true)][string]$Destination
    )
    Initialize-ZipSupport
    [System.IO.Directory]::CreateDirectory($Destination) | Out-Null
    Assert-NoReparsePointInPath -Path $Destination
    $root = Get-NormalizedDirectoryPath -Path $Destination
    $rootPrefix = $root
    if (-not $rootPrefix.EndsWith('\')) { $rootPrefix += '\' }
    $archive = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        if ($archive.Entries.Count -gt 5000) { throw '候审 ZIP 文件数量超出限制。' }
        $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
        $totalLength = [long]0
        $validatedEntries = @()
        foreach ($entry in $archive.Entries) {
            $relative = Get-SafeZipRelativePath -EntryName $entry.FullName
            if (-not $seen.Add($relative)) { throw "ZIP 中存在大小写不敏感的重复路径：$relative" }
            $unixMode = ([uint32]$entry.ExternalAttributes -shr 16) -band 0xF000
            if ($unixMode -eq 0xA000) { throw "ZIP 含符号链接条目：$relative" }
            $totalLength += [long]$entry.Length
            if ($totalLength -gt 100MB) { throw '候审 ZIP 解压内容超过 100 MB。' }
            $destinationPath = [System.IO.Path]::GetFullPath((Join-Path $root $relative))
            if (-not $destinationPath.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
                throw "ZIP 路径越出隔离候审目录：$relative"
            }
            Assert-WindowsPathLength -Path $destinationPath
            $isDirectory = $entry.FullName.EndsWith('/') -or $entry.FullName.EndsWith('\')
            $validatedEntries += [pscustomobject]@{ Entry = $entry; Relative = $relative; Destination = $destinationPath; IsDirectory = $isDirectory }
        }
        foreach ($validated in $validatedEntries) {
            $entry = $validated.Entry
            $relative = $validated.Relative
            $destinationPath = $validated.Destination
            $isDirectory = $validated.IsDirectory
            if ($isDirectory) {
                [System.IO.Directory]::CreateDirectory($destinationPath) | Out-Null
                continue
            }
            $parentPath = [System.IO.Path]::GetDirectoryName($destinationPath)
            [System.IO.Directory]::CreateDirectory($parentPath) | Out-Null
            if (-not (Test-Path -LiteralPath $parentPath -PathType Container)) {
                throw "无法在隔离目录中创建父目录：$parentPath"
            }
            if (-not [System.IO.Directory]::Exists($parentPath)) { throw "底层文件系统未确认父目录：$parentPath" }
            $source = $entry.Open()
            try {
                $target = [System.IO.File]::Open($destinationPath, [System.IO.FileMode]::CreateNew,
                    [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
                try { $source.CopyTo($target) }
                finally { $target.Dispose() }
            }
            finally { $source.Dispose() }
        }
    }
    finally { $archive.Dispose() }
    Assert-NoReparsePointInPath -Path $Destination
}

function Assert-ManifestAndMetadata {
    param(
        [Parameter(Mandatory = $true)][string]$ProgramRoot,
        [Parameter(Mandatory = $true)][string]$ExpectedSource
    )
    Assert-NoReparsePointInPath -Path $ProgramRoot
    $exePath = Join-Path $ProgramRoot 'SuperBrain.exe'
    $metadataPath = Join-Path $ProgramRoot 'BUILD-METADATA.txt'
    $manifestPath = Join-Path $ProgramRoot 'SHA256SUMS.txt'
    $brandIconPath = Join-Path $ProgramRoot '_internal\super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico'
    foreach ($required in @($exePath, $metadataPath, $manifestPath, $brandIconPath)) {
        if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "候审程序缺少必需文件：$([System.IO.Path]::GetFileName($required))" }
    }
    if ((Get-Item -LiteralPath $exePath).Length -le 0) { throw '候审 EXE 为空。' }
    foreach ($resourceName in @('_tcl_data', '_tk_data')) {
        $resourcePath = Join-Path $ProgramRoot (Join-Path '_internal' $resourceName)
        if (-not (Test-Path -LiteralPath $resourcePath -PathType Container) -or
            $null -eq (Get-ChildItem -LiteralPath $resourcePath -File -Recurse -Force | Select-Object -First 1)) {
            throw "候审程序缺少 Tcl/Tk 资源：$resourceName"
        }
    }

    $metadata = [System.IO.File]::ReadAllLines($metadataPath, [System.Text.Encoding]::UTF8)
    $requiredMetadata = @(
        "Source commit: $ExpectedSource",
        'Python: 3.13.17',
        'PyInstaller: 6.22.3',
        'Runner: windows-2022',
        'Package mode: onedir candidate; not signed or runtime-validated'
    )
    foreach ($line in $requiredMetadata) {
        if ($metadata -cnotcontains $line) { throw "BUILD-METADATA 不匹配：$line" }
    }

    $manifest = @{}
    foreach ($line in [System.IO.File]::ReadAllLines($manifestPath, [System.Text.Encoding]::UTF8)) {
        if ($line -notmatch '^([0-9a-fA-F]{64})  ([A-Za-z0-9._/\\+-]+)$') { throw 'SHA256SUMS.txt 含格式错误的行。' }
        $rawRelative = $Matches[2]
        $relative = $rawRelative.Replace('\', '/')
        if ($relative -match '(^/|(^|/)\.?(\.)(/|$)|:)') {
            throw "SHA256SUMS.txt 含不安全相对路径：$rawRelative"
        }
        if ($manifest.ContainsKey($relative)) { throw "SHA256SUMS.txt 含重复路径：$relative" }
        $manifest[$relative] = $Matches[1].ToLowerInvariant()
    }
    if (-not $manifest.ContainsKey('SuperBrain.exe')) { throw 'SHA256SUMS.txt 未覆盖候审 EXE。' }

    $actualPaths = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::Ordinal)
    foreach ($file in Get-ChildItem -LiteralPath $ProgramRoot -File -Recurse -Force) {
        if (($file.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) { throw "候审包含重解析点：$($file.FullName)" }
        $relative = (Get-RelativePathCompat -BaseDirectory $ProgramRoot -Path $file.FullName).Replace('\', '/')
        if ($relative -ceq 'SHA256SUMS.txt') { continue }
        if (-not $actualPaths.Add($relative)) { throw "候审包内出现重复文件：$relative" }
        if (-not $manifest.ContainsKey($relative)) { throw "候审包存在未列入 SHA256SUMS 的文件：$relative" }
        $actualHash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        Assert-Sha256 -Actual $actualHash -Expected $manifest[$relative] -Label "文件 $relative"
    }
    if ($actualPaths.Count -ne $manifest.Count) { throw 'SHA256SUMS.txt 与实际文件清单不一致。' }

    $forbiddenExtensions = @('.db', '.db3', '.sqlite', '.sqlite3', '.log', '.pem', '.key', '.p12', '.pfx')
    foreach ($file in Get-ChildItem -LiteralPath $ProgramRoot -File -Recurse -Force) {
        if ($forbiddenExtensions -contains $file.Extension.ToLowerInvariant() -or
            $file.Name -match '(^|[._-])(credentials?|secrets?|userdata|user-data)([._-]|$)' -or
            $file.Name -like '.env*') {
            throw "候审包发现不应包含的本地数据或凭据文件：$($file.Name)"
        }
    }
    return [pscustomobject]@{ ExePath = $exePath; FileCount = $actualPaths.Count }
}

function New-UniqueDirectory {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (Test-Path -LiteralPath $Path) { throw "拒绝复用已存在目录：$Path" }
    $created = New-Item -ItemType Directory -Path $Path -ErrorAction Stop
    if (-not $created -or -not (Test-Path -LiteralPath $Path -PathType Container)) {
        throw '无法创建唯一候审目录。'
    }
    $children = @(Get-ChildItem -LiteralPath $Path -Force)
    if ($children.Count -ne 0) { throw "新建候审目录并非空目录，拒绝复用：$Path" }
    return [System.IO.Path]::GetFullPath($Path)
}

function Assert-TestPathsSeparated {
    param(
        [Parameter(Mandatory = $true)][string]$TestRoot,
        [Parameter(Mandatory = $true)][string]$PackageRoot,
        [Parameter(Mandatory = $true)][string]$IsolatedLocalAppData
    )
    $tempRoot = [System.IO.Path]::GetFullPath($env:TEMP)
    if (-not (Test-PathWithinOrEqual -Path $TestRoot -Directory $tempRoot)) {
        throw '测试目录不在 TEMP 下。'
    }
    $canonicalTestRoot = Resolve-CanonicalLongPath -Path $TestRoot
    $canonicalPackageRoot = Resolve-CanonicalLongPath -Path $PackageRoot
    $canonicalIsolatedLocalAppData = Resolve-CanonicalLongPath -Path $IsolatedLocalAppData
    $officialData = Join-Path $env:LOCALAPPDATA 'SuperBrain'
    $protected = @($officialData)
    foreach ($variableName in @('ProgramFiles', 'ProgramFiles(x86)')) {
        $value = [Environment]::GetEnvironmentVariable($variableName)
        if (-not [string]::IsNullOrWhiteSpace($value)) { $protected += (Join-Path $value 'SuperBrain') }
    }
    $protected += (Join-Path $env:LOCALAPPDATA 'Programs\SuperBrain')
    foreach ($protectedPath in $protected) {
        $canonicalProtected = Resolve-CanonicalLongPath -Path $protectedPath
        if ((Test-PathOverlap -First $canonicalTestRoot -Second $canonicalProtected) -or
            (Test-PathOverlap -First $canonicalPackageRoot -Second $canonicalProtected) -or
            (Test-PathOverlap -First $canonicalIsolatedLocalAppData -Second $canonicalProtected)) {
            throw '候审目录与正式数据目录或常见安装目录重叠。'
        }
    }
    Assert-NoReparsePointInPath -Path $TestRoot
    Assert-NoReparsePointInPath -Path $PackageRoot
    Assert-NoReparsePointInPath -Path $IsolatedLocalAppData
}

function Test-StartConfirmationResult {
    param([AllowEmptyString()][string]$Response)
    return [string]::Equals($Response, $script:ConfirmText, [StringComparison]::Ordinal)
}

function Write-UatRecord {
    param(
        [Parameter(Mandatory = $true)][string]$RecordPath,
        [Parameter(Mandatory = $true)][string[]]$Lines
    )
    $stamp = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ', [Globalization.CultureInfo]::InvariantCulture)
    $recordText = (@("UTC: $stamp") + $Lines) -join [Environment]::NewLine
    $recordText += [Environment]::NewLine
    [System.IO.File]::AppendAllText($RecordPath, $recordText, (New-Object System.Text.UTF8Encoding($false)))
}

function Invoke-CandidatePreflight {
    param(
        [Parameter(Mandatory = $true)][string]$InputPath,
        [Parameter(Mandatory = $true)][string]$InputKind,
        [switch]$LaunchAfterPreflight
    )
    Assert-StandardUser
    Assert-SafePrecompileTempPaths
    Assert-NoExistingInstance
    if (-not (Test-Path -LiteralPath $env:TEMP -PathType Container)) { throw 'TEMP 目录不存在。' }
    Assert-NoReparsePointInPath -Path $env:TEMP

    $root = [System.IO.Path]::GetFullPath($env:TEMP)
    $testRootPath = Join-Path $root ("ZD-WIN-UAT-PREP01-" + [Guid]::NewGuid().ToString('N'))
    $packageRoot = Join-Path $testRootPath 'candidate-package'
    $isolatedLocalAppData = Join-Path $testRootPath 'isolated-local-appdata'
    $recordPath = Join-Path $testRootPath 'UAT-RECORD.txt'
    $stagedZip = Join-Path $testRootPath 'verified-inner-candidate.zip'

    # Check the prospective paths before creating the TEMP child or writing a record.
    # TEMP can be user-configured to point inside a protected application directory.
    Assert-TestPathsSeparated -TestRoot $testRootPath -PackageRoot $packageRoot `
        -IsolatedLocalAppData $isolatedLocalAppData
    $testRoot = New-UniqueDirectory -Path $testRootPath
    [System.IO.Directory]::CreateDirectory($packageRoot) | Out-Null
    [System.IO.Directory]::CreateDirectory($isolatedLocalAppData) | Out-Null
    [System.IO.File]::WriteAllText($recordPath, "ZD-WIN-UAT-PREP01 - local-only record`r`n", [System.Text.Encoding]::UTF8)

    try {
        Assert-TestPathsSeparated -TestRoot $testRoot -PackageRoot $packageRoot -IsolatedLocalAppData $isolatedLocalAppData
        $zipInfo = Get-VerifiedInnerZip -InputPath $InputPath -InputKind $InputKind `
            -ExpectedSha256 $script:ExpectedInnerZipSha256 -OutputPath $stagedZip
        Expand-ZipSafely -ZipPath $stagedZip -Destination $packageRoot
        $programRoot = Join-Path $packageRoot 'SuperBrain'
        $verified = Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha
        Assert-TestPathsSeparated -TestRoot $testRoot -PackageRoot $packageRoot `
            -IsolatedLocalAppData $isolatedLocalAppData

        $recordLines = @(
            "Input type: $($zipInfo.Kind)",
            "Inner candidate ZIP: $($zipInfo.Name)",
            "Inner candidate ZIP SHA-256: $($zipInfo.InnerSha256)",
            "Expected source SHA: $script:ExpectedSourceSha",
            "Program directory: $programRoot",
            "Program file count verified: $($verified.FileCount)",
            "Isolated LOCALAPPDATA for child: $isolatedLocalAppData",
            'Default mode: PRECHECK ONLY; EXE was not started'
        )
        Write-UatRecord -RecordPath $recordPath -Lines $recordLines
        Write-Host "预检通过；未启动 EXE。测试目录和记录已保留：$testRoot"
        Write-Host "候审程序：$($verified.ExePath)"
        Write-Host "候审数据将写入：$(Join-Path $isolatedLocalAppData 'SuperBrain')"

        if (-not $LaunchAfterPreflight) {
            Write-Host '当前为默认只读预检模式。若经批准进行 UAT，需显式添加 -RunCandidate。'
            return [pscustomobject]@{ TestRoot = $testRoot; ExePath = $verified.ExePath; RecordPath = $recordPath; Started = $false }
        }

        Assert-NoExistingInstance
        $response = Get-StartConfirmation
        if (-not (Test-StartConfirmationResult -Response $response)) {
            Write-UatRecord -RecordPath $recordPath -Lines @('Launch decision: cancelled by user; EXE was not started')
            Write-Host "用户取消启动；没有运行 EXE。测试目录保留：$testRoot"
            return [pscustomobject]@{ TestRoot = $testRoot; ExePath = $verified.ExePath; RecordPath = $recordPath; Started = $false }
        }

        $verified = Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha
        Assert-NoExistingInstance
        $startInfo = New-Object System.Diagnostics.ProcessStartInfo
        $startInfo.FileName = $verified.ExePath
        $startInfo.WorkingDirectory = $programRoot
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $false
        $startInfo.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Normal
        foreach ($key in [Environment]::GetEnvironmentVariables('Process').Keys) {
            $startInfo.EnvironmentVariables[[string]$key] = [string][Environment]::GetEnvironmentVariable([string]$key, 'Process')
        }
        $startInfo.EnvironmentVariables['LOCALAPPDATA'] = $isolatedLocalAppData
        Write-UatRecord -RecordPath $recordPath -Lines @('Launch decision: explicitly confirmed', 'Child-only LOCALAPPDATA override: active; parent environment unchanged')
        $process = [System.Diagnostics.Process]::Start($startInfo)
        if ($null -eq $process) { throw 'Windows did not start the candidate process.' }
        try {
            $process.WaitForExit()
            $processExitCode = $process.ExitCode
            Write-UatRecord -RecordPath $recordPath -Lines @("Process exit code: $processExitCode")
        }
        finally { $process.Dispose() }
        $appDataPath = Join-Path $isolatedLocalAppData 'SuperBrain'
        $created = @()
        if (Test-Path -LiteralPath $appDataPath -PathType Container) {
            $created = @(Get-ChildItem -LiteralPath $appDataPath -File -Recurse -Force | ForEach-Object {
                (Get-RelativePathCompat -BaseDirectory $testRoot -Path $_.FullName).Replace('\', '/')
            })
        }
        Write-UatRecord -RecordPath $recordPath -Lines (@('Parent PowerShell environment was not changed', 'Files under isolated app data:') + $created)
        Write-Host "候审进程已退出。请人工检查隔离目录和记录：$testRoot"
        return [pscustomobject]@{ TestRoot = $testRoot; ExePath = $verified.ExePath; RecordPath = $recordPath; Started = $true; ExitCode = $processExitCode }
    }
    catch {
        $originalError = $_
        try {
            Write-UatRecord -RecordPath $recordPath -Lines @("Stopped safely: $($originalError.Exception.Message)")
        }
        catch {
            try {
                [Console]::Error.WriteLine("Could not append the UAT failure record; preserving the original preflight error. Record error: $($_.Exception.Message)")
            }
            catch { }
        }
        throw $originalError
    }
}

if (-not $LibraryOnly) {
    try {
        if ($PSCmdlet.ParameterSetName -eq 'Artifact') {
            $sourcePath = $GitHubArtifactZip
            $sourceKind = 'GitHubArtifact'
        }
        else {
            $sourcePath = $CandidateZip
            $sourceKind = 'InnerCandidateZip'
        }
        Invoke-CandidatePreflight -InputPath $sourcePath -InputKind $sourceKind -LaunchAfterPreflight:$RunCandidate
    }
    catch {
        [Console]::Error.WriteLine("预检停止：$($_.Exception.Message)")
        exit 1
    }
}
