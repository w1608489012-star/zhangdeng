[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$script:Passed = 0
$script:Failed = 0
$script:ScriptPath = Join-Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'candidate') 'Start-Candidate-Isolated.ps1'
. $script:ScriptPath -CandidateZip (Join-Path $env:TEMP 'not-opened.zip') -LibraryOnly
Initialize-ZipSupport

function Assert-Test {
    param([Parameter(Mandatory = $true)][string]$Name, [Parameter(Mandatory = $true)][scriptblock]$Action)
    try {
        & $Action
        $script:Passed++
        Write-Host "PASS $Name"
    }
    catch {
        $script:Failed++
        Write-Host "FAIL $Name :: $($_.Exception.Message) :: $($_.ScriptStackTrace)"
    }
}

function Assert-Throws {
    param([Parameter(Mandatory = $true)][scriptblock]$Action, [string]$ExpectedText = '')
    $threw = $false
    try { & $Action }
    catch {
        $threw = $true
        if ($ExpectedText -and $_.Exception.Message -notlike "*$ExpectedText*") { throw }
    }
    if (-not $threw) { throw 'Expected operation to stop safely, but it succeeded.' }
}

function ConvertTo-PowerShellLiteral {
    param([Parameter(Mandatory = $true)][string]$Value)
    return "'" + $Value.Replace("'", "''") + "'"
}

function Invoke-FreshWindowsPowerShell {
    param(
        [Parameter(Mandatory = $true)][string]$CommandText,
        [Parameter(Mandatory = $true)][hashtable]$EnvironmentOverrides
    )
    $powershellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $encodedCommand = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($CommandText))
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $powershellExe
    $startInfo.Arguments = "-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $encodedCommand"
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    foreach ($key in [Environment]::GetEnvironmentVariables('Process').Keys) {
        $startInfo.EnvironmentVariables[[string]$key] = [string][Environment]::GetEnvironmentVariable([string]$key, 'Process')
    }
    foreach ($key in $EnvironmentOverrides.Keys) {
        $startInfo.EnvironmentVariables[[string]$key] = [string]$EnvironmentOverrides[$key]
    }
    $child = [System.Diagnostics.Process]::Start($startInfo)
    if ($null -eq $child) { throw 'Could not start a fresh Windows PowerShell 5.1 process.' }
    try {
        $stdout = $child.StandardOutput.ReadToEnd()
        $stderr = $child.StandardError.ReadToEnd()
        $child.WaitForExit()
        return [pscustomobject]@{ ExitCode = $child.ExitCode; Stdout = $stdout; Stderr = $stderr }
    }
    finally { $child.Dispose() }
}

function Get-RecursivePathInventory {
    param([Parameter(Mandatory = $true)][string[]]$Paths)
    $items = @()
    foreach ($path in $Paths) {
        if (-not (Test-Path -LiteralPath $path -PathType Container)) { throw "Synthetic temp directory is missing: $path" }
        $items += Get-ChildItem -LiteralPath $path -Force -Recurse | ForEach-Object { $_.FullName }
    }
    return (@($items | Sort-Object -CaseSensitive) -join "`n")
}

