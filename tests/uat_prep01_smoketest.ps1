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
    $spaced = Join-Path $fixture 'candidate path with spaces'
    New-Item -ItemType Directory -Path $spaced -ErrorAction Stop | Out-Null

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
        Assert-Throws { Get-SafeZipRelativePath -EntryName 'SuperBrain/../../outside.txt' } '不安全路径段'
    }

    $sourceRoot = Join-Path $fixture 'package source'
    $programRoot = Join-Path $sourceRoot 'SuperBrain'
    New-Item -ItemType Directory -Path $programRoot -Force | Out-Null
    $exe = Join-Path $programRoot 'SuperBrain.exe'
    [System.IO.File]::WriteAllBytes($exe, [byte[]]@(1, 2, 3, 4))
    $brandIcon = Join-Path $programRoot '_internal\super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico'
    $tclResource = Join-Path $programRoot '_internal\_tcl_data\test-resource.txt'
    $tkResource = Join-Path $programRoot '_internal\_tk_data\test-resource.txt'
    foreach ($path in @($brandIcon, $tclResource, $tkResource)) {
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
        '_internal/_tk_data/test-resource.txt'
    )
    $manifestLines = foreach ($path in $manifestPaths) {
        $full = Join-Path $programRoot $path
        $full = $full.Replace('/', '\')
        $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $($path.Replace('/', '\'))"
    }
    [System.IO.File]::WriteAllLines((Join-Path $programRoot 'SHA256SUMS.txt'), [string[]]$manifestLines, (New-Object System.Text.UTF8Encoding($false)))

    Assert-Test 'accepts correct metadata and a complete per-file manifest in a spaced path' {
        $result = Assert-ManifestAndMetadata -ProgramRoot $programRoot -ExpectedSource $script:ExpectedSourceSha
        if ($result.FileCount -ne 5) { throw "Expected 5 verified files; got $($result.FileCount)." }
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
        if ($result.FileCount -ne 5) { throw 'Extracted manifest count was incorrect.' }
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
