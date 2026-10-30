[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if ($env:GITHUB_ACTIONS -cne 'true' -or
    $env:GITHUB_EVENT_NAME -notin @('workflow_dispatch', 'push')) {
    throw 'This CI-only build path may run only from the authorized candidate workflow.'
}
if ($env:PACKAGE_CANDIDATE -ine 'true') {
    throw 'Candidate packaging is not explicitly authorized; use the package_candidate input or the reviewed authorization marker.'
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

if ($env:GITHUB_EVENT_NAME -ceq 'push') {
    $authorizationPath = Join-Path $projectRoot 'CANDIDATE-PACKAGING-AUTHORIZATION.txt'
    if (-not (Test-Path -LiteralPath $authorizationPath -PathType Leaf)) {
        throw 'The explicit candidate package authorization marker is missing.'
    }
    $authorizationLines = [System.IO.File]::ReadAllLines($authorizationPath)
    if ($authorizationLines -notcontains 'Package authorization: YES') {
        throw 'The candidate package authorization marker does not authorize packaging.'
    }
    $phase1Line = $authorizationLines | Where-Object { $_ -like 'Phase 1 candidate SHA: *' } | Select-Object -First 1
    $phase1Sha = ($phase1Line -replace '^Phase 1 candidate SHA: ', '').Trim()
    if ($phase1Sha -notmatch '^[0-9a-f]{40}$expectedPythonVersion = '3.13.17'
$pythonVersion = (& python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))")
if ($LASTEXITCODE -ne 0 -or $pythonVersion.Trim() -cne $expectedPythonVersion) {
    throw "Expected Python $expectedPythonVersion."
}
$pyInstallerVersion = (& python -m PyInstaller --version)
if ($LASTEXITCODE -ne 0 -or $pyInstallerVersion.Trim() -cne '6.22.3') {
    throw 'Expected PyInstaller 6.22.3.'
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
$brandIconPath = Join-Path $brandAssetPath 'ico\zhangdeng_windows_adaptive_dark.ico'
foreach ($requiredPath in @($entrypoint, $brandAssetPath, $brandIconPath)) {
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
if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf) -or (Get-Item -LiteralPath $executablePath).Length -le 0) {
    throw 'The generated SuperBrain.exe is missing or empty.'
}
if (-not (Test-Path -LiteralPath $internalPath -PathType Container) -or
    $null -eq (Get-ChildItem -LiteralPath $internalPath -Force | Select-Object -First 1)) {
    throw 'The PyInstaller onedir dependency directory is missing or empty.'
}

foreach ($resourceName in @('tcl', 'tk')) {
    $resourcePath = Join-Path $internalPath $resourceName
    if (-not (Test-Path -LiteralPath $resourcePath -PathType Container) -or
        $null -eq (Get-ChildItem -LiteralPath $resourcePath -File -Recurse -Force | Select-Object -First 1)) {
        throw "The bundled Tcl/Tk resource directory '$resourceName' is missing or empty."
    }
    Write-Host "Verified Tcl/Tk resources: $resourcePath"
}
if (-not (Test-Path -LiteralPath $bundledBrandIcon -PathType Leaf)) {
    throw 'The bundled brand icon resource is missing.'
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
Write-Host 'SHA256 manifest and build metadata are inside the candidate program directory.') {
        throw 'The authorization marker does not identify a Phase 1 candidate SHA.'
    }
    $parentSha = (& git -C $projectRoot rev-parse HEAD^)
    if ($LASTEXITCODE -ne 0 -or $parentSha.Trim() -cne $phase1Sha) {
        throw 'The authorization marker must name the immediately tested parent commit.'
    }
    $runLine = $authorizationLines | Where-Object { $_ -like 'Phase 1 Actions run: *' } | Select-Object -First 1
    if ($runLine -notmatch '^Phase 1 Actions run: https://github\\.com/w1608489012-star/zhangdeng/actions/runs/[0-9]+$expectedPythonVersion = '3.13.17'
$pythonVersion = (& python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))")
if ($LASTEXITCODE -ne 0 -or $pythonVersion.Trim() -cne $expectedPythonVersion) {
    throw "Expected Python $expectedPythonVersion."
}
$pyInstallerVersion = (& python -m PyInstaller --version)
if ($LASTEXITCODE -ne 0 -or $pyInstallerVersion.Trim() -cne '6.22.3') {
    throw 'Expected PyInstaller 6.22.3.'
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
$brandIconPath = Join-Path $brandAssetPath 'ico\zhangdeng_windows_adaptive_dark.ico'
foreach ($requiredPath in @($entrypoint, $brandAssetPath, $brandIconPath)) {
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
if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf) -or (Get-Item -LiteralPath $executablePath).Length -le 0) {
    throw 'The generated SuperBrain.exe is missing or empty.'
}
if (-not (Test-Path -LiteralPath $internalPath -PathType Container) -or
    $null -eq (Get-ChildItem -LiteralPath $internalPath -Force | Select-Object -First 1)) {
    throw 'The PyInstaller onedir dependency directory is missing or empty.'
}

foreach ($resourceName in @('tcl', 'tk')) {
    $resourcePath = Join-Path $internalPath $resourceName
    if (-not (Test-Path -LiteralPath $resourcePath -PathType Container) -or
        $null -eq (Get-ChildItem -LiteralPath $resourcePath -File -Recurse -Force | Select-Object -First 1)) {
        throw "The bundled Tcl/Tk resource directory '$resourceName' is missing or empty."
    }
    Write-Host "Verified Tcl/Tk resources: $resourcePath"
}
if (-not (Test-Path -LiteralPath $bundledBrandIcon -PathType Leaf)) {
    throw 'The bundled brand icon resource is missing.'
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
Write-Host 'SHA256 manifest and build metadata are inside the candidate program directory.') {
        throw 'The authorization marker does not contain a valid Phase 1 Actions link.'
    }
    Write-Host "Phase 1 candidate source verified: $phase1Sha"
    Write-Host $runLine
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
$brandIconPath = Join-Path $brandAssetPath 'ico\zhangdeng_windows_adaptive_dark.ico'
foreach ($requiredPath in @($entrypoint, $brandAssetPath, $brandIconPath)) {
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
if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf) -or (Get-Item -LiteralPath $executablePath).Length -le 0) {
    throw 'The generated SuperBrain.exe is missing or empty.'
}
if (-not (Test-Path -LiteralPath $internalPath -PathType Container) -or
    $null -eq (Get-ChildItem -LiteralPath $internalPath -Force | Select-Object -First 1)) {
    throw 'The PyInstaller onedir dependency directory is missing or empty.'
}

foreach ($resourceName in @('tcl', 'tk')) {
    $resourcePath = Join-Path $internalPath $resourceName
    if (-not (Test-Path -LiteralPath $resourcePath -PathType Container) -or
        $null -eq (Get-ChildItem -LiteralPath $resourcePath -File -Recurse -Force | Select-Object -First 1)) {
        throw "The bundled Tcl/Tk resource directory '$resourceName' is missing or empty."
    }
    Write-Host "Verified Tcl/Tk resources: $resourcePath"
}
if (-not (Test-Path -LiteralPath $bundledBrandIcon -PathType Leaf)) {
    throw 'The bundled brand icon resource is missing.'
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