$ErrorActionPreference = "Stop"
$expectedInstall = Join-Path $env:LOCALAPPDATA "Programs/ZhangdengV2"
$installFull = [IO.Path]::GetFullPath($expectedInstall)
if (((Split-Path -Leaf $installFull) -ne "ZhangdengV2") -or ($installFull -eq [IO.Path]::GetPathRoot($installFull))) {
    throw "Refusing to remove anything except a dedicated ZhangdengV2 installation directory."
}
if (-not (Test-Path -LiteralPath $installFull -PathType Container)) {
    throw "Installation directory was not found: $installFull"
}
foreach ($required in @(
    (Join-Path $installFull "app/ZhangdengV2.exe"),
    (Join-Path $installFull "migration/MigrationWizard.exe"),
    (Join-Path $installFull "src/super_brain/storage.py"),
    (Join-Path $installFull "Uninstall-V2.ps1")
)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "Expected product install marker is missing; refusing removal: $required"
    }
}
Write-Host "Only application files and shortcuts will be removed. V2 profile data under LOCALAPPDATA\ZhangdengV2\profile is kept."
$confirmation = Read-Host "Type REMOVE V2 APPLICATION FILES to continue"
if ($confirmation -cne "REMOVE V2 APPLICATION FILES") {
    Write-Host "Cancelled; no files were removed."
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
    throw "Install path does not match the per-user product location; refusing recursive removal."
}
$reparseEntry = Get-ChildItem -LiteralPath $installFull -Force -Recurse | Where-Object {
    ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0
} | Select-Object -First 1
if ($reparseEntry -or ((Get-Item -LiteralPath $installFull).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "The install tree contains a reparse point; refusing recursive removal."
}
Remove-Item -LiteralPath $installFull -Recurse -Force
Write-Host "Application files removed. V2 profile data was preserved."