$fixtureBase = if (Test-Path -LiteralPath 'D:\codex' -PathType Container) { 'D:\codex' } else { $PSScriptRoot }
$fixtureBaseFull = [System.IO.Path]::GetFullPath($fixtureBase)
$fixture = Join-Path $fixtureBaseFull ("ZD WIN UAT PREP01 self test " + [Guid]::NewGuid().ToString('N'))
$fixture = [System.IO.Path]::GetFullPath($fixture)
if (-not $fixture.StartsWith(($fixtureBaseFull.TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase) -or
    (Split-Path -Leaf $fixture) -notmatch '^ZD WIN UAT PREP01 self test [0-9a-f]{32}$') {
    throw 'Synthetic smoke-test fixture path failed its containment check.'
}
New-Item -ItemType Directory -Path $fixture -ErrorAction Stop | Out-Null
try {
    Assert-Test 'writes timestamped multiline UTF-8 records' {
        $recordPath = Join-Path $fixture 'synthetic UAT record.txt'
        Write-UatRecord -RecordPath $recordPath -Lines @('Synthetic first line', '合成记录：中文 UTF-8')
        $raw = [System.IO.File]::ReadAllBytes($recordPath)
        $strictUtf8 = New-Object System.Text.UTF8Encoding($false, $true)
        $content = $strictUtf8.GetString($raw).TrimStart([char]0xFEFF)
        if ($content -notmatch '(?s)^UTC: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\r?\nSynthetic first line\r?\n合成记录：中文 UTF-8\r?\n
    New-Item -ItemType Directory -Path $spaced -ErrorAction Stop | Out-Null

    Assert-Test 'fresh PowerShell refuses unsafe TEMP or TMP before any temp writes' {
        $syntheticLocal = Join-Path $fixture 'fresh process local app data'
        $official = Join-Path $syntheticLocal 'SuperBrain'
        $unsafeTemp = Join-Path $official 'unsafe TEMP'
        $unsafeTmp = Join-Path $official 'unsafe TMP'
        $safeTemp = Join-Path $fixture 'safe TEMP for fresh child'
        $safeTmp = Join-Path $fixture 'safe TMP for fresh child'
        $syntheticProgramFiles = Join-Path $fixture 'synthetic Program Files'
        $syntheticProgramFilesX86 = Join-Path $fixture 'synthetic Program Files x86'
        foreach ($path in @($syntheticLocal, $official, $unsafeTemp, $unsafeTmp, $safeTemp, $safeTmp,
                $syntheticProgramFiles, $syntheticProgramFilesX86)) {
            New-Item -ItemType Directory -Path $path -ErrorAction Stop | Out-Null
        }
        $scriptLiteral = ConvertTo-PowerShellLiteral -Value $script:ScriptPath
        $zipLiteral = ConvertTo-PowerShellLiteral -Value (Join-Path $fixture 'unused synthetic candidate.zip')
        $watchedPaths = @($official, $safeTemp, $safeTmp, $syntheticProgramFiles, $syntheticProgramFilesX86)
        $cases = @(
            [pscustomobject]@{ Name = 'TEMP and TMP'; Temp = $unsafeTemp; Tmp = $unsafeTmp; Expected = 'TEMP'; DotNetInsideOfficial = $true },
            [pscustomobject]@{ Name = 'TEMP only'; Temp = $unsafeTemp; Tmp = $safeTmp; Expected = 'TEMP'; DotNetInsideOfficial = $false },
            [pscustomobject]@{ Name = 'TMP only'; Temp = $safeTemp; Tmp = $unsafeTmp; Expected = 'TMP'; DotNetInsideOfficial = $true }
        )
        foreach ($case in $cases) {
            $before = Get-RecursivePathInventory -Paths $watchedPaths
            $commandText = '$dotnetTemp = [System.IO.Path]::GetTempPath(); [Console]::Out.WriteLine("DOTNET_TEMP=" + $dotnetTemp); & ' +
                $scriptLiteral + ' -CandidateZip ' + $zipLiteral
            $result = Invoke-FreshWindowsPowerShell -CommandText $commandText -EnvironmentOverrides @{
                LOCALAPPDATA = $syntheticLocal
                TEMP = $case.Temp
                TMP = $case.Tmp
                ProgramFiles = $syntheticProgramFiles
                'ProgramFiles(x86)' = $syntheticProgramFilesX86
            }
            if ($result.ExitCode -eq 0) { throw "Unsafe $($case.Name) was accepted by a fresh PowerShell process." }
            if ($result.Stderr -notmatch [regex]::Escape([string]$case.Expected)) {
                throw "Fresh child failed for the wrong reason in $($case.Name): $($result.Stderr)"
            }
            $dotnetMatch = [regex]::Match($result.Stdout, '(?m)^DOTNET_TEMP=(.+)$')
            if (-not $dotnetMatch.Success) { throw "Fresh child did not report .NET's actual temp path for $($case.Name)." }
            $dotnetTemp = Get-NormalizedDirectoryPath -Path $dotnetMatch.Groups[1].Value.Trim()
            if (-not (Test-PathWithinOrEqual -Path $dotnetTemp -Directory $case.Temp) -and
                -not (Test-PathWithinOrEqual -Path $dotnetTemp -Directory $case.Tmp)) {
                throw "The fresh child .NET temp directory did not match TEMP or TMP in $($case.Name): $dotnetTemp"
            }
            $dotnetIsInside = Test-PathWithinOrEqual -Path $dotnetTemp -Directory $official
            if ($dotnetIsInside -ne $case.DotNetInsideOfficial) {
                throw "Unexpected .NET temp path for $($case.Name): $dotnetTemp"
            }
            $after = Get-RecursivePathInventory -Paths $watchedPaths
            if ($after -cne $before) { throw "The $($case.Name) rejection created a file or directory under a watched temp/data path." }
            Write-Host "INFO fresh PowerShell $($case.Name): rejected before writes; .NET temp=$dotnetTemp"
        }
    }

    Assert-Test 'fresh PowerShell compiles path helper on a safe first use' {
        $safeLocal = Join-Path $fixture 'first compile local app data'
        $safeRoot = Join-Path $fixture 'first compile safe TEMP'
        $safeProgramFiles = Join-Path $fixture 'first compile Program Files'
        $safeProgramFilesX86 = Join-Path $fixture 'first compile Program Files x86'
        New-Item -ItemType Directory -Path $safeLocal -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $safeRoot -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $safeProgramFiles -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $safeProgramFilesX86 -ErrorAction Stop | Out-Null
        $scriptLiteral = ConvertTo-PowerShellLiteral -Value $script:ScriptPath
        $safeLiteral = ConvertTo-PowerShellLiteral -Value $safeRoot
        $commandText = '. ' + $scriptLiteral + ' -CandidateZip ' +
            (ConvertTo-PowerShellLiteral -Value (Join-Path $fixture 'unused synthetic candidate.zip')) +
            ' -LibraryOnly; if (''ZDUatPrepPathApi'' -as [type]) { throw ''Path type was already loaded.'' }; ' +
            'Assert-SafePrecompileTempPaths; if (''ZDUatPrepPathApi'' -as [type]) { throw ''Bootstrap unexpectedly compiled the path type.'' }; ' +
            '$actualTemp = [System.IO.Path]::GetTempPath(); $resolved = Resolve-CanonicalLongPath -Path ' + $safeLiteral + '; ' +
            '$expected = Get-NormalizedDirectoryPath -Path ' + $safeLiteral + '; ' +
            'if (-not [string]::Equals($resolved, $expected, [StringComparison]::OrdinalIgnoreCase)) { throw "Unexpected path: $resolved" }; ' +
            '[Console]::Out.WriteLine("FIRST_COMPILE_OK|" + $PSVersionTable.PSVersion.ToString() + "|" + $actualTemp)'
        $result = Invoke-FreshWindowsPowerShell -CommandText $commandText -EnvironmentOverrides @{
            LOCALAPPDATA = $safeLocal
            TEMP = $safeRoot
            TMP = $safeRoot
            ProgramFiles = $safeProgramFiles
            'ProgramFiles(x86)' = $safeProgramFilesX86
        }
        if ($result.ExitCode -ne 0) { throw "Fresh first compile failed: $($result.Stderr) $($result.Stdout)" }
        if ($result.Stdout -notmatch '(?m)^FIRST_COMPILE_OK\|5\.1\.') {
            throw "Fresh child did not prove a first-use compile under Windows PowerShell 5.1: $($result.Stdout)"
        }
        $match = [regex]::Match($result.Stdout, '(?m)^FIRST_COMPILE_OK\|[^|]+\|(.+)$')
        if (-not $match.Success -or -not (Test-PathWithinOrEqual -Path $match.Groups[1].Value.Trim() -Directory $safeRoot)) {
            throw "The successful first compile used an unexpected .NET temp path: $($result.Stdout)"
        }
        $remainingCompileFiles = @(Get-ChildItem -LiteralPath $safeRoot -File -Force -Recurse | ForEach-Object { $_.FullName })
        Write-Host "INFO fresh PowerShell first compile: $($result.Stdout.Trim()); remaining temp files=$($remainingCompileFiles.Count)"
    }

    Assert-Test 'handles paths containing spaces' {
        if (-not (Test-PathWithinOrEqual -Path (Join-Path $spaced 'candidate-package') -Directory $spaced)) {
            throw 'Space-containing path was not recognized as a child path.'
        }
        $relative = Get-RelativePathCompat -BaseDirectory $spaced -Path (Join-Path $spaced 'candidate-package\SuperBrain.exe')
        if ($relative -cne 'candidate-package\SuperBrain.exe') { throw "Unexpected relative path: $relative" }
    }

    Assert-Test 'canonicalizes short and long path spellings to the same location' {
        $longPath = Resolve-CanonicalLongPath -Path $spaced
        $shortPath = [ZDUatPrepPathApi]::GetShortPath($spaced)
        $shortCanonical = Resolve-CanonicalLongPath -Path $shortPath
        if (-not [string]::Equals($longPath, $shortCanonical, [StringComparison]::OrdinalIgnoreCase)) {
            throw "8.3 alias was not resolved consistently: $shortPath"
        }
    }

    Assert-Test 'stops safely when a package path exceeds the conservative Windows limit' {
        $longPath = Join-Path $spaced ('x' * 260)
        Assert-Throws { Assert-WindowsPathLength -Path $longPath } '候审路径过长'
    }

    Assert-Test 'keeps candidate profile distinct from the official data directory' {
        $oldTemp = $env:TEMP
        $oldLocal = $env:LOCALAPPDATA
        try {
            $env:TEMP = Join-Path $fixture 'synthetic temp'
            $env:LOCALAPPDATA = Join-Path $fixture 'synthetic local app data'
            $testRoot = Join-Path $env:TEMP 'new unique test'
            $package = Join-Path $testRoot 'candidate-package'
            $isolated = Join-Path $testRoot 'isolated-local-appdata'
            foreach ($path in @($env:TEMP, $env:LOCALAPPDATA, $testRoot, $package, $isolated)) {
                New-Item -ItemType Directory -Path $path -Force | Out-Null
            }
            Assert-TestPathsSeparated -TestRoot $testRoot -PackageRoot $package -IsolatedLocalAppData $isolated
            $official = Join-Path $env:LOCALAPPDATA 'SuperBrain'
            New-Item -ItemType Directory -Path $official -Force | Out-Null
            Assert-Throws { Assert-TestPathsSeparated -TestRoot $testRoot -PackageRoot $package -IsolatedLocalAppData $official } '重叠'
        }
        finally {
            $env:TEMP = $oldTemp
            $env:LOCALAPPDATA = $oldLocal
        }
    }

    Assert-Test 'rejects TEMP inside official data before creating test artifacts' {
        $oldTemp = $env:TEMP
        $oldLocal = $env:LOCALAPPDATA
        try {
            $env:LOCALAPPDATA = Join-Path $fixture 'precreate local app data'
            New-Item -ItemType Directory -Path $env:LOCALAPPDATA | Out-Null
            $official = Join-Path $env:LOCALAPPDATA 'SuperBrain'
            New-Item -ItemType Directory -Path $official | Out-Null
            $env:TEMP = $official
            $prospectiveRoot = Join-Path $env:TEMP ("ZD-WIN-UAT-PREP01-" + [Guid]::NewGuid().ToString('N'))
            $prospectivePackage = Join-Path $prospectiveRoot 'candidate-package'
            $prospectiveLocal = Join-Path $prospectiveRoot 'isolated-local-appdata'
            Assert-Throws {
                Assert-TestPathsSeparated -TestRoot $prospectiveRoot -PackageRoot $prospectivePackage `
                    -IsolatedLocalAppData $prospectiveLocal
            } '重叠'
            if (Test-Path -LiteralPath $prospectiveRoot) {
                throw 'The preflight created a test directory before rejecting protected TEMP.'
            }
        }
        finally {
            $env:TEMP = $oldTemp
            $env:LOCALAPPDATA = $oldLocal
        }
    }

    Assert-Test 'rejects a candidate ZIP hash mismatch' {
        Assert-Throws { Assert-Sha256 -Actual ('0' * 64) -Expected ('1' * 64) -Label 'synthetic ZIP' } 'SHA-256 不匹配'
    }

    Assert-Test 'refuses to reuse an existing directory' {
        Assert-Throws { New-UniqueDirectory -Path $spaced } '拒绝复用已存在目录'
    }

    Assert-Test 'detects the built-in Administrators SID in a token group list' {
        if (-not (Test-TokenContainsAdministratorSid -GroupSidValues @('S-1-5-32-544'))) {
            throw 'The built-in Administrators SID was not detected.'
        }
        if (Test-TokenContainsAdministratorSid -GroupSidValues @('S-1-5-11', 'S-1-5-32-545')) {
            throw 'An unrelated group SID was classified as Administrators.'
        }
    }

    $oldAdminCheck = (Get-Item Function:\Test-CurrentTokenAdministrator).ScriptBlock
    try {
        Set-Item Function:\Test-CurrentTokenAdministrator -Value { return $true }
        Assert-Test 'rejects administrator token' {
            Assert-Throws { Assert-StandardUser } '管理员令牌'
        }
    }
    finally { Set-Item Function:\Test-CurrentTokenAdministrator -Value $oldAdminCheck }

    $oldPathItemCheck = (Get-Item Function:\Get-PathItemForCheck).ScriptBlock
    $script:MockReparsePath = [System.IO.Path]::GetFullPath($spaced)
    try {
        Set-Item Function:\Get-PathItemForCheck -Value {
            param([string]$Path)
            if ([string]::Equals([System.IO.Path]::GetFullPath($Path), $script:MockReparsePath, [StringComparison]::OrdinalIgnoreCase)) {
                return [pscustomobject]@{ Attributes = [System.IO.FileAttributes]::ReparsePoint }
            }
            Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        }
        Assert-Test 'rejects a path containing a simulated reparse point' {
            Assert-Throws { Assert-NoReparsePointInPath -Path $spaced } '重解析点'
        }
    }
    finally { Set-Item Function:\Get-PathItemForCheck -Value $oldPathItemCheck }

    $oldProcessCheck = (Get-Item Function:\Get-SuperBrainProcesses).ScriptBlock
    try {
        Set-Item Function:\Get-SuperBrainProcesses -Value { @([pscustomobject]@{ Id = 4321 }) }
        Assert-Test 'stops when an existing SuperBrain process is detected' {
            Assert-Throws { Assert-NoExistingInstance } 'PID: 4321'
        }
    }
    finally { Set-Item Function:\Get-SuperBrainProcesses -Value $oldProcessCheck }

    Assert-Test 'user cancellation never confirms launch' {
        if (Test-StartConfirmationResult -Response '取消') { throw 'A non-approval response was accepted.' }
        if (Test-StartConfirmationResult -Response '') { throw 'An empty response was accepted.' }
        if (-not (Test-StartConfirmationResult -Response $script:ConfirmText)) { throw 'The explicit phrase was not recognized.' }
    }

    Assert-Test 'LOCALAPPDATA override is inherited by a child only' {
        $childLocalAppData = Join-Path $fixture 'isolated child profile'
        $parentLocalAppData = [Environment]::GetEnvironmentVariable('LOCALAPPDATA', 'Process')
        $startInfo = New-Object System.Diagnostics.ProcessStartInfo
        $startInfo.FileName = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $commandText = "[Console]::WriteLine([Environment]::GetEnvironmentVariable('LOCALAPPDATA','Process'))"
        $encodedCommand = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($commandText))
        $startInfo.Arguments = "-NoProfile -NonInteractive -EncodedCommand $encodedCommand"
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        foreach ($key in [Environment]::GetEnvironmentVariables('Process').Keys) {
            $startInfo.EnvironmentVariables[[string]$key] = [string][Environment]::GetEnvironmentVariable([string]$key, 'Process')
        }
        $startInfo.EnvironmentVariables['LOCALAPPDATA'] = $childLocalAppData
        $child = [System.Diagnostics.Process]::Start($startInfo)
        try {
            $actual = $child.StandardOutput.ReadToEnd().Trim()
            $errorText = $child.StandardError.ReadToEnd()
            $child.WaitForExit()
            if ($child.ExitCode -ne 0) { throw "Child process failed: $errorText" }
            if ($actual -cne $childLocalAppData) { throw "Child did not receive the isolated path: $actual" }
            if ([Environment]::GetEnvironmentVariable('LOCALAPPDATA', 'Process') -cne $parentLocalAppData) {
                throw 'Parent LOCALAPPDATA changed.'
            }
        }
        finally { $child.Dispose() }
    }

    $missingProgram = Join-Path $fixture 'missing-exe'
    New-Item -ItemType Directory -Path $missingProgram | Out-Null
    Assert-Test 'stops when the candidate EXE is missing' {
        Assert-Throws { Assert-ManifestAndMetadata -ProgramRoot $missingProgram -ExpectedSource $script:ExpectedSourceSha } '缺少必需文件'
    }

    Assert-Test 'rejects a ZIP traversal path' {
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'SuperBrain/../outside.txt' } '不安全路径段'
    }

    Assert-Test 'rejects a ZIP path containing a colon' {
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'SuperBrain/tzdata/Etc/GMT+1:Zone' } '绝对路径或设备路径'
    }

    Assert-Test 'rejects entries outside the candidate root' {
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'OtherRoot/outside.txt' } 'SuperBrain 根目录之外'
    }

    $sourceRoot = Join-Path $fixture 'package source'
    $programRoot = Join-Path $sourceRoot 'SuperBrain'
    New-Item -ItemType Directory -Path $programRoot -Force | Out-Null
    $exe = Join-Path $programRoot 'SuperBrain.exe'
    [System.IO.File]::WriteAllBytes($exe, [byte[]]@(1, 2, 3, 4))
    $brandIcon = Join-Path $programRoot '_internal\super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico'
    $tclResource = Join-Path $programRoot '_internal\_tcl_data\test-resource.txt'
    $tkResource = Join-Path $programRoot '_internal\_tk_data\test-resource.txt'
    $tzDataPath = Join-Path $programRoot '_internal\_tcl_data\tzdata\Etc\GMT+1'
    foreach ($path in @($brandIcon, $tclResource, $tkResource, $tzDataPath)) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $path) -Force | Out-Null
        [System.IO.File]::WriteAllBytes($path, [byte[]]@(5, 6, 7))
    }
    $metadata = @(
        "Source commit: $script:ExpectedSourceSha",
        'Source ref: refs/heads/zd-noai-candidate01',
        'Python: 3.13.17',
        'PyInstaller: 6.22.3',
        'Runner: windows-2022',
        'Workflow run: 1',
        'Run attempt: 1',
        'Build UTC: 2026-10-30T00:00:00Z',
        'Package mode: onedir candidate; not signed or runtime-validated'
    )
    [System.IO.File]::WriteAllLines((Join-Path $programRoot 'BUILD-METADATA.txt'), [string[]]$metadata, (New-Object System.Text.UTF8Encoding($false)))
    $manifestPaths = @(
        'BUILD-METADATA.txt',
        'SuperBrain.exe',
        '_internal/super_brain/assets/zhangdeng/ico/zhangdeng_windows_adaptive_dark.ico',
        '_internal/_tcl_data/test-resource.txt',
        '_internal/_tk_data/test-resource.txt',
        '_internal/_tcl_data/tzdata/Etc/GMT+1'
    )
    $manifestLines = foreach ($path in $manifestPaths) {
        $full = Join-Path $programRoot $path
        $full = $full.Replace('/', '\')
        $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $($path.Replace('/', '\'))"
    }
    [System.IO.File]::WriteAllLines((Join-Path $programRoot 'SHA256SUMS.txt'), [string[]]$manifestLines, (New-Object System.Text.UTF8Encoding($false)))

    Assert-Test 'accepts correct metadata and a complete manifest containing tzdata/Etc/GMT+1' {
        $result = Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha
        if ($result.FileCount -ne 6) { throw "Expected 6 verified files; got $($result.FileCount)." }
    }

    Assert-Test 'manifest still rejects traversal, absolute and colon paths' {
        $manifestPath = Join-Path $programRoot 'SHA256SUMS.txt'
        $validLines = [string[]][System.IO.File]::ReadAllLines($manifestPath, [System.Text.Encoding]::UTF8)
        $badPaths = @(
            [pscustomobject]@{ Path = '../outside.txt'; Expected = '不安全相对路径' },
            [pscustomobject]@{ Path = '_internal/../../outside.txt'; Expected = '不安全相对路径' },
            [pscustomobject]@{ Path = '/absolute.txt'; Expected = '不安全相对路径' },
            [pscustomobject]@{ Path = 'tzdata/Etc/GMT+1:Zone'; Expected = '格式错误的行' }
        )
        try {
            foreach ($bad in $badPaths) {
                [System.IO.File]::WriteAllLines($manifestPath, [string[]]($validLines + (('0' * 64) + '  ' + $bad.Path)), (New-Object System.Text.UTF8Encoding($false)))
                Assert-Throws { Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha } $bad.Expected
            }
        }
        finally {
            [System.IO.File]::WriteAllLines($manifestPath, $validLines, (New-Object System.Text.UTF8Encoding($false)))
        }
    }

    $innerZip = Join-Path $fixture $script:ExpectedInnerZipName
    [System.IO.Compression.ZipFile]::CreateFromDirectory($sourceRoot, $innerZip, [System.IO.Compression.CompressionLevel]::Optimal, $false)
    $innerHash = (Get-FileHash -LiteralPath $innerZip -Algorithm SHA256).Hash.ToLowerInvariant()

    $wrongStaged = Join-Path $fixture 'wrong hash staged.zip'
    Assert-Test 'rejects the actual inner ZIP before staging when its expected hash differs' {
        Assert-Throws {
            Get-VerifiedInnerZip -InputPath $innerZip -InputKind InnerCandidateZip `
                -ExpectedSha256 ('0' * 64) -OutputPath $wrongStaged
        } 'SHA-256 不匹配'
        if (Test-Path -LiteralPath $wrongStaged) { throw 'Hash mismatch created a staged ZIP.' }
    }

    $directStaged = Join-Path $fixture 'direct staged.zip'
    Assert-Test 'verifies and stages an inner candidate ZIP distinctly' {
        $info = Get-VerifiedInnerZip -InputPath $innerZip -InputKind InnerCandidateZip -ExpectedSha256 $innerHash -OutputPath $directStaged
        if ($info.Kind -cne '内部候审 ZIP' -or $info.InnerSha256 -cne $innerHash) { throw 'Inner ZIP identity was mislabeled.' }
    }

    $outerZip = Join-Path $fixture 'GitHub Artifact download wrapper.zip'
    $archive = [System.IO.Compression.ZipFile]::Open($outerZip, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $innerZip, $script:ExpectedInnerZipName, [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
        $sidecarEntry = $archive.CreateEntry("$($script:ExpectedInnerZipName).sha256")
        $writer = New-Object System.IO.StreamWriter($sidecarEntry.Open(), [System.Text.Encoding]::ASCII)
        try { $writer.Write("$innerHash  $($script:ExpectedInnerZipName)`n") }
        finally { $writer.Dispose() }
    }
    finally { $archive.Dispose() }

    $outerStaged = Join-Path $fixture 'outer staged.zip'
    Assert-Test 'distinguishes GitHub Artifact wrapper from the inner candidate ZIP' {
        $info = Get-VerifiedInnerZip -InputPath $outerZip -InputKind GitHubArtifact -ExpectedSha256 $innerHash -OutputPath $outerStaged
        if ($info.Kind -cne 'GitHub Artifact 外层下载包' -or $info.InnerSha256 -cne $innerHash) { throw 'Artifact wrapper and inner ZIP were conflated.' }
    }

    $expanded = Join-Path $fixture 'expanded path with spaces'
    Assert-Test 'safely extracts the verified candidate into a path containing spaces' {
        Expand-ZipSafely -ZipPath $directStaged -Destination $expanded
        $program = Join-Path $expanded 'SuperBrain'
        $result = Assert-ManifestAndMetadata -ProgramRoot $program -ExpectedSource $script:ExpectedSourceSha
        if ($result.FileCount -ne 6) { throw 'Extracted manifest count was incorrect.' }
    }

    Write-Host "RESULT: $script:Passed passed; $script:Failed failed. No candidate EXE was run."
}
finally {
    if (Test-Path -LiteralPath $fixture) {
        $resolvedFixture = (Resolve-Path -LiteralPath $fixture).Path
        if (-not $resolvedFixture.StartsWith(($fixtureBaseFull.TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase) -or
            (Split-Path -Leaf $resolvedFixture) -notmatch '^ZD WIN UAT PREP01 self test [0-9a-f]{32}$') {
            throw 'Refusing to clean a path outside the synthetic smoke-test fixture.'
        }
        Remove-Item -LiteralPath $resolvedFixture -Recurse -Force
    }
}

if ($script:Failed -gt 0) { exit 1 }
) {
            throw "Record timestamp, line breaks, or UTF-8 content was incorrect: $content"
        }
    }

    Assert-Test 'writes synthetic exception records with the original reason' {
        $recordPath = Join-Path $fixture 'synthetic UAT record.txt'
        Write-UatRecord -RecordPath $recordPath -Lines @('Stopped safely: SYNTHETIC_PREFLIGHT_FAILURE', '合成异常说明')
        $content = [System.IO.File]::ReadAllText($recordPath, [System.Text.Encoding]::UTF8)
        if ($content -notmatch 'Stopped safely: SYNTHETIC_PREFLIGHT_FAILURE' -or $content -notmatch '合成异常说明') {
            throw 'The synthetic failure reason was not preserved in the UTF-8 record.'
        }
    }

    Assert-Test 'preserves the original preflight error when failure-record writing also fails' {
        $oldTemp = $env:TEMP
        $oldTmp = $env:TMP
        $oldLocal = $env:LOCALAPPDATA
        $syntheticTemp = Join-Path $fixture 'synthetic failure temp'
        $syntheticLocal = Join-Path $fixture 'synthetic failure local app data'
        New-Item -ItemType Directory -Path $syntheticTemp -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $syntheticLocal -ErrorAction Stop | Out-Null
        $originalFunctions = @{}
        foreach ($name in @('Assert-StandardUser', 'Assert-SafePrecompileTempPaths', 'Assert-NoExistingInstance', 'Get-VerifiedInnerZip', 'Write-UatRecord')) {
            $originalFunctions[$name] = (Get-Item "Function:\$name").ScriptBlock
        }
        try {
            $env:TEMP = $syntheticTemp
            $env:TMP = $syntheticTemp
            $env:LOCALAPPDATA = $syntheticLocal
            Set-Item Function:\Assert-StandardUser -Value { }
            Set-Item Function:\Assert-SafePrecompileTempPaths -Value { }
            Set-Item Function:\Assert-NoExistingInstance -Value { }
            Set-Item Function:\Get-VerifiedInnerZip -Value { throw 'SYNTHETIC_PREFLIGHT_FAILURE' }
            Set-Item Function:\Write-UatRecord -Value { throw 'SYNTHETIC_RECORD_WRITE_FAILURE' }
            $observed = ''
            try {
                Invoke-CandidatePreflight -InputPath (Join-Path $fixture 'unused synthetic input.zip') -InputKind InnerCandidateZip
            }
            catch { $observed = $_.Exception.Message }
            if ($observed -notlike '*SYNTHETIC_PREFLIGHT_FAILURE*' -or $observed -like '*SYNTHETIC_RECORD_WRITE_FAILURE*') {
                throw "The original preflight error was masked: $observed"
            }
        }
        finally {
            foreach ($name in $originalFunctions.Keys) { Set-Item "Function:\$name" -Value $originalFunctions[$name] }
            $env:TEMP = $oldTemp
            $env:TMP = $oldTmp
            $env:LOCALAPPDATA = $oldLocal
        }
    }

    $spaced = Join-Path $fixture 'candidate path with spaces'
    New-Item -ItemType Directory -Path $spaced -ErrorAction Stop | Out-Null

    Assert-Test 'fresh PowerShell refuses unsafe TEMP or TMP before any temp writes' {
        $syntheticLocal = Join-Path $fixture 'fresh process local app data'
        $official = Join-Path $syntheticLocal 'SuperBrain'
        $unsafeTemp = Join-Path $official 'unsafe TEMP'
        $unsafeTmp = Join-Path $official 'unsafe TMP'
        $safeTemp = Join-Path $fixture 'safe TEMP for fresh child'
        $safeTmp = Join-Path $fixture 'safe TMP for fresh child'
        $syntheticProgramFiles = Join-Path $fixture 'synthetic Program Files'
        $syntheticProgramFilesX86 = Join-Path $fixture 'synthetic Program Files x86'
        foreach ($path in @($syntheticLocal, $official, $unsafeTemp, $unsafeTmp, $safeTemp, $safeTmp,
                $syntheticProgramFiles, $syntheticProgramFilesX86)) {
            New-Item -ItemType Directory -Path $path -ErrorAction Stop | Out-Null
        }
        $scriptLiteral = ConvertTo-PowerShellLiteral -Value $script:ScriptPath
        $zipLiteral = ConvertTo-PowerShellLiteral -Value (Join-Path $fixture 'unused synthetic candidate.zip')
        $watchedPaths = @($official, $safeTemp, $safeTmp, $syntheticProgramFiles, $syntheticProgramFilesX86)
        $cases = @(
            [pscustomobject]@{ Name = 'TEMP and TMP'; Temp = $unsafeTemp; Tmp = $unsafeTmp; Expected = 'TEMP'; DotNetInsideOfficial = $true },
            [pscustomobject]@{ Name = 'TEMP only'; Temp = $unsafeTemp; Tmp = $safeTmp; Expected = 'TEMP'; DotNetInsideOfficial = $false },
            [pscustomobject]@{ Name = 'TMP only'; Temp = $safeTemp; Tmp = $unsafeTmp; Expected = 'TMP'; DotNetInsideOfficial = $true }
        )
        foreach ($case in $cases) {
            $before = Get-RecursivePathInventory -Paths $watchedPaths
            $commandText = '$dotnetTemp = [System.IO.Path]::GetTempPath(); [Console]::Out.WriteLine("DOTNET_TEMP=" + $dotnetTemp); & ' +
                $scriptLiteral + ' -CandidateZip ' + $zipLiteral
            $result = Invoke-FreshWindowsPowerShell -CommandText $commandText -EnvironmentOverrides @{
                LOCALAPPDATA = $syntheticLocal
                TEMP = $case.Temp
                TMP = $case.Tmp
                ProgramFiles = $syntheticProgramFiles
                'ProgramFiles(x86)' = $syntheticProgramFilesX86
            }
            if ($result.ExitCode -eq 0) { throw "Unsafe $($case.Name) was accepted by a fresh PowerShell process." }
            if ($result.Stderr -notmatch [regex]::Escape([string]$case.Expected)) {
                throw "Fresh child failed for the wrong reason in $($case.Name): $($result.Stderr)"
            }
            $dotnetMatch = [regex]::Match($result.Stdout, '(?m)^DOTNET_TEMP=(.+)$')
            if (-not $dotnetMatch.Success) { throw "Fresh child did not report .NET's actual temp path for $($case.Name)." }
            $dotnetTemp = Get-NormalizedDirectoryPath -Path $dotnetMatch.Groups[1].Value.Trim()
            if (-not (Test-PathWithinOrEqual -Path $dotnetTemp -Directory $case.Temp) -and
                -not (Test-PathWithinOrEqual -Path $dotnetTemp -Directory $case.Tmp)) {
                throw "The fresh child .NET temp directory did not match TEMP or TMP in $($case.Name): $dotnetTemp"
            }
            $dotnetIsInside = Test-PathWithinOrEqual -Path $dotnetTemp -Directory $official
            if ($dotnetIsInside -ne $case.DotNetInsideOfficial) {
                throw "Unexpected .NET temp path for $($case.Name): $dotnetTemp"
            }
            $after = Get-RecursivePathInventory -Paths $watchedPaths
            if ($after -cne $before) { throw "The $($case.Name) rejection created a file or directory under a watched temp/data path." }
            Write-Host "INFO fresh PowerShell $($case.Name): rejected before writes; .NET temp=$dotnetTemp"
        }
    }

    Assert-Test 'fresh PowerShell compiles path helper on a safe first use' {
        $safeLocal = Join-Path $fixture 'first compile local app data'
        $safeRoot = Join-Path $fixture 'first compile safe TEMP'
        $safeProgramFiles = Join-Path $fixture 'first compile Program Files'
        $safeProgramFilesX86 = Join-Path $fixture 'first compile Program Files x86'
        New-Item -ItemType Directory -Path $safeLocal -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $safeRoot -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $safeProgramFiles -ErrorAction Stop | Out-Null
        New-Item -ItemType Directory -Path $safeProgramFilesX86 -ErrorAction Stop | Out-Null
        $scriptLiteral = ConvertTo-PowerShellLiteral -Value $script:ScriptPath
        $safeLiteral = ConvertTo-PowerShellLiteral -Value $safeRoot
        $commandText = '. ' + $scriptLiteral + ' -CandidateZip ' +
            (ConvertTo-PowerShellLiteral -Value (Join-Path $fixture 'unused synthetic candidate.zip')) +
            ' -LibraryOnly; if (''ZDUatPrepPathApi'' -as [type]) { throw ''Path type was already loaded.'' }; ' +
            'Assert-SafePrecompileTempPaths; if (''ZDUatPrepPathApi'' -as [type]) { throw ''Bootstrap unexpectedly compiled the path type.'' }; ' +
            '$actualTemp = [System.IO.Path]::GetTempPath(); $resolved = Resolve-CanonicalLongPath -Path ' + $safeLiteral + '; ' +
            '$expected = Get-NormalizedDirectoryPath -Path ' + $safeLiteral + '; ' +
            'if (-not [string]::Equals($resolved, $expected, [StringComparison]::OrdinalIgnoreCase)) { throw "Unexpected path: $resolved" }; ' +
            '[Console]::Out.WriteLine("FIRST_COMPILE_OK|" + $PSVersionTable.PSVersion.ToString() + "|" + $actualTemp)'
        $result = Invoke-FreshWindowsPowerShell -CommandText $commandText -EnvironmentOverrides @{
            LOCALAPPDATA = $safeLocal
            TEMP = $safeRoot
            TMP = $safeRoot
            ProgramFiles = $safeProgramFiles
            'ProgramFiles(x86)' = $safeProgramFilesX86
        }
        if ($result.ExitCode -ne 0) { throw "Fresh first compile failed: $($result.Stderr) $($result.Stdout)" }
        if ($result.Stdout -notmatch '(?m)^FIRST_COMPILE_OK\|5\.1\.') {
            throw "Fresh child did not prove a first-use compile under Windows PowerShell 5.1: $($result.Stdout)"
        }
        $match = [regex]::Match($result.Stdout, '(?m)^FIRST_COMPILE_OK\|[^|]+\|(.+)$')
        if (-not $match.Success -or -not (Test-PathWithinOrEqual -Path $match.Groups[1].Value.Trim() -Directory $safeRoot)) {
            throw "The successful first compile used an unexpected .NET temp path: $($result.Stdout)"
        }
        $remainingCompileFiles = @(Get-ChildItem -LiteralPath $safeRoot -File -Force -Recurse | ForEach-Object { $_.FullName })
        Write-Host "INFO fresh PowerShell first compile: $($result.Stdout.Trim()); remaining temp files=$($remainingCompileFiles.Count)"
    }

    Assert-Test 'handles paths containing spaces' {
        if (-not (Test-PathWithinOrEqual -Path (Join-Path $spaced 'candidate-package') -Directory $spaced)) {
            throw 'Space-containing path was not recognized as a child path.'
        }
        $relative = Get-RelativePathCompat -BaseDirectory $spaced -Path (Join-Path $spaced 'candidate-package\SuperBrain.exe')
        if ($relative -cne 'candidate-package\SuperBrain.exe') { throw "Unexpected relative path: $relative" }
    }

    Assert-Test 'canonicalizes short and long path spellings to the same location' {
        $longPath = Resolve-CanonicalLongPath -Path $spaced
        $shortPath = [ZDUatPrepPathApi]::GetShortPath($spaced)
        $shortCanonical = Resolve-CanonicalLongPath -Path $shortPath
        if (-not [string]::Equals($longPath, $shortCanonical, [StringComparison]::OrdinalIgnoreCase)) {
            throw "8.3 alias was not resolved consistently: $shortPath"
        }
    }

    Assert-Test 'stops safely when a package path exceeds the conservative Windows limit' {
        $longPath = Join-Path $spaced ('x' * 260)
        Assert-Throws { Assert-WindowsPathLength -Path $longPath } '候审路径过长'
    }

    Assert-Test 'keeps candidate profile distinct from the official data directory' {
        $oldTemp = $env:TEMP
        $oldLocal = $env:LOCALAPPDATA
        try {
            $env:TEMP = Join-Path $fixture 'synthetic temp'
            $env:LOCALAPPDATA = Join-Path $fixture 'synthetic local app data'
            $testRoot = Join-Path $env:TEMP 'new unique test'
            $package = Join-Path $testRoot 'candidate-package'
            $isolated = Join-Path $testRoot 'isolated-local-appdata'
            foreach ($path in @($env:TEMP, $env:LOCALAPPDATA, $testRoot, $package, $isolated)) {
                New-Item -ItemType Directory -Path $path -Force | Out-Null
            }
            Assert-TestPathsSeparated -TestRoot $testRoot -PackageRoot $package -IsolatedLocalAppData $isolated
            $official = Join-Path $env:LOCALAPPDATA 'SuperBrain'
            New-Item -ItemType Directory -Path $official -Force | Out-Null
            Assert-Throws { Assert-TestPathsSeparated -TestRoot $testRoot -PackageRoot $package -IsolatedLocalAppData $official } '重叠'
        }
        finally {
            $env:TEMP = $oldTemp
            $env:LOCALAPPDATA = $oldLocal
        }
    }

    Assert-Test 'rejects TEMP inside official data before creating test artifacts' {
        $oldTemp = $env:TEMP
        $oldLocal = $env:LOCALAPPDATA
        try {
            $env:LOCALAPPDATA = Join-Path $fixture 'precreate local app data'
            New-Item -ItemType Directory -Path $env:LOCALAPPDATA | Out-Null
            $official = Join-Path $env:LOCALAPPDATA 'SuperBrain'
            New-Item -ItemType Directory -Path $official | Out-Null
            $env:TEMP = $official
            $prospectiveRoot = Join-Path $env:TEMP ("ZD-WIN-UAT-PREP01-" + [Guid]::NewGuid().ToString('N'))
            $prospectivePackage = Join-Path $prospectiveRoot 'candidate-package'
            $prospectiveLocal = Join-Path $prospectiveRoot 'isolated-local-appdata'
            Assert-Throws {
                Assert-TestPathsSeparated -TestRoot $prospectiveRoot -PackageRoot $prospectivePackage `
                    -IsolatedLocalAppData $prospectiveLocal
            } '重叠'
            if (Test-Path -LiteralPath $prospectiveRoot) {
                throw 'The preflight created a test directory before rejecting protected TEMP.'
            }
        }
        finally {
            $env:TEMP = $oldTemp
            $env:LOCALAPPDATA = $oldLocal
        }
    }

    Assert-Test 'rejects a candidate ZIP hash mismatch' {
        Assert-Throws { Assert-Sha256 -Actual ('0' * 64) -Expected ('1' * 64) -Label 'synthetic ZIP' } 'SHA-256 不匹配'
    }

    Assert-Test 'refuses to reuse an existing directory' {
        Assert-Throws { New-UniqueDirectory -Path $spaced } '拒绝复用已存在目录'
    }

    Assert-Test 'detects the built-in Administrators SID in a token group list' {
        if (-not (Test-TokenContainsAdministratorSid -GroupSidValues @('S-1-5-32-544'))) {
            throw 'The built-in Administrators SID was not detected.'
        }
        if (Test-TokenContainsAdministratorSid -GroupSidValues @('S-1-5-11', 'S-1-5-32-545')) {
            throw 'An unrelated group SID was classified as Administrators.'
        }
    }

    $oldAdminCheck = (Get-Item Function:\Test-CurrentTokenAdministrator).ScriptBlock
    try {
        Set-Item Function:\Test-CurrentTokenAdministrator -Value { return $true }
        Assert-Test 'rejects administrator token' {
            Assert-Throws { Assert-StandardUser } '管理员令牌'
        }
    }
    finally { Set-Item Function:\Test-CurrentTokenAdministrator -Value $oldAdminCheck }

    $oldPathItemCheck = (Get-Item Function:\Get-PathItemForCheck).ScriptBlock
    $script:MockReparsePath = [System.IO.Path]::GetFullPath($spaced)
    try {
        Set-Item Function:\Get-PathItemForCheck -Value {
            param([string]$Path)
            if ([string]::Equals([System.IO.Path]::GetFullPath($Path), $script:MockReparsePath, [StringComparison]::OrdinalIgnoreCase)) {
                return [pscustomobject]@{ Attributes = [System.IO.FileAttributes]::ReparsePoint }
            }
            Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        }
        Assert-Test 'rejects a path containing a simulated reparse point' {
            Assert-Throws { Assert-NoReparsePointInPath -Path $spaced } '重解析点'
        }
    }
    finally { Set-Item Function:\Get-PathItemForCheck -Value $oldPathItemCheck }

    $oldProcessCheck = (Get-Item Function:\Get-SuperBrainProcesses).ScriptBlock
    try {
        Set-Item Function:\Get-SuperBrainProcesses -Value { @([pscustomobject]@{ Id = 4321 }) }
        Assert-Test 'stops when an existing SuperBrain process is detected' {
            Assert-Throws { Assert-NoExistingInstance } 'PID: 4321'
        }
    }
    finally { Set-Item Function:\Get-SuperBrainProcesses -Value $oldProcessCheck }

    Assert-Test 'user cancellation never confirms launch' {
        if (Test-StartConfirmationResult -Response '取消') { throw 'A non-approval response was accepted.' }
        if (Test-StartConfirmationResult -Response '') { throw 'An empty response was accepted.' }
        if (-not (Test-StartConfirmationResult -Response $script:ConfirmText)) { throw 'The explicit phrase was not recognized.' }
    }

    Assert-Test 'LOCALAPPDATA override is inherited by a child only' {
        $childLocalAppData = Join-Path $fixture 'isolated child profile'
        $parentLocalAppData = [Environment]::GetEnvironmentVariable('LOCALAPPDATA', 'Process')
        $startInfo = New-Object System.Diagnostics.ProcessStartInfo
        $startInfo.FileName = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $commandText = "[Console]::WriteLine([Environment]::GetEnvironmentVariable('LOCALAPPDATA','Process'))"
        $encodedCommand = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($commandText))
        $startInfo.Arguments = "-NoProfile -NonInteractive -EncodedCommand $encodedCommand"
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        foreach ($key in [Environment]::GetEnvironmentVariables('Process').Keys) {
            $startInfo.EnvironmentVariables[[string]$key] = [string][Environment]::GetEnvironmentVariable([string]$key, 'Process')
        }
        $startInfo.EnvironmentVariables['LOCALAPPDATA'] = $childLocalAppData
        $child = [System.Diagnostics.Process]::Start($startInfo)
        try {
            $actual = $child.StandardOutput.ReadToEnd().Trim()
            $errorText = $child.StandardError.ReadToEnd()
            $child.WaitForExit()
            if ($child.ExitCode -ne 0) { throw "Child process failed: $errorText" }
            if ($actual -cne $childLocalAppData) { throw "Child did not receive the isolated path: $actual" }
            if ([Environment]::GetEnvironmentVariable('LOCALAPPDATA', 'Process') -cne $parentLocalAppData) {
                throw 'Parent LOCALAPPDATA changed.'
            }
        }
        finally { $child.Dispose() }
    }

    $missingProgram = Join-Path $fixture 'missing-exe'
    New-Item -ItemType Directory -Path $missingProgram | Out-Null
    Assert-Test 'stops when the candidate EXE is missing' {
        Assert-Throws { Assert-ManifestAndMetadata -ProgramRoot $missingProgram -ExpectedSource $script:ExpectedSourceSha } '缺少必需文件'
    }

    Assert-Test 'rejects a ZIP traversal path' {
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'SuperBrain/../outside.txt' } '不安全路径段'
    }

    Assert-Test 'rejects a ZIP path containing a colon' {
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'SuperBrain/tzdata/Etc/GMT+1:Zone' } '绝对路径或设备路径'
    }

    Assert-Test 'rejects entries outside the candidate root' {
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'OtherRoot/outside.txt' } 'SuperBrain 根目录之外'
    }

    $sourceRoot = Join-Path $fixture 'package source'
    $programRoot = Join-Path $sourceRoot 'SuperBrain'
    New-Item -ItemType Directory -Path $programRoot -Force | Out-Null
    $exe = Join-Path $programRoot 'SuperBrain.exe'
    [System.IO.File]::WriteAllBytes($exe, [byte[]]@(1, 2, 3, 4))
    $brandIcon = Join-Path $programRoot '_internal\super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico'
    $tclResource = Join-Path $programRoot '_internal\_tcl_data\test-resource.txt'
    $tkResource = Join-Path $programRoot '_internal\_tk_data\test-resource.txt'
    $tzDataPath = Join-Path $programRoot '_internal\_tcl_data\tzdata\Etc\GMT+1'
    foreach ($path in @($brandIcon, $tclResource, $tkResource, $tzDataPath)) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $path) -Force | Out-Null
        [System.IO.File]::WriteAllBytes($path, [byte[]]@(5, 6, 7))
    }
    $metadata = @(
        "Source commit: $script:ExpectedSourceSha",
        'Source ref: refs/heads/zd-noai-candidate01',
        'Python: 3.13.17',
        'PyInstaller: 6.22.3',
        'Runner: windows-2022',
        'Workflow run: 1',
        'Run attempt: 1',
        'Build UTC: 2026-10-30T00:00:00Z',
        'Package mode: onedir candidate; not signed or runtime-validated'
    )
    [System.IO.File]::WriteAllLines((Join-Path $programRoot 'BUILD-METADATA.txt'), [string[]]$metadata, (New-Object System.Text.UTF8Encoding($false)))
    $manifestPaths = @(
        'BUILD-METADATA.txt',
        'SuperBrain.exe',
        '_internal/super_brain/assets/zhangdeng/ico/zhangdeng_windows_adaptive_dark.ico',
        '_internal/_tcl_data/test-resource.txt',
        '_internal/_tk_data/test-resource.txt',
        '_internal/_tcl_data/tzdata/Etc/GMT+1'
    )
    $manifestLines = foreach ($path in $manifestPaths) {
        $full = Join-Path $programRoot $path
        $full = $full.Replace('/', '\')
        $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $($path.Replace('/', '\'))"
    }
    [System.IO.File]::WriteAllLines((Join-Path $programRoot 'SHA256SUMS.txt'), [string[]]$manifestLines, (New-Object System.Text.UTF8Encoding($false)))

    Assert-Test 'accepts correct metadata and a complete manifest containing tzdata/Etc/GMT+1' {
        $result = Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha
        if ($result.FileCount -ne 6) { throw "Expected 6 verified files; got $($result.FileCount)." }
    }

    Assert-Test 'manifest still rejects traversal, absolute and colon paths' {
        $manifestPath = Join-Path $programRoot 'SHA256SUMS.txt'
        $validLines = [string[]][System.IO.File]::ReadAllLines($manifestPath, [System.Text.Encoding]::UTF8)
        $badPaths = @(
            [pscustomobject]@{ Path = '../outside.txt'; Expected = '不安全相对路径' },
            [pscustomobject]@{ Path = '_internal/../../outside.txt'; Expected = '不安全相对路径' },
            [pscustomobject]@{ Path = '/absolute.txt'; Expected = '不安全相对路径' },
            [pscustomobject]@{ Path = 'tzdata/Etc/GMT+1:Zone'; Expected = '格式错误的行' }
        )
        try {
            foreach ($bad in $badPaths) {
                [System.IO.File]::WriteAllLines($manifestPath, [string[]]($validLines + (('0' * 64) + '  ' + $bad.Path)), (New-Object System.Text.UTF8Encoding($false)))
                Assert-Throws { Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha } $bad.Expected
            }
        }
        finally {
            [System.IO.File]::WriteAllLines($manifestPath, $validLines, (New-Object System.Text.UTF8Encoding($false)))
        }
    }

    $innerZip = Join-Path $fixture $script:ExpectedInnerZipName
    [System.IO.Compression.ZipFile]::CreateFromDirectory($sourceRoot, $innerZip, [System.IO.Compression.CompressionLevel]::Optimal, $false)
    $innerHash = (Get-FileHash -LiteralPath $innerZip -Algorithm SHA256).Hash.ToLowerInvariant()

    $wrongStaged = Join-Path $fixture 'wrong hash staged.zip'
    Assert-Test 'rejects the actual inner ZIP before staging when its expected hash differs' {
        Assert-Throws {
            Get-VerifiedInnerZip -InputPath $innerZip -InputKind InnerCandidateZip `
                -ExpectedSha256 ('0' * 64) -OutputPath $wrongStaged
        } 'SHA-256 不匹配'
        if (Test-Path -LiteralPath $wrongStaged) { throw 'Hash mismatch created a staged ZIP.' }
    }

    $directStaged = Join-Path $fixture 'direct staged.zip'
    Assert-Test 'verifies and stages an inner candidate ZIP distinctly' {
        $info = Get-VerifiedInnerZip -InputPath $innerZip -InputKind InnerCandidateZip -ExpectedSha256 $innerHash -OutputPath $directStaged
        if ($info.Kind -cne '内部候审 ZIP' -or $info.InnerSha256 -cne $innerHash) { throw 'Inner ZIP identity was mislabeled.' }
    }

    $outerZip = Join-Path $fixture 'GitHub Artifact download wrapper.zip'
    $archive = [System.IO.Compression.ZipFile]::Open($outerZip, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $innerZip, $script:ExpectedInnerZipName, [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
        $sidecarEntry = $archive.CreateEntry("$($script:ExpectedInnerZipName).sha256")
        $writer = New-Object System.IO.StreamWriter($sidecarEntry.Open(), [System.Text.Encoding]::ASCII)
        try { $writer.Write("$innerHash  $($script:ExpectedInnerZipName)`n") }
        finally { $writer.Dispose() }
    }
    finally { $archive.Dispose() }

    $outerStaged = Join-Path $fixture 'outer staged.zip'
    Assert-Test 'distinguishes GitHub Artifact wrapper from the inner candidate ZIP' {
        $info = Get-VerifiedInnerZip -InputPath $outerZip -InputKind GitHubArtifact -ExpectedSha256 $innerHash -OutputPath $outerStaged
        if ($info.Kind -cne 'GitHub Artifact 外层下载包' -or $info.InnerSha256 -cne $innerHash) { throw 'Artifact wrapper and inner ZIP were conflated.' }
    }

    $expanded = Join-Path $fixture 'expanded path with spaces'
    Assert-Test 'safely extracts the verified candidate into a path containing spaces' {
        Expand-ZipSafely -ZipPath $directStaged -Destination $expanded
        $program = Join-Path $expanded 'SuperBrain'
        $result = Assert-ManifestAndMetadata -ProgramRoot $program -ExpectedSource $script:ExpectedSourceSha
        if ($result.FileCount -ne 6) { throw 'Extracted manifest count was incorrect.' }
    }

    Write-Host "RESULT: $script:Passed passed; $script:Failed failed. No candidate EXE was run."
}
finally {
    if (Test-Path -LiteralPath $fixture) {
        $resolvedFixture = (Resolve-Path -LiteralPath $fixture).Path
        if (-not $resolvedFixture.StartsWith(($fixtureBaseFull.TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase) -or
            (Split-Path -Leaf $resolvedFixture) -notmatch '^ZD WIN UAT PREP01 self test [0-9a-f]{32}$') {
            throw 'Refusing to clean a path outside the synthetic smoke-test fixture.'
        }
        Remove-Item -LiteralPath $resolvedFixture -Recurse -Force
    }
}

if ($script:Failed -gt 0) { exit 1 }
