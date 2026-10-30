[CmdletBinding()]
param(
    [switch]$SmokeTest,
    [ValidateRange(5, 60)]
    [int]$SmokeTimeoutSeconds = 30
)

$ErrorActionPreference = 'Stop'

function Get-NormalizedPath([string]$Path) {
    return [System.IO.Path]::GetFullPath($Path).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
}

function Test-PathBelow([string]$Parent, [string]$Child) {
    $parentPath = (Get-NormalizedPath $Parent) + [System.IO.Path]::DirectorySeparatorChar
    $childPath = Get-NormalizedPath $Child
    return $childPath.StartsWith($parentPath, [System.StringComparison]::OrdinalIgnoreCase)
}

function Assert-NoReparseComponents([string]$Path) {
    $cursor = Get-NormalizedPath $Path
    while (-not [string]::IsNullOrWhiteSpace($cursor)) {
        if (Test-Path -LiteralPath $cursor) {
            $item = Get-Item -LiteralPath $cursor -Force
            if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "候审路径包含符号链接或目录联接，已停止：$cursor"
            }
        }
        $parent = [System.IO.Directory]::GetParent($cursor)
        if ($null -eq $parent) { break }
        $cursor = $parent.FullName
    }
}

$packageRoot = Get-NormalizedPath $PSScriptRoot
$exePath = Join-Path $packageRoot 'SuperBrain\SuperBrain.exe'
if (-not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
    throw '候审程序缺失；请完整解压 ZIP 后，从包目录运行 Run-Candidate.ps1。'
}

$originalLocal = $env:LOCALAPPDATA
if ([string]::IsNullOrWhiteSpace($originalLocal)) {
    $originalLocal = [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
}
if ([string]::IsNullOrWhiteSpace($originalLocal)) { throw '无法确定原 Windows 本地应用数据目录；拒绝启动。' }
$originalAppData = $env:APPDATA
if ([string]::IsNullOrWhiteSpace($originalAppData)) {
    $originalAppData = [Environment]::GetFolderPath([Environment+SpecialFolder]::ApplicationData)
}
$originalSuperBrainData = Join-Path $originalLocal 'SuperBrain'

$candidateRoot = Join-Path $packageRoot 'candidate-data'
$isolatedLocal = Join-Path $candidateRoot 'Local'
$isolatedRoaming = Join-Path $candidateRoot 'Roaming'
$isolatedTemp = Join-Path $candidateRoot 'Temp'
$candidateSuperBrainData = Join-Path $isolatedLocal 'SuperBrain'

Assert-NoReparseComponents $packageRoot
$defaultPath = Get-NormalizedPath $originalSuperBrainData
$candidatePath = Get-NormalizedPath $candidateSuperBrainData
if ($candidatePath.Equals($defaultPath, [System.StringComparison]::OrdinalIgnoreCase) -or
    (Test-PathBelow $defaultPath $candidatePath) -or
    (Test-PathBelow $candidatePath $defaultPath)) {
    throw '候审数据目录与原 SuperBrain 数据目录重叠；请将 ZIP 解压到独立普通文件夹后重试。'
}

foreach ($directory in @($candidateRoot, $isolatedLocal, $isolatedRoaming, $isolatedTemp)) {
    if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
        New-Item -ItemType Directory -Path $directory | Out-Null
    }
    Assert-NoReparseComponents $directory
}

$process = $null
if ($SmokeTest) {
    $deadline = [DateTime]::UtcNow.AddSeconds($SmokeTimeoutSeconds)
    try {
        $savedLocal = $env:LOCALAPPDATA
        $savedAppData = $env:APPDATA
        $savedTemp = $env:TEMP
        $savedTmp = $env:TMP
        try {
            $env:LOCALAPPDATA = $isolatedLocal
            $env:APPDATA = $isolatedRoaming
            $env:TEMP = $isolatedTemp
            $env:TMP = $isolatedTemp
            $process = Start-Process -FilePath $exePath -WorkingDirectory $packageRoot -PassThru
        }
        finally {
            if ($null -eq $savedLocal) { Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue } else { $env:LOCALAPPDATA = $savedLocal }
            if ($null -eq $savedAppData) { Remove-Item Env:APPDATA -ErrorAction SilentlyContinue } else { $env:APPDATA = $savedAppData }
            if ($null -eq $savedTemp) { Remove-Item Env:TEMP -ErrorAction SilentlyContinue } else { $env:TEMP = $savedTemp }
            if ($null -eq $savedTmp) { Remove-Item Env:TMP -ErrorAction SilentlyContinue } else { $env:TMP = $savedTmp }
        }

        $configPath = Join-Path $candidateSuperBrainData 'config.ini'
        $databasePath = Join-Path $candidateSuperBrainData 'super-brain.sqlite3'
        while ([DateTime]::UtcNow -lt $deadline) {
            $process.Refresh()
            if ($process.HasExited) { throw "候审程序未能进入 Tk 主循环，进程退出码：$($process.ExitCode)" }
            if ((Test-Path -LiteralPath $configPath -PathType Leaf) -and
                (Test-Path -LiteralPath $databasePath -PathType Leaf)) { break }
            Start-Sleep -Milliseconds 250
        }
        if (-not (Test-Path -LiteralPath $configPath -PathType Leaf) -or
            -not (Test-Path -LiteralPath $databasePath -PathType Leaf)) {
            throw '候审程序启动超时，未在隔离目录建立配置和数据库。'
        }
        Write-Host 'PASS: packaged Tk app remained active and created config/database under candidate-data only.'
    }
    finally {
        if ($null -ne $process) {
            $process.Refresh()
            if (-not $process.HasExited) {
                $closed = $process.CloseMainWindow()
                if (-not $closed -or -not $process.WaitForExit(5000)) {
                    $process.Refresh()
                    if (-not $process.HasExited) {
                        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
                        $null = $process.WaitForExit(10000)
                    }
                }
                $process.Refresh()
                if (-not $process.HasExited) { throw 'Runner smoke process did not exit; refusing to package its open data directory.' }
            }
        }
    }
    return
}

$savedLocal = $env:LOCALAPPDATA
$savedAppData = $env:APPDATA
$savedTemp = $env:TEMP
$savedTmp = $env:TMP
try {
    $env:LOCALAPPDATA = $isolatedLocal
    $env:APPDATA = $isolatedRoaming
    $env:TEMP = $isolatedTemp
    $env:TMP = $isolatedTemp
    $process = Start-Process -FilePath $exePath -WorkingDirectory $packageRoot -PassThru -Wait
}
finally {
    if ($null -eq $savedLocal) { Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue } else { $env:LOCALAPPDATA = $savedLocal }
    if ($null -eq $savedAppData) { Remove-Item Env:APPDATA -ErrorAction SilentlyContinue } else { $env:APPDATA = $savedAppData }
    if ($null -eq $savedTemp) { Remove-Item Env:TEMP -ErrorAction SilentlyContinue } else { $env:TEMP = $savedTmp }
    if ($null -eq $savedTmp) { Remove-Item Env:TMP -ErrorAction SilentlyContinue } else { $env:TMP = $savedTmp }
}
$process.Refresh()
Write-Host "候审程序已退出，退出码：$($process.ExitCode)"
