[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BuildPython,
    [string]$OutputRoot = (Join-Path $PSScriptRoot "../../../out/def14-v2-package"),
    [string]$ReleaseVersion,
    [switch]$Release
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "../../..")).Path
$pythonPath = (Resolve-Path -LiteralPath $BuildPython -ErrorAction Stop).Path
$outputFull = [IO.Path]::GetFullPath($OutputRoot)
$requiredPyInstaller = "6.22.3"
$requiredPySide = "6.8.3"

if ($Release -and -not $ReleaseVersion) {
    throw "An approved four-component release version is required for a release build."
}

if ($env:OS -ne "Windows_NT") { throw "V2 Windows package must be built on Windows." }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Use a standard-user build shell; this package does not need administrator access."
}
if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) { throw "Build Python was not found." }
if (Test-Path -LiteralPath $outputFull) {
    throw "Output already exists; refusing to overwrite: $outputFull"
}

$versionsJson = & $pythonPath -c "import json, PyInstaller, PySide6; from PySide6.QtCore import QLibraryInfo; print(json.dumps({'python':'%d.%d.%d' % __import__('sys').version_info[:3], 'pyinstaller':PyInstaller.__version__, 'pyside':PySide6.__version__, 'qml':QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath)}))"
if ($LASTEXITCODE -ne 0) { throw "Cannot inspect the requested isolated build environment." }
$versions = $versionsJson | ConvertFrom-Json
if ($versions.pyinstaller -ne $requiredPyInstaller) {
    throw "Requires preinstalled PyInstaller $requiredPyInstaller; found $($versions.pyinstaller). No dependencies were installed."
}
if ($versions.pyside -ne $requiredPySide) {
    throw "Requires PySide6 $requiredPySide to match this candidate; found $($versions.pyside)."
}
$qmlImports = [string]$versions.qml
if (-not (Test-Path -LiteralPath $qmlImports -PathType Container)) {
    throw "Qt QML import directory is missing; build stopped fail-closed."
}

$appRoot = Join-Path $repoRoot "v2/app"
$sourceRoot = Join-Path $repoRoot "src"
$qmlRoot = Join-Path $appRoot "qml"
$appEntrypoint = Join-Path $appRoot "main.py"
$migrationEntrypoint = Join-Path $repoRoot "v2/tools/migrate_profile_gui.py"
$icon = Join-Path $sourceRoot "super_brain/assets/zhangdeng/ico/zhangdeng_windows_adaptive_dark.ico"
$manifest = Join-Path $PSScriptRoot "../superbrain.manifest"
foreach ($required in @($appEntrypoint, $migrationEntrypoint, $icon, $manifest, $qmlRoot, $sourceRoot)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Required package input is missing: $required" }
}

New-Item -ItemType Directory -Path $outputFull | Out-Null
$workRoot = Join-Path $outputFull "work"
$specRoot = Join-Path $outputFull "spec"
$appDist = Join-Path $outputFull "dist-app"
$migrationDist = Join-Path $outputFull "dist-migration"
$stage = Join-Path $outputFull "package"
foreach ($folder in @(
    $workRoot, $specRoot, $appDist, $migrationDist, $stage,
    (Join-Path $workRoot "migration"), (Join-Path $specRoot "migration")
)) {
    New-Item -ItemType Directory -Path $folder | Out-Null
}

$qmlModuleFile = Join-Path $outputFull "qml-modules.json"
& $pythonPath (Join-Path $PSScriptRoot "qml_dependencies.py") $qmlRoot $qmlModuleFile
if ($LASTEXITCODE -ne 0) { throw "QML dependency scan failed." }
$previousQmlModules = $env:ZD_QML_MODULES_FILE
$env:ZD_QML_MODULES_FILE = $qmlModuleFile
$sharedArgs = @(
    "--noconfirm", "--windowed", "--onedir",
    "--additional-hooks-dir", (Join-Path $PSScriptRoot "hooks"),
    "--workpath", $workRoot,
    "--specpath", $specRoot,
    "--paths", $appRoot,
    "--paths", $sourceRoot,
    "--collect-submodules", "domain",
    "--collect-submodules", "super_brain",
    "--add-data", "$qmlRoot;qml",
    "--add-data", "$(Join-Path $appRoot 'data/shell_fixture.json');data",
    "--icon", $icon,
    "--manifest", $manifest
)
# These modules are absent from the product's Python and QML imports.
# Keep the exclusion list identical for the application and migration wizard.
$unusedQtArgs = @(
    "--exclude-module", "PySide6.QtCharts",
    "--exclude-module", "PySide6.QtDataVisualization",
    "--exclude-module", "PySide6.QtQuick3D",
    "--exclude-module", "PySide6.QtWebEngineCore",
    "--exclude-module", "PySide6.QtWebEngineWidgets",
    "--exclude-module", "PySide6.QtWebEngineQuick"
)

