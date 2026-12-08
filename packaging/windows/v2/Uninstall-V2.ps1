$ErrorActionPreference = "Stop"
$expectedInstall = Join-Path $env:LOCALAPPDATA "Programs/ZhangdengV2"
$installFull = [IO.Path]::GetFullPath($expectedInstall)
if (((Split-Path -Leaf $installFull) -ne "ZhangdengV2") -or ($installFull -eq [IO.Path]::GetPathRoot($installFull))) {
    throw "为防止误删，只能移除专用的掌灯程序安装目录。"
}
if (-not (Test-Path -LiteralPath $installFull -PathType Container)) {
    throw "未找到掌灯安装目录：$installFull"
}
foreach ($required in @(
    (Join-Path $installFull "app/ZhangdengV2.exe"),
    (Join-Path $installFull "migration/MigrationWizard.exe"),
    (Join-Path $installFull "src/super_brain/storage.py"),
    (Join-Path $installFull "Uninstall-V2.ps1")
)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "缺少预期的产品文件标记。为防止误删，已停止卸载：$required"
    }
}
Write-Host "本次仅移除掌灯程序文件及本产品快捷方式；LOCALAPPDATA\ZhangdengV2\profile 中的本地个人资料会保留。"
$confirmation = Read-Host "请输入“确认卸载掌灯”继续"
if ($confirmation -cne "确认卸载掌灯") {
    Write-Host "已取消；没有移除任何文件。"
    exit 0
}

$startMenuFull = [IO.Path]::GetFullPath((Join-Path $env:APPDATA "Microsoft/Windows/Start Menu/Programs/掌灯 V2"))
$desktopFull = [IO.Path]::GetFullPath([Environment]::GetFolderPath("Desktop"))
$expectedTargets = @{
    (Join-Path $startMenuFull "掌灯 V2.lnk") = [IO.Path]::GetFullPath((Join-Path $installFull "app/ZhangdengV2.exe"))
    (Join-Path $startMenuFull "迁移旧版资料.lnk") = [IO.Path]::GetFullPath((Join-Path $installFull "migration/MigrationWizard.exe"))
    (Join-Path $desktopFull "掌灯 V2.lnk") = [IO.Path]::GetFullPath((Join-Path $installFull "app/ZhangdengV2.exe"))
}
$shell = New-Object -ComObject WScript.Shell
try {
    foreach ($shortcutPath in $expectedTargets.Keys) {
        if (-not (Test-Path -LiteralPath $shortcutPath -PathType Leaf)) { continue }
        $shortcut = $shell.CreateShortcut($shortcutPath)
        try {
            $target = [IO.Path]::GetFullPath([string]$shortcut.TargetPath)
            if ($target -ieq $expectedTargets[$shortcutPath]) {
                Remove-Item -LiteralPath $shortcutPath
            }
        }
        finally {
            if ($shortcut) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut) }
        }
    }
}
finally {
    if ($shell) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) }
}
if ((Test-Path -LiteralPath $startMenuFull -PathType Container) -and -not (Get-ChildItem -LiteralPath $startMenuFull -Force | Select-Object -First 1)) {
    Remove-Item -LiteralPath $startMenuFull
}
if ([IO.Path]::GetFullPath($installFull).TrimEnd('\') -ine [IO.Path]::GetFullPath($expectedInstall).TrimEnd('\')) {
    throw "安装路径与当前用户的产品位置不一致。为防止误删，已停止递归移除。"
}
$reparseEntry = Get-ChildItem -LiteralPath $installFull -Force -Recurse | Where-Object {
    ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0
} | Select-Object -First 1
if ($reparseEntry -or ((Get-Item -LiteralPath $installFull).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "安装目录中包含特殊链接或系统映射。为防止误删，已安全停止卸载。"
}
Remove-Item -LiteralPath $installFull -Recurse -Force
Write-Host "掌灯程序文件已移除；本地个人资料已保留。"
