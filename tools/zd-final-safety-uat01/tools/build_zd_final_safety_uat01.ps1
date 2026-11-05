$ErrorActionPreference = 'Stop'

$toolRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$productRoot = (Resolve-Path $env:PRODUCT_CHECKOUT).Path
$expectedProductSha = 'f74aa2d29d97f8334e9f199aed30787d4922ccf6'
$toolSha = (& git -C $toolRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $toolSha -cne $env:GITHUB_SHA) {
    throw "Tool source identity mismatch: expected=$env:GITHUB_SHA actual=$toolSha"
}
$productSha = (& git -C $productRoot rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $productSha -cne $expectedProductSha) {
    throw "Product source identity mismatch: expected=$expectedProductSha actual=$productSha"
}
if (@(& git -C $toolRoot status --porcelain).Count -ne 0) {
    throw 'Tool checkout must be clean before building.'
}
if (@(& git -C $productRoot status --porcelain).Count -ne 0) {
    throw 'Product checkout must be clean before packaging source.'
}

$python = Get-Command python -ErrorAction Stop
$pythonVersion = (& $python.Source --version).Trim()
if ($LASTEXITCODE -ne 0 -or $pythonVersion -cne 'Python 3.13.17') {
    throw "Expected Python 3.13.17; found $pythonVersion"
}
$pyinstallerVersion = (& python -m PyInstaller --version).Trim()
if ($LASTEXITCODE -ne 0 -or $pyinstallerVersion -cne '6.22.3') {
    throw "Expected PyInstaller 6.22.3; found $pyinstallerVersion"
}