$versionArgs = @()
if ($ReleaseVersion) {
    $versionFile = Join-Path $outputFull "windows-version.txt"
    & $pythonPath (Join-Path $PSScriptRoot "package_metadata.py") --version $ReleaseVersion --version-file $versionFile
    if ($LASTEXITCODE -ne 0) { throw "Invalid approved Windows version." }
    $versionArgs = @("--version-file", $versionFile)
}

& $pythonPath -m PyInstaller @sharedArgs @unusedQtArgs @versionArgs --name ZhangdengV2 --distpath $appDist $appEntrypoint
if ($LASTEXITCODE -ne 0) { throw "V2 GUI build failed; outputs retained at $outputFull" }

$sourceInput = Join-Path $outputFull "source-input"
& robocopy.exe $sourceRoot $sourceInput /E /XD __pycache__ .pytest_cache .mypy_cache /XF *.pyc *.pyo /NFL /NDL /NJH /NJS /NC /NS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Could not stage clean migration sources." }
$migrationArgs = @(
    "--noconfirm", "--windowed", "--onedir",
    "--additional-hooks-dir", (Join-Path $PSScriptRoot "hooks"),
    "--workpath", (Join-Path $workRoot "migration"),
    "--specpath", (Join-Path $specRoot "migration"),
    "--distpath", $migrationDist,
    "--paths", $appRoot,
    "--paths", $sourceRoot,
    "--collect-submodules", "domain",
    "--collect-submodules", "super_brain",
    "--add-data", "$sourceInput;src",
    "--icon", $icon,
    "--manifest", $manifest,
    "--name", "MigrationWizard",
    $migrationEntrypoint
)
& $pythonPath -m PyInstaller @migrationArgs @unusedQtArgs @versionArgs
if ($LASTEXITCODE -ne 0) { throw "Migration GUI build failed; outputs retained at $outputFull" }
$env:ZD_QML_MODULES_FILE = $previousQmlModules

$payload = Join-Path $stage "payload"
New-Item -ItemType Directory -Path (Join-Path $payload "app") | Out-Null
New-Item -ItemType Directory -Path (Join-Path $payload "migration") | Out-Null
Copy-Item -Path (Join-Path $appDist "ZhangdengV2\*") -Destination (Join-Path $payload "app") -Recurse
Copy-Item -Path (Join-Path $migrationDist "MigrationWizard\*") -Destination (Join-Path $payload "migration") -Recurse
# V2 resolves the inherited V1 source root relative to its frozen module paths.
# Install it at the product root (alongside app/ and migration/), not under app/.
# Do not ship stale interpreter caches from the checkout.
$sourceStage = Join-Path $payload "src"
$copyOutput = & robocopy.exe $sourceRoot $sourceStage /E /XD __pycache__ .pytest_cache .mypy_cache /XF *.pyc *.pyo /NFL /NDL /NJH /NJS /NC /NS
$copyCode = $LASTEXITCODE
if ($copyCode -ge 8) { throw "Could not stage inherited source files (robocopy exit $copyCode)." }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "Install-V2.ps1") -Destination $stage
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "Uninstall-V2.ps1") -Destination $stage
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "README.md") -Destination $stage
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "THIRD_PARTY_NOTICES.txt") -Destination $stage
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "licenses") -Destination $stage -Recurse
$metadataArgs = @("--stage", $stage)
if ($ReleaseVersion) { $metadataArgs += @("--version", $ReleaseVersion) }
& $pythonPath (Join-Path $PSScriptRoot "package_metadata.py") @metadataArgs
if ($LASTEXITCODE -ne 0) { throw "Package inventory generation failed; staged output retained." }

$archive = Join-Path $outputFull "ZhangdengV2-Setup.zip"
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $archive -CompressionLevel Optimal
$digest = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath (Join-Path $outputFull "SHA256SUMS.txt") -Encoding ascii -Value "$digest  ZhangdengV2-Setup.zip"
Write-Host "Per-user setup archive created: $archive"
Write-Host "SHA-256: $digest"
Write-Warning "This script builds a package; it does not install it, run either application, sign binaries, or claim Windows UAT."
