param(
    [string]$Python = "python",
    [ValidateSet("900x650", "1366x768", "1920x1080")]
    [string]$WindowSize = "1366x768",
    [ValidateSet("sky", "night")]
    [string]$Theme = "sky",
    [ValidateSet("standard", "compact")]
    [string]$Density = "standard"
)

$ErrorActionPreference = "Stop"

$pythonVersion = & $Python -B -c "import sys; print('.'.join(map(str, sys.version_info[:3])))"
if ($LASTEXITCODE -ne 0 -or $pythonVersion.Trim() -ne "3.12.4") {
    throw "V0.15 sample requires Python 3.12.4; found '$($pythonVersion.Trim())'."
}

$pysideVersion = & $Python -B -c "import PySide6; print(PySide6.__version__)"
if ($LASTEXITCODE -ne 0 -or $pysideVersion.Trim() -ne "6.8.3") {
    throw "V0.15 sample requires PySide6 6.8.3; found '$($pysideVersion.Trim())'."
}

$dimensions = $WindowSize -split "x"
$width = [int]$dimensions[0]
$height = [int]$dimensions[1]
$runner = Join-Path $PSScriptRoot "run_v015_native.py"

& $Python -B $runner --visible --width $width --height $height --theme $Theme --density $Density
exit $LASTEXITCODE
