# 掌灯 V2｜V05 Windows 11 isolated verification entrypoint.
# - Default: inventory only. NO network requests, package installation, GUI launch, V1 reads, or Git changes.
# - Opt-in -RunContracts: Python/TypeScript/C# memory-only contracts; C# offline restore of package-free project.
# - Opt-in -RunNTFSProbe: writes ONLY self-created synthetic files to a fresh TemporaryDirectory on NTFS.
# - Opt-in -RunBuilds: attempts LOCAL dependency builds only; NO install/restore/network, NO GUI launch.
param(
    [switch]$RunContracts,
    [switch]$RunNTFSProbe,
    [switch]$RunBuilds
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Lab = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Stamp = (Get-Date -Format 'yyyyMMdd_HHmmss_fff')
$RunDir = Join-Path $Lab ('evidence\windows_v05_' + $Stamp)
New-Item -ItemType Directory -Path $RunDir -Force | Out-Null

# Report does not include COMPUTERNAME, user profile, network address, environment variables, or user data.
$Report = [ordered]@{
    schema = 'windows_archlab_v05_1'
    timestamp = (Get-Date).ToUniversalTime().ToString('o')
    os = [Environment]::OSVersion.VersionString
    os_is_windows = ([Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT)
    arch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
    shell = $PSVersionTable.PSVersion.ToString()
    scope = 'Only archlab files + optional generated NTFS temporary files; no V1 data'
    checks = [ordered]@{}
    tools = [ordered]@{}
    native_gui_uat = 'NOT_RUN - requires manual Windows 11 GUI walkthrough and screenshots'
    v1_read = $false
    v1_modified = $false
}

$OriginalConsoleEncoding = [Console]::OutputEncoding
$OriginalPythonIOEncoding = $env:PYTHONIOENCODING
Push-Location -LiteralPath $Lab
try {
# The UTF-8 fixture contains Chinese; avoid Windows PowerShell 5.1 OEM decoding errors.
[Console]::OutputEncoding = (New-Object System.Text.UTF8Encoding($false))
$env:PYTHONIOENCODING = 'utf-8' 
$Tools = @('python', 'node', 'tsc', 'dotnet', 'cargo', 'rustc', 'npm')
foreach ($name in $Tools) {
    $cmd = Get-Command -Name $name -ErrorAction SilentlyContinue
    $Report.tools[$name] = if ($null -eq $cmd) { 'MISSING' } else { 'FOUND' }
}

function Invoke-Capture {
    param([string]$Name, [string]$Exe, [string[]]$Arguments, [string]$Base)
    $out = Join-Path $RunDir ($Base + '.stdout.txt')
    $err = Join-Path $RunDir ($Base + '.stderr.txt')
    try {
        $lines = & $Exe @Arguments 2> $err
        # PowerShell 5.1 `Out-File -Encoding utf8` writes a BOM, which breaks
        # json.load(encoding='utf-8') in the parity checker. Use UTF-8 without BOM.
        $outputText = (@($lines) -join [Environment]::NewLine) + [Environment]::NewLine
        [System.IO.File]::WriteAllText($out, $outputText, (New-Object System.Text.UTF8Encoding($false)))
        $exit = $LASTEXITCODE
        if ($null -eq $exit) { $exit = 0 }
        $entry = [ordered]@{ status = if ($exit -eq 0) { 'PASS' } elseif ($exit -eq 3) { 'NOT_RUN' } elseif ($exit -eq 4) { 'PASS_WITH_GAP' } else { 'FAIL' }; exit = $exit }
    } catch {
        ('Exception type: ' + $_.Exception.GetType().Name) | Out-File -LiteralPath $err -Encoding utf8
        $entry = [ordered]@{ status = 'FAIL'; exit = -1; error_type = $_.Exception.GetType().Name }
    }
    $Report.checks[$Name] = $entry
    return $entry.status
}

$Py = Get-Command python -ErrorAction SilentlyContinue
$Node = Get-Command node -ErrorAction SilentlyContinue
$Dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
$Npm = Get-Command npm -ErrorAction SilentlyContinue
$Cargo = Get-Command cargo -ErrorAction SilentlyContinue

if ($RunContracts) {
    if ($Py) {
        [void](Invoke-Capture -Name 'python_contract' -Exe $Py.Source -Arguments @((Join-Path $Lab 'tools\run_python_contract.py')) -Base 'python_contract')
    } else { $Report.checks['python_contract'] = @{ status = 'NOT_RUN'; reason = 'Python missing' } }

    if ($Node) {
        [void](Invoke-Capture -Name 'typescript_contract' -Exe $Node.Source -Arguments @((Join-Path $Lab 'tools\run_typescript_contract.cjs')) -Base 'typescript_contract')
    } else { $Report.checks['typescript_contract'] = @{ status = 'NOT_RUN'; reason = 'Node missing' } }

    if ($Dotnet) {
        $Project = Join-Path $Lab 'winui3_net10\ContractRunner\ContractRunner.csproj'
        # IMPORTANT: This runner declares no external NuGet packages. Restrict source to an empty local folder.
        $OfflineFeed = Join-Path $RunDir 'offline_nuget_feed'
        New-Item -ItemType Directory -Path $OfflineFeed | Out-Null
        $restored = Invoke-Capture -Name 'csharp_offline_restore' -Exe $Dotnet.Source -Arguments @('restore', $Project, '--source', $OfflineFeed, '--ignore-failed-sources') -Base 'csharp_offline_restore'
        if ($restored -eq 'PASS') {
            [void](Invoke-Capture -Name 'csharp_contract' -Exe $Dotnet.Source -Arguments @('run', '--project', $Project, '--no-restore') -Base 'csharp_contract')
        } else { $Report.checks['csharp_contract'] = @{ status = 'NOT_RUN'; reason = 'Offline SDK restore failed or missing .NET 10 reference packs' } }
    } else { $Report.checks['csharp_contract'] = @{ status = 'NOT_RUN'; reason = '.NET SDK missing' } }

    $p = $Report.checks['python_contract']
    $t = $Report.checks['typescript_contract']
    $c = $Report.checks['csharp_contract']
    if ($Py -and $p.status -eq 'PASS' -and $t.status -eq 'PASS') {
        $args = @((Join-Path $Lab 'tools\compare_snapshots.py'), (Join-Path $RunDir 'python_contract.stdout.txt'), (Join-Path $RunDir 'typescript_contract.stdout.txt'))
        if ($c.status -eq 'PASS') { $args += (Join-Path $RunDir 'csharp_contract.stdout.txt') }
        [void](Invoke-Capture -Name 'snapshot_parity' -Exe $Py.Source -Arguments $args -Base 'snapshot_parity')
        if ($c.status -ne 'PASS') { $Report.checks['three_language_parity'] = @{ status = 'NOT_RUN'; reason = 'C# unavailable; 2-language parity is not 3-language parity' } }
        else { $Report.checks['three_language_parity'] = $Report.checks['snapshot_parity'] }
    } else { $Report.checks['snapshot_parity'] = @{ status = 'NOT_RUN'; reason = 'Python and TypeScript contract prerequisites not satisfied' } }
}

if ($RunNTFSProbe) {
    if (-not $Report.os_is_windows) {
        $Report.checks['windows_ntfs_probe'] = @{ status = 'NOT_RUN'; reason = 'Windows required' }
    } elseif ($Py) {
        [void](Invoke-Capture -Name 'windows_ntfs_probe' -Exe $Py.Source -Arguments @((Join-Path $Lab 'tools\windows_ntfs_probe_v05.py')) -Base 'windows_ntfs_probe')
    } else {
        $Report.checks['windows_ntfs_probe'] = @{ status = 'NOT_RUN'; reason = 'Python 3.10+ missing' }
    }
}

if ($RunBuilds) {
    # NEVER use dotnet restore / npm install / cargo fetch here; dependency install requires separate explicit action.
    if ($Py) {
        [void](Invoke-Capture -Name 'pyside6_import_only' -Exe $Py.Source -Arguments @('-c', 'import importlib.util,sys; sys.exit(0 if importlib.util.find_spec("PySide6") else 3)') -Base 'pyside6_import')
    } else { $Report.checks['pyside6_import_only'] = @{ status = 'NOT_RUN'; reason = 'Python missing' } }

    $WinProject = Join-Path $Lab 'winui3_net10\ZhangdengArchLab.csproj'
    $Assets = Join-Path $Lab 'winui3_net10\obj\project.assets.json'
    if ($Dotnet -and (Test-Path -LiteralPath $Assets)) {
        [void](Invoke-Capture -Name 'winui_source_build' -Exe $Dotnet.Source -Arguments @('build', $WinProject, '-c', 'Debug', '-p:Platform=x64', '--no-restore') -Base 'winui_source_build')
    } else { $Report.checks['winui_source_build'] = @{ status = 'NOT_RUN'; reason = 'SDK or already-restored WinUI package assets missing' } }

    $Tauri = Join-Path $Lab 'tauri_rust_ts'
    if ($Npm -and (Test-Path -LiteralPath (Join-Path $Tauri 'node_modules'))) {
        [void](Invoke-Capture -Name 'tauri_frontend_build' -Exe $Npm.Source -Arguments @('--prefix', $Tauri, 'run', 'build') -Base 'tauri_frontend_build')
    } else { $Report.checks['tauri_frontend_build'] = @{ status = 'NOT_RUN'; reason = 'npm or local node_modules missing' } }
    if ($Cargo) {
        $Crate = Join-Path $Tauri 'src-tauri\Cargo.toml'
        [void](Invoke-Capture -Name 'tauri_rust_offline_build' -Exe $Cargo.Source -Arguments @('build', '--offline', '--manifest-path', $Crate) -Base 'tauri_rust_offline_build')
    } else { $Report.checks['tauri_rust_offline_build'] = @{ status = 'NOT_RUN'; reason = 'Rust/Cargo missing' } }
}

[System.IO.File]::WriteAllText((Join-Path $RunDir 'summary.json'), ($Report | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))
$Report | ConvertTo-Json -Depth 10
Write-Host 'Summary is stored under: evidence/windows_v05_<timestamp>/summary.json'
Write-Host 'No GUI was launched. NO installed product or real user file was accessed.'
} finally {
    [Console]::OutputEncoding = $OriginalConsoleEncoding
    if ($null -eq $OriginalPythonIOEncoding) {
        Remove-Item Env:PYTHONIOENCODING -ErrorAction SilentlyContinue
    } else { $env:PYTHONIOENCODING = $OriginalPythonIOEncoding }
    Pop-Location
}
