[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if ($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch') {
    throw 'This CI-only build path may run only inside a manual GitHub Actions workflow_dispatch run.'
}
if ($env:GITHUB_REF_TYPE -cne 'branch') {
    throw 'The candidate build requires a selected Git branch.'
}
if ([string]::IsNullOrWhiteSpace($env:RUNNER_TEMP)) {
    throw 'RUNNER_TEMP is unavailable; refusing to create build output.'
}
if ($env:EXPECTED_SOURCE_SHA -cnotmatch '^[0-9a-f]{40}$' -or
    $env:GITHUB_SHA -cne $env:EXPECTED_SOURCE_SHA) {
    throw 'The expected source SHA is missing, malformed, or does not match GITHUB_SHA.'
}
if ($env:GITHUB_RUN_ID -notmatch '^[0-9]+$' -or $env:GITHUB_RUN_ATTEMPT -notmatch '^[0-9]+$') {
    throw 'GitHub run identifiers are missing or malformed.'
}

$projectRoot = [System.IO.Path]::GetFullPath($PSScriptRoot)
$actualSha = (& git -C $projectRoot rev-parse HEAD)
if ($LASTEXITCODE -ne 0 -or $actualSha.Trim() -cne $env:EXPECTED_SOURCE_SHA) {
    throw 'The checked-out HEAD does not match EXPECTED_SOURCE_SHA.'
}

$expectedPythonVersion = '3.13.17'
$pythonVersion = (& python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))")
if ($LASTEXITCODE -ne 0 -or $pythonVersion.Trim() -cne $expectedPythonVersion) {
    throw "Expected Python $expectedPythonVersion."
}
$pyInstallerVersion = (& python -m PyInstaller --version)
if ($LASTEXITCODE -ne 0 -or $pyInstallerVersion.Trim() -cne '6.22.3') {
    throw 'Expected PyInstaller 6.22.3.'
}
$qtVersion = (& python -c "import PySide6; print(PySide6.__version__)")
if ($LASTEXITCODE -ne 0 -or $qtVersion.Trim() -cne '6.12.0') {
    throw 'Expected PySide6 6.12.0.'
}

$runnerTemp = [System.IO.Path]::GetFullPath($env:RUNNER_TEMP)
$outputRoot = Join-Path $runnerTemp "zhangdeng-ci-$($env:GITHUB_RUN_ID)-$($env:GITHUB_RUN_ATTEMPT)"
$distRoot = Join-Path $outputRoot 'dist'
$workRoot = Join-Path $outputRoot 'work'
$specRoot = Join-Path $outputRoot 'spec'
$programRoot = Join-Path $distRoot 'SuperBrain'
if (Test-Path -LiteralPath $outputRoot) {
    throw 'The unique CI output directory already exists; refusing to overwrite.'
}
$null = New-Item -ItemType Directory -Path $outputRoot
$null = New-Item -ItemType Directory -Path $distRoot
$null = New-Item -ItemType Directory -Path $workRoot
$null = New-Item -ItemType Directory -Path $specRoot

$entrypoint = Join-Path $projectRoot 'run_super_brain.py'
$sourcePath = Join-Path $projectRoot 'src'
$brandAssetPath = Join-Path $sourcePath 'super_brain\assets\zhangdeng'
$qmlPath = Join-Path $sourcePath 'super_brain\qml'
$brandIconPath = Join-Path $brandAssetPath 'ico\zhangdeng_windows_adaptive_dark.ico'
foreach ($requiredPath in @($entrypoint, $brandAssetPath, $brandIconPath, (Join-Path $qmlPath 'Main.qml'))) {
    if (-not (Test-Path -LiteralPath $requiredPath)) {
        throw 'A required entrypoint or brand asset is missing.'
    }
}

