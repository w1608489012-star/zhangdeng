[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
if ($env:OS -ne "Windows_NT") { throw "此烟测脚本只可在 Windows 运行。" }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "请在标准用户 PowerShell 中运行；此测试不需要管理员权限。"
}
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "未找到 Python Launcher 'py'；请先完成 Windows 预检。" }

$preflightLocation = Get-Location
try {
    Set-Location -LiteralPath $projectRoot
    $preflightText = & py -3 (Join-Path $projectRoot "tools\windows_preflight.py")
    if ($LASTEXITCODE -notin @(0, 2, 3)) { throw "Windows 预检脚本启动失败。" }
    $preflight = ($preflightText -join "`n") | ConvertFrom-Json
    if ($preflight.result -ne "READY_FOR_MANUAL_CHECKS") {
        throw "预检结果为 $($preflight.result)；没有创建隔离测试目录。"
    }
}
finally {
    Set-Location -LiteralPath $preflightLocation
}

$accountConfirmation = Read-Host "请人工确认当前 Windows 账户类型为标准用户（非管理员组），输入 STANDARD USER"
if ($accountConfirmation -cne "STANDARD USER") { throw "未确认标准用户账户；没有创建隔离测试目录。" }
$confirmation = Read-Host "此脚本会在 TEMP 创建隔离测试数据并打开 GUI。输入 RUN ISOLATED G6A 继续"
if ($confirmation -cne "RUN ISOLATED G6A") { throw "未确认；未创建测试目录。" }

$testRoot = Join-Path $env:TEMP ("SuperBrain-G6A-" + [guid]::NewGuid().ToString("N"))
if (Test-Path -LiteralPath $testRoot) { throw "随机测试目录已存在；拒绝复用。" }
$localAppData = Join-Path $testRoot "LocalAppData"
$markerPath = Join-Path $testRoot ".superbrain-g6a-test-owned"
$markerText = "SB-008B-G6A isolated synthetic test data; not user production data.`n"

$savedLocalAppData = $env:LOCALAPPDATA
$savedPythonPath = $env:PYTHONPATH
$savedTestRoot = $env:SB_G6A_TEST_ROOT
Push-Location -LiteralPath $projectRoot
try {
    New-Item -ItemType Directory -Path $testRoot | Out-Null
    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($markerPath, $markerText, $utf8NoBom)
    $env:LOCALAPPDATA = $localAppData
    $env:SB_G6A_TEST_ROOT = $testRoot
    $env:PYTHONPATH = Join-Path $projectRoot "src"

    & py -3 (Join-Path $projectRoot "tools\seed_g6a_test_data.py")
    if ($LASTEXITCODE -ne 0) { throw "合成测试数据准备失败；数据仅位于本次 TEMP 沙箱。" }

    Write-Host "即将以进程级 LOCALAPPDATA 覆盖运行最强大脑。正式 %LOCALAPPDATA% 未被修改。"
    Write-Host "不要输入真实笔记，不要连接本地 AI；关闭应用后按 README 清理生成的临时目录。"
    & py -3 -m super_brain
    if ($LASTEXITCODE -ne 0) { throw "应用退出码为 $LASTEXITCODE；检查测试沙箱内的本地界面与日志。" }
}
finally {
    Pop-Location
    if ($null -eq $savedLocalAppData) { Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue }
    else { $env:LOCALAPPDATA = $savedLocalAppData }
    if ($null -eq $savedPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
    else { $env:PYTHONPATH = $savedPythonPath }
    if ($null -eq $savedTestRoot) { Remove-Item Env:SB_G6A_TEST_ROOT -ErrorAction SilentlyContinue }
    else { $env:SB_G6A_TEST_ROOT = $savedTestRoot }
    if (Test-Path -LiteralPath $testRoot) {
        Write-Host "本次创建的临时沙箱已保留：$testRoot"
        Write-Host "检查完毕后使用 Cleanup-G6A-TestData.ps1 并确认删除。"
    }
}

Write-Host "隔离烟测结束。临时数据目录由本脚本创建，已保留供检查：$testRoot"
Write-Host "正式数据路径未传入子进程；没有安装服务、开机项、模型或运行依赖。"
