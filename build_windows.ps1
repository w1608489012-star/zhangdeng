[CmdletBinding()]
param(
    [switch]$OfflineBuild
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

# PyInstaller 6.22.3 is the validated build pin for the bundled Tcl/Tk 9
# resources. User-provided Windows 10 evidence reports startup failure with
# 6.16.0 and successful startup with 6.22.3; this script still requires a new
# build and isolated smoke run on the target Windows environment.
$requiredPyInstallerVersion = "6.22.3"

if ($env:OS -ne "Windows_NT") {
    throw "PyInstaller onedir 构建必须在 Windows 上执行；不会尝试跨平台构建。"
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "请使用标准用户运行构建；本项目不需要管理员权限。"
}

$pythonLauncher = Get-Command py -ErrorAction Stop
$pythonVersion = & $pythonLauncher.Source -3 -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ($LASTEXITCODE -ne 0) { throw "无法通过 'py -3' 读取 Python 版本。" }
$versionParts = $pythonVersion.Trim().Split('.')
if ([int]$versionParts[0] -lt 3 -or
    ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 10)) {
    throw "源码要求 Python 3.10 或更高版本；当前为 $pythonVersion。"
}

$buildPython = Join-Path $PSScriptRoot ".build-env\Scripts\python.exe"
$distCandidate = Join-Path $PSScriptRoot "dist\SuperBrain"
$workCandidate = Join-Path $PSScriptRoot "build\SuperBrain"
$specCandidate = Join-Path $PSScriptRoot "SuperBrain.spec"
if ((Test-Path -LiteralPath $distCandidate) -or
    (Test-Path -LiteralPath $workCandidate) -or
    (Test-Path -LiteralPath $specCandidate)) {
    throw "发现已有 PyInstaller 输出/中间成果；为保护现有工作，拒绝覆盖。请先备份或人工移出后再构建。"
}
if ($OfflineBuild) {
    if (-not (Test-Path -LiteralPath $buildPython -PathType Leaf)) {
        throw "离线模式需要已存在的项目内 .build-env；未安装任何依赖。"
    }
    $installedVersion = & $buildPython -c "import PyInstaller; print(PyInstaller.__version__)"
    if ($LASTEXITCODE -ne 0 -or $installedVersion.Trim() -ne $requiredPyInstallerVersion) {
        throw "离线模式要求项目内已有 PyInstaller $requiredPyInstallerVersion；未尝试联网。"
    }
    Write-Host "离线构建：复用项目内已安装的 PyInstaller $requiredPyInstallerVersion。"
}
else {
    Write-Warning "下一步将在项目目录 .build-env 中创建/使用独立构建环境，并安装 requirements-build.txt 中固定的 PyInstaller $requiredPyInstallerVersion。pip 可能访问网络；此操作不安装运行依赖、不请求管理员权限，也不修改用户数据库。"
    $confirmation = Read-Host "若你明确允许本次构建期依赖安装（可能联网），请输入 ALLOW PYINSTALLER BUILD INSTALL"
    if ($confirmation -cne "ALLOW PYINSTALLER BUILD INSTALL") {
        throw "未确认构建期依赖安装；没有创建构建环境或运行 pip。"
    }
    if (-not (Test-Path -LiteralPath $buildPython -PathType Leaf)) {
        & $pythonLauncher.Source -3 -m venv (Join-Path $PSScriptRoot ".build-env")
        if ($LASTEXITCODE -ne 0) { throw "无法在项目目录创建隔离构建环境。" }
    }
    & $buildPython -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot "requirements-build.txt")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建期依赖安装失败。" }
}

$brandAssetPath = Join-Path $PSScriptRoot "src\super_brain\assets\zhangdeng"
$brandIconPath = Join-Path $brandAssetPath "ico\zhangdeng_windows_adaptive_dark.ico"
& $buildPython -m PyInstaller `
    --clean `
    --noconfirm `
    --windowed `
    --onedir `
    --name SuperBrain `
    --icon $brandIconPath `
    --add-data "$($brandAssetPath);super_brain/assets/zhangdeng" `
    --collect-all tzdata `
    --paths (Join-Path $PSScriptRoot "src") `
    (Join-Path $PSScriptRoot "run_super_brain.py")
if ($LASTEXITCODE -ne 0) { throw "Windows onedir 构建失败。" }

Write-Host "候审文件夹：$(Join-Path $PSScriptRoot 'dist\SuperBrain')"
Write-Warning "本脚本不签名、不安装、不创建服务或开机项。未在 Windows 实际启动验证前，不得把该目录称为已验收包。"