$pyInstallerArgs = @(
    '-m', 'PyInstaller',
    '--clean',
    '--noconfirm',
    '--windowed',
    '--onedir',
    '--name', 'SuperBrain',
    '--icon', $brandIconPath,
    '--add-data', "$($brandAssetPath);super_brain/assets/zhangdeng",
    '--add-data', "$($qmlPath);super_brain/qml",
    '--collect-all', 'PySide6',
    '--collect-all', 'shiboken6',
    '--paths', $sourcePath,
    '--distpath', $distRoot,
    '--workpath', $workRoot,
    '--specpath', $specRoot,
    $entrypoint
)
& python @pyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw 'Windows onedir build failed.'
}

$executablePath = Join-Path $programRoot 'SuperBrain.exe'
$internalPath = Join-Path $programRoot '_internal'
$bundledBrandIcon = Join-Path $internalPath 'super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico'
$bundledQml = Join-Path $internalPath 'super_brain\qml\Main.qml'
if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf) -or (Get-Item -LiteralPath $executablePath).Length -le 0) {
    throw 'The generated SuperBrain.exe is missing or empty.'
}
if (-not (Test-Path -LiteralPath $internalPath -PathType Container) -or
    $null -eq (Get-ChildItem -LiteralPath $internalPath -Force | Select-Object -First 1)) {
    throw 'The PyInstaller onedir dependency directory is missing or empty.'
}
if (-not (Test-Path -LiteralPath $bundledBrandIcon -PathType Leaf)) {
    throw 'The bundled brand icon resource is missing.'
}
if (-not (Test-Path -LiteralPath $bundledQml -PathType Leaf)) {
    throw 'The bundled Qt Quick interface resource is missing.'
}

$forbiddenExtensions = @('.db', '.db3', '.sqlite', '.sqlite3', '.log', '.pem', '.key', '.p12', '.pfx')
$forbiddenFound = $false
foreach ($file in Get-ChildItem -LiteralPath $programRoot -File -Recurse -Force) {
    if ($forbiddenExtensions -contains $file.Extension.ToLowerInvariant() -or
        $file.Name -match '(^|[._-])(credentials?|secrets?|userdata|user-data)([._-]|$)' -or
        $file.Name -like '.env*') {
        $forbiddenFound = $true
    }
}
if ($forbiddenFound) {
    throw 'Package scan found a database, log, credential-like file, or local-data marker; artifact upload is blocked.'
}

$metadataPath = Join-Path $programRoot 'BUILD-METADATA.txt'
$metadata = @(
    "Source commit: $($env:EXPECTED_SOURCE_SHA)",
    "Source ref: $($env:GITHUB_REF)",
    "Python: $expectedPythonVersion",
    'PyInstaller: 6.22.3',
    'PySide6: 6.12.0',
    'Runner: windows-2022',
    "Workflow run: $($env:GITHUB_RUN_ID)",
    "Run attempt: $($env:GITHUB_RUN_ATTEMPT)",
    "Build UTC: $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ', [Globalization.CultureInfo]::InvariantCulture))",
    'Package mode: onedir candidate; not signed or runtime-validated'
)
[System.IO.File]::WriteAllLines($metadataPath, [string[]]$metadata, [System.Text.UTF8Encoding]::new($false))

$manifestPath = Join-Path $programRoot 'SHA256SUMS.txt'
$hashLines = foreach ($file in Get-ChildItem -LiteralPath $programRoot -File -Recurse -Force |
    Where-Object { $_.FullName -ne $manifestPath } |
    Sort-Object { [System.IO.Path]::GetRelativePath($programRoot, $_.FullName).Replace('\', '/') }) {
    $relativePath = [System.IO.Path]::GetRelativePath($programRoot, $file.FullName).Replace('\', '/')
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $relativePath"
}
[System.IO.File]::WriteAllLines($manifestPath, [string[]]$hashLines, [System.Text.UTF8Encoding]::new($false))

Write-Host 'Verified onedir candidate in runner temporary output.'
Write-Host "Source commit: $($env:EXPECTED_SOURCE_SHA)"
Write-Host 'SHA256 manifest and build metadata are inside the candidate program directory.'
