[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$CompilerDir,
    [Parameter(Mandatory=$true)][string]$SourceZip,
    [Parameter(Mandatory=$true)][string]$OutputDir,
    [Parameter(Mandatory=$true)][string]$Python
)
$ErrorActionPreference = 'Stop'
$iss = Join-Path $PSScriptRoot 'Zhangdeng-V2.iss'
$issText = Get-Content -LiteralPath $iss -Raw
if ($issText -match '(?i)IsolationProbe|InjectFailure|FailProbe|ProbeRoot|ProbeMarker') {
    throw 'Formal installer source contains a test-only or failure-injection switch'
}
$compiler = Join-Path $CompilerDir 'ISCC.exe'
$compilerDll = Join-Path $CompilerDir 'ISCmplr.dll'
$expected = @{
    $compiler = 'f02fa0e5f237b47d7ed1edae9b991866ec94fe02af61eb6a73e94f92fe8e0604'
    $compilerDll = '236555054ca65194c69544b4ef1d49ea345259745f5c4a2005aca7b5674e7cff'
}
foreach ($file in $expected.Keys) {
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected[$file]) {
        throw "Compiler identity mismatch: $file"
    }
}
$sig = Get-AuthenticodeSignature -LiteralPath $compiler
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Pyrsys B.V.') {
    throw 'Compiler signature could not be verified'
}
if (Test-Path -LiteralPath $OutputDir) { throw 'Output directory must be new' }
$null = New-Item -ItemType Directory -Path $OutputDir
$OutputDir = (Resolve-Path -LiteralPath $OutputDir).Path
$work = Join-Path $OutputDir 'payload-build'
& $Python (Join-Path $PSScriptRoot 'prepare_payload.py') $SourceZip $work
if ($LASTEXITCODE -ne 0) { throw 'Payload preparation failed' }
$stage = Join-Path $work 'unified-payload'
$manifest = Get-Content -LiteralPath (Join-Path $work 'payload-manifest.json') -Raw | ConvertFrom-Json
Add-Type -AssemblyName System.Drawing
$iconPath = Join-Path $stage 'payload\src\super_brain\assets\zhangdeng\ico\zhangdeng_windows_adaptive_dark.ico'
$wizardImage = Join-Path $work 'wizard.bmp'
$wizardSmallImage = Join-Path $work 'wizard-small.png'
$icon = [Drawing.Icon]::new($iconPath, 96, 96)
$bitmap = [Drawing.Bitmap]::new(164, 314)
$graphics = [Drawing.Graphics]::FromImage($bitmap)
$smallBitmap = [Drawing.Bitmap]::new(147, 147, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
$smallGraphics = [Drawing.Graphics]::FromImage($smallBitmap)
try {
    $graphics.Clear([Drawing.ColorTranslator]::FromHtml('#DDEEFF'))
    $graphics.DrawIcon($icon, 34, 109)
    $bitmap.Save($wizardImage, [Drawing.Imaging.ImageFormat]::Bmp)
    $smallGraphics.Clear([Drawing.ColorTranslator]::FromHtml('#DDEEFF'))
    $smallGraphics.DrawIcon($icon, [Drawing.Rectangle]::new(15, 15, 117, 117))
    $smallBitmap.Save($wizardSmallImage, [Drawing.Imaging.ImageFormat]::Png)
} finally {
    $smallGraphics.Dispose(); $smallBitmap.Dispose(); $graphics.Dispose(); $bitmap.Dispose(); $icon.Dispose()
}
$log = Join-Path $OutputDir 'compiler.log'
$arguments = @("/DPayloadDir=$stage", '/DPayloadId=d-b6e13138', "/DOutputPath=$OutputDir", "/DMaxRelativeLength=$($manifest.max_relative_length)", "/DWizardImage=$wizardImage", "/DWizardSmallImage=$wizardSmallImage", $iss)
& $compiler @arguments *> $log
if ($LASTEXITCODE -ne 0) { throw "Compiler failed; see $log" }
$portable = Join-Path $work 'Zhangdeng-V2-Diagnostic-Portable.zip'
Move-Item -LiteralPath $portable -Destination (Join-Path $OutputDir 'Zhangdeng-V2-Diagnostic-Portable.zip')
@(
    (Join-Path $OutputDir 'Zhangdeng-V2-Setup.exe'),
    (Join-Path $OutputDir 'Zhangdeng-V2-Diagnostic-Portable.zip'),
    (Join-Path $work 'payload-manifest.json'), $compiler, $compilerDll,
    $iss, (Join-Path $PSScriptRoot 'build_installer.ps1'),
    (Join-Path $PSScriptRoot 'prepare_payload.py'), (Join-Path $PSScriptRoot 'verify_payload.py'),
    $wizardImage, $wizardSmallImage
) | ForEach-Object { Get-FileHash -LiteralPath $_ -Algorithm SHA256 } |
    Select-Object Path,Hash | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $OutputDir 'build-identities.json') -Encoding utf8