$env:EXPECTED_PRODUCT_SHA = $expectedProductSha
$env:PRODUCT_CHECKOUT = $productRoot
$env:PYTHONDONTWRITEBYTECODE = '1'
python (Join-Path $toolRoot 'tools\verify_zd_final_safety_uat01_source.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m pytest -q -p no:cacheprovider (Join-Path $toolRoot 'tests\test_zd_final_safety_uat01_policy.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m py_compile `
    (Join-Path $toolRoot 'tools\zd_final_safety_uat01_runner.py') `
    (Join-Path $toolRoot 'tools\zd_final_safety_uat01_ntstatus.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$runRoot = Join-Path $env:RUNNER_TEMP "zd-final-safety-uat01-build-$($env:GITHUB_RUN_ID)-$($env:GITHUB_RUN_ATTEMPT)"
if (Test-Path -LiteralPath $runRoot) { throw "Refusing to reuse build directory: $runRoot" }
New-Item -ItemType Directory -Path $runRoot | Out-Null
$distRoot = Join-Path $runRoot 'dist'
$workRoot = Join-Path $runRoot 'work'
$specRoot = Join-Path $runRoot 'spec'
$programRoot = Join-Path $distRoot 'ZD-Final-Safety-UAT01'
$bundleRoot = Join-Path $runRoot 'bundle-source'
New-Item -ItemType Directory -Path @($distRoot, $workRoot, $specRoot, $bundleRoot) | Out-Null
$pipFreeze = @(& python -m pip freeze)
if ($LASTEXITCODE -ne 0) { throw 'Could not record exact build dependencies.' }
[IO.File]::WriteAllLines((Join-Path $runRoot 'build-dependencies.txt'), $pipFreeze, [Text.Encoding]::UTF8)

$sourcePackage = Join-Path $bundleRoot 'zd_source'
New-Item -ItemType Directory -Path (Join-Path $sourcePackage 'tests') -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $productRoot 'src') -Destination (Join-Path $sourcePackage 'src') -Recurse
Copy-Item -LiteralPath (Join-Path $productRoot 'tests\test_v03b.py') -Destination (Join-Path $sourcePackage 'tests\test_v03b.py')

$forbiddenFiles = @(Get-ChildItem -LiteralPath $bundleRoot -Recurse -File | Where-Object {
    $_.Name -match '(?i)(^SuperBrain\.exe$|\.sqlite(?:3)?$|\.db$|\.log$|^\.env)'
})
if ($forbiddenFiles.Count -gt 0) {
    throw "Unexpected executable or data file in tool source bundle: $($forbiddenFiles[0].Name)"
}

$entry = Join-Path $toolRoot 'tools\zd_final_safety_uat01_runner.py'
$productSrc = Join-Path $productRoot 'src'
$args = @(
    '-m', 'PyInstaller', '--clean', '--noconfirm', '--onedir', '--console',
    '--name', 'ZD-Final-Safety-UAT01', '--contents-directory', '_internal',
    '--distpath', $distRoot, '--workpath', $workRoot, '--specpath', $specRoot,
    '--paths', $toolRoot, '--paths', (Join-Path $toolRoot 'tools'), '--paths', $productSrc,
    '--hidden-import', 'pytest', '--hidden-import', 'unittest.mock', '--collect-all', '_pytest',
    '--hidden-import', 'zd_final_safety_uat01_ntstatus',
    '--hidden-import', 'super_brain.file_operations',
    '--hidden-import', 'super_brain.authorization_lock',
    '--hidden-import', 'super_brain.permissions',
    '--hidden-import', 'super_brain.single_instance',
    '--hidden-import', 'super_brain.storage',
    '--hidden-import', 'super_brain.tasking',
    '--add-data', "$($sourcePackage);zd_source",
    $entry
)
& python @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (-not (Test-Path -LiteralPath (Join-Path $programRoot 'ZD-Final-Safety-UAT01.exe') -PathType Leaf)) {
    throw 'Diagnostic executable was not produced.'
}
if (Test-Path -LiteralPath (Join-Path $programRoot 'SuperBrain.exe')) {
    throw 'A product executable must never be included in the safety tester.'
}

$metadata = [ordered]@{
    purpose = 'Standalone isolated diagnostic for seven native Windows file-operation tests'
    product_source_sha = $productSha
    tool_source_sha = $toolSha
    tool_version = '1.0.0'
    bundle_scope = 'seven isolated Windows native file-operation tests; no product EXE'
    build_utc = [DateTime]::UtcNow.ToString('o')
    runner = 'windows-2022'
    python = $pythonVersion
    pyinstaller = $pyinstallerVersion
    test_dependency = 'pytest==8.4.2'
}
$metadataPath = Join-Path $programRoot 'BUILD-METADATA.json'
[IO.File]::WriteAllText($metadataPath, ($metadata | ConvertTo-Json -Depth 5) + "`n", [Text.UTF8Encoding]::new($false))

$manifestPath = Join-Path $programRoot 'BUNDLE-SHA256SUMS.txt'
$manifestLines = @(Get-ChildItem -LiteralPath $programRoot -Recurse -File |
    Where-Object { $_.FullName -cne $manifestPath } |
    Sort-Object { $_.FullName } |
    ForEach-Object {
        $relative = [IO.Path]::GetRelativePath($programRoot, $_.FullName).Replace('\', '/')
        $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $relative"
    })
if ($manifestLines.Count -eq 0) { throw 'Bundle manifest is empty.' }
[IO.File]::WriteAllLines($manifestPath, $manifestLines, [Text.Encoding]::ASCII)

$exePath = Join-Path $programRoot 'ZD-Final-Safety-UAT01.exe'
& $exePath --self-check
if ($LASTEXITCODE -ne 0) { throw "Packaged self-check failed with exit code $LASTEXITCODE" }

$collectionLog = Join-Path $runRoot 'PACKAGED-TEST-COLLECTION.txt'
& $exePath --verify-test-collection 2>&1 | Tee-Object -FilePath $collectionLog
$collectionExitCode = $LASTEXITCODE
if ($collectionExitCode -ne 0) {
    throw "Packaged EXE test collection failed with exit code $collectionExitCode"
}
$collectionText = [IO.File]::ReadAllText($collectionLog)
foreach ($requiredLine in @(
    'COLLECTED_TESTS=7/7',
    'IMPORT_ERRORS=0',
    'TESTS_EXECUTED=NO',
    'PACKAGED_TEST_COLLECTION=PASS'
)) {
    if (-not $collectionText.Contains($requiredLine)) {
        throw "Packaged collection evidence is incomplete: $requiredLine"
    }
}

$zipPath = Join-Path $runRoot "ZD-Final-Safety-UAT01-$toolSha.zip"
if (Test-Path -LiteralPath $zipPath) { throw 'Refusing to overwrite a diagnostic ZIP.' }
[IO.Compression.ZipFile]::CreateFromDirectory($programRoot, $zipPath, [IO.Compression.CompressionLevel]::Optimal, $false)
$zipHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
$exeHash = (Get-FileHash -LiteralPath $exePath -Algorithm SHA256).Hash.ToLowerInvariant()
$checksumPath = "$zipPath.sha256"
[IO.File]::WriteAllText($checksumPath, "$zipHash  $([IO.Path]::GetFileName($zipPath))`n", [Text.Encoding]::ASCII)
$reportPath = Join-Path $runRoot 'BUILD-RESULT.txt'
$report = @(
    "PRODUCT_SOURCE_SHA=$productSha"
    "TOOL_SOURCE_SHA=$toolSha"
    "PYTHON=$pythonVersion"
    "PYINSTALLER=$pyinstallerVersion"
    "BUNDLE_FILE_COUNT=$($manifestLines.Count)"
    "EXE_SHA256=$exeHash"
    "ZIP_SHA256=$zipHash"
    "SELF_CHECK=PASS; NO TESTS RUN"
    "PACKAGED_EXE_COLLECTION=7/7 PASS; IMPORT_ERRORS=0; TESTS_EXECUTED=NO"
    'PRODUCT_EXE_INCLUDED=NO'
)
[IO.File]::WriteAllLines($reportPath, $report, [Text.Encoding]::UTF8)
Write-Output ($report -join "`n")
Write-Output "ZIP_PATH=$zipPath"
Write-Output "CHECKSUM_PATH=$checksumPath"
Write-Output "BUILD_RESULT_PATH=$reportPath"
Write-Output "COLLECTION_LOG_PATH=$collectionLog"
