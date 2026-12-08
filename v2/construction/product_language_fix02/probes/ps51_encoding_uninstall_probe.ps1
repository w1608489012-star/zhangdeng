param(
    [Parameter(Mandatory = $true)][string]$RepoRoot
)

$ErrorActionPreference = 'Stop'
$RepoRoot = [IO.Path]::GetFullPath($RepoRoot)
$evidenceRoot = Join-Path $RepoRoot 'v2/construction/product_language_fix02/evidence'
$scratchRoot = Join-Path 'D:\codex' ('plf02-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $scratchRoot
$ps51 = (Get-Command powershell.exe -ErrorAction Stop).Source
$ps51Version = (& $ps51 -NoProfile -NonInteractive -Command '$PSVersionTable.PSVersion.ToString()').Trim()
if (-not $ps51Version.StartsWith('5.1.')) { throw "Expected Windows PowerShell 5.1, got $ps51Version" }
$installScript = Join-Path $RepoRoot 'packaging/windows/v2/Install-V2.ps1'
$uninstallScript = Join-Path $RepoRoot 'packaging/windows/v2/Uninstall-V2.ps1'
$buildScript = Join-Path $RepoRoot 'packaging/windows/v2/build_v2_package.ps1'

function Get-Ps51ParseResult([string]$Path, [bool]$RequireConfirmationPhrase = $false) {
    $phraseRequiredText = if ($RequireConfirmationPhrase) { '$true' } else { '$false' }
    $phraseBase64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('确认卸载掌灯'))
    $code = @"
`$tokens = `$null
`$errors = `$null
[System.Management.Automation.Language.Parser]::ParseFile('$($Path.Replace("'", "''"))', [ref]`$tokens, [ref]`$errors) | Out-Null
`$source = [IO.File]::ReadAllText('$($Path.Replace("'", "''"))', [Text.Encoding]::UTF8)
`$phrase = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('$phraseBase64'))
`$phraseMatches = `$source.Contains(`$phrase)
`$phraseRequired = $phraseRequiredText
@{ path = '$($Path.Replace("'", "''"))'; parserErrors = `$errors.Count; confirmationPhraseReadable = `$phraseMatches; confirmationPhraseRequired = `$phraseRequired } | ConvertTo-Json -Compress
if (`$errors.Count -ne 0 -or (`$phraseRequired -and -not `$phraseMatches)) { exit 31 }
"@
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($code))
    $output = & $ps51 -NoProfile -NonInteractive -EncodedCommand $encoded 2>&1 | Out-String
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) { throw "Windows PowerShell 5.1 parse check failed for $Path (exit $exitCode): $output" }
    return ($output.Trim() | ConvertFrom-Json)
}

$installBytes = [IO.File]::ReadAllBytes($installScript)
$uninstallBytes = [IO.File]::ReadAllBytes($uninstallScript)
if (($installBytes[0] -ne 0xEF) -or ($installBytes[1] -ne 0xBB) -or ($installBytes[2] -ne 0xBF)) { throw 'Install script is missing UTF-8 BOM.' }
if (($uninstallBytes[0] -ne 0xEF) -or ($uninstallBytes[1] -ne 0xBB) -or ($uninstallBytes[2] -ne 0xBF)) { throw 'Uninstall script is missing UTF-8 BOM.' }
$installParse = Get-Ps51ParseResult $installScript $false
$uninstallParse = Get-Ps51ParseResult $uninstallScript $true

$fixtureRoot = Join-Path $scratchRoot 'uninstall-case'
$fakeLocal = Join-Path $fixtureRoot 'LocalAppData'
$fakeAppData = Join-Path $fixtureRoot 'AppData'
$programRoot = Join-Path $fakeLocal 'Programs/ZhangdengV2'
$profileRoot = Join-Path $fakeLocal 'ZhangdengV2/profile'
$fakeDesktop = Join-Path $fakeAppData 'Desktop'
$startMenu = Join-Path $fakeAppData 'Microsoft/Windows/Start Menu/Programs/掌灯 V2'
$null = New-Item -ItemType Directory -Path (Join-Path $programRoot 'app') -Force
$null = New-Item -ItemType Directory -Path (Join-Path $programRoot 'migration') -Force
$null = New-Item -ItemType Directory -Path (Join-Path $programRoot 'src/super_brain') -Force
$null = New-Item -ItemType Directory -Path $profileRoot -Force
$null = New-Item -ItemType Directory -Path $fakeDesktop -Force
$null = New-Item -ItemType Directory -Path $startMenu -Force
$exePath = Join-Path $programRoot 'app/ZhangdengV2.exe'
$migrationPath = Join-Path $programRoot 'migration/MigrationWizard.exe'
$null = New-Item -ItemType File -Path $exePath -Force
$null = New-Item -ItemType File -Path $migrationPath -Force
$null = New-Item -ItemType File -Path (Join-Path $programRoot 'src/super_brain/storage.py') -Force
$null = New-Item -ItemType File -Path (Join-Path $profileRoot 'preserve.marker') -Force
$fixtureUninstall = Join-Path $programRoot 'Uninstall-V2.ps1'
$uninstallText = [IO.File]::ReadAllText($uninstallScript, [Text.Encoding]::UTF8)
$desktopCall = '[Environment]::GetFolderPath("Desktop")'
if (-not $uninstallText.Contains($desktopCall)) { throw 'Expected Desktop lookup not found in uninstall source.' }
$fixtureText = $uninstallText.Replace($desktopCall, '[IO.Path]::GetFullPath((Join-Path $env:APPDATA "Desktop"))')
[IO.File]::WriteAllText($fixtureUninstall, $fixtureText, (New-Object Text.UTF8Encoding($true)))

function New-TestShortcut([string]$Path, [string]$Target) {
    $shell = New-Object -ComObject WScript.Shell
    try {
        $shortcut = $shell.CreateShortcut($Path)
        try {
            $shortcut.TargetPath = $Target
            $shortcut.Save()
        }
        finally {
            if ($shortcut) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut) }
        }
    }
    finally {
        if ($shell) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) }
    }
}

$startAppShortcut = Join-Path $startMenu '掌灯 V2.lnk'
$startMigrationShortcut = Join-Path $startMenu '迁移旧版资料.lnk'
$desktopShortcut = Join-Path $fakeDesktop '掌灯 V2.lnk'
$unrelatedShortcut = Join-Path $fakeDesktop '其他应用.lnk'
$unrelatedTarget = Join-Path $fixtureRoot 'OtherApp.exe'
$null = New-Item -ItemType File -Path $unrelatedTarget -Force
New-TestShortcut $startAppShortcut $exePath
New-TestShortcut $startMigrationShortcut $migrationPath
New-TestShortcut $desktopShortcut $exePath
New-TestShortcut $unrelatedShortcut $unrelatedTarget

$oldLocal = [Environment]::GetEnvironmentVariable('LOCALAPPDATA', 'Process')
$oldApp = [Environment]::GetEnvironmentVariable('APPDATA', 'Process')
$oldConfirm = [Environment]::GetEnvironmentVariable('CONFIRM_VALUE', 'Process')
try {
    [Environment]::SetEnvironmentVariable('LOCALAPPDATA', $fakeLocal, 'Process')
    [Environment]::SetEnvironmentVariable('APPDATA', $fakeAppData, 'Process')
    $childScript = @"
function Read-Host { param([string]`$Prompt) return `$env:CONFIRM_VALUE }
& '$($fixtureUninstall.Replace("'", "''"))'
"@
    $encodedChild = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($childScript))
    [Environment]::SetEnvironmentVariable('CONFIRM_VALUE', '错误短语', 'Process')
    $wrongOutput = & $ps51 -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $encodedChild 2>&1 | Out-String
    $wrongExit = $LASTEXITCODE
    $wrongPreserved = (Test-Path -LiteralPath $programRoot -PathType Container) -and (Test-Path -LiteralPath (Join-Path $profileRoot 'preserve.marker'))
    if ($wrongExit -ne 0 -or -not $wrongPreserved) { throw "Wrong confirmation did not safely cancel: exit=$wrongExit output=$wrongOutput" }

    [Environment]::SetEnvironmentVariable('CONFIRM_VALUE', '确认卸载掌灯', 'Process')
    $correctOutput = & $ps51 -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $encodedChild 2>&1 | Out-String
    $correctExit = $LASTEXITCODE
    $correctRemovedProgramOnly = (
        ($correctExit -eq 0) -and
        (-not (Test-Path -LiteralPath $programRoot)) -and
        (Test-Path -LiteralPath (Join-Path $profileRoot 'preserve.marker')) -and
        (Test-Path -LiteralPath $unrelatedTarget) -and
        (Test-Path -LiteralPath $unrelatedShortcut) -and
        (-not (Test-Path -LiteralPath $startAppShortcut)) -and
        (-not (Test-Path -LiteralPath $startMigrationShortcut)) -and
        (-not (Test-Path -LiteralPath $desktopShortcut))
    )
    if (-not $correctRemovedProgramOnly) { throw "Correct confirmation did not preserve the intended boundary: exit=$correctExit output=$correctOutput" }
}
finally {
    [Environment]::SetEnvironmentVariable('LOCALAPPDATA', $oldLocal, 'Process')
    [Environment]::SetEnvironmentVariable('APPDATA', $oldApp, 'Process')
    [Environment]::SetEnvironmentVariable('CONFIRM_VALUE', $oldConfirm, 'Process')
}

$packageStage = Join-Path $scratchRoot 'package-stage'
$packageOut = Join-Path $scratchRoot 'package-roundtrip'
$packageZip = Join-Path $scratchRoot 'package-roundtrip.zip'
$null = New-Item -ItemType Directory -Path $packageStage -Force
Copy-Item -LiteralPath $installScript -Destination $packageStage
Copy-Item -LiteralPath $uninstallScript -Destination $packageStage
Compress-Archive -Path (Join-Path $packageStage '*') -DestinationPath $packageZip -Force
Expand-Archive -LiteralPath $packageZip -DestinationPath $packageOut -Force
$packagedHashes = @{}
foreach ($name in @('Install-V2.ps1', 'Uninstall-V2.ps1')) {
    $sourcePath = Join-Path $packageStage $name
    $extractPath = Join-Path $packageOut $name
    $sourceHash = (Get-FileHash -LiteralPath $sourcePath -Algorithm SHA256).Hash.ToLowerInvariant()
    $extractHash = (Get-FileHash -LiteralPath $extractPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $extractBytes = [IO.File]::ReadAllBytes($extractPath)
    $hasBom = ($extractBytes[0] -eq 0xEF) -and ($extractBytes[1] -eq 0xBB) -and ($extractBytes[2] -eq 0xBF)
    if ($sourceHash -ne $extractHash -or -not $hasBom) { throw "Package round-trip changed $name encoding or bytes." }
    $packagedHashes[$name] = @{ sourceSha256 = $sourceHash; extractedSha256 = $extractHash; bomPreserved = $hasBom }
}
$buildText = [IO.File]::ReadAllText($buildScript, [Text.Encoding]::UTF8)
$buildDirectCopy = (
    $buildText.Contains('Copy-Item -LiteralPath (Join-Path $PSScriptRoot "Install-V2.ps1")') -and
    $buildText.Contains('Copy-Item -LiteralPath (Join-Path $PSScriptRoot "Uninstall-V2.ps1")') -and
    $buildText.Contains('Compress-Archive -Path (Join-Path $stage "*")')
)
if (-not $buildDirectCopy) { throw 'Package build does not use the reviewed direct-copy and archive route.' }

$result = [ordered]@{
    powershell51 = $ps51
    powershell51Version = $ps51Version
    install = @{ parserErrors = $installParse.parserErrors; confirmationPhraseReadable = $installParse.confirmationPhraseReadable; sourceBom = $true }
    uninstall = @{ parserErrors = $uninstallParse.parserErrors; confirmationPhraseReadable = $uninstallParse.confirmationPhraseReadable; sourceBom = $true }
    wrongConfirmation = @{ exitCode = $wrongExit; programAndProfilePreserved = $wrongPreserved }
    correctConfirmation = @{ exitCode = $correctExit; onlySyntheticProgramRemoved = $correctRemovedProgramOnly; profilePreserved = (Test-Path -LiteralPath (Join-Path $profileRoot 'preserve.marker')); unrelatedFilesPreserved = (Test-Path -LiteralPath $unrelatedTarget); unrelatedShortcutPreserved = (Test-Path -LiteralPath $unrelatedShortcut) }
    packageRoundTrip = @{ files = $packagedHashes; buildUsesDirectCopyAndCompressArchive = $buildDirectCopy }
    syntheticFixtureRoot = $scratchRoot
}
$json = $result | ConvertTo-Json -Depth 8
$json | Set-Content -LiteralPath (Join-Path $evidenceRoot 'ps51_encoding_uninstall_probe.json') -Encoding utf8
$json
