$ErrorActionPreference = "Stop"
$packageRoot = Split-Path -Parent $PSCommandPath
$expectedInstall = Join-Path $env:LOCALAPPDATA "Programs/ZhangdengV2"
$installFull = [IO.Path]::GetFullPath($expectedInstall)
$installLeaf = Split-Path -Leaf $installFull
$payloadApp = Join-Path $packageRoot "payload/app"
$payloadMigration = Join-Path $packageRoot "payload/migration"
$payloadSource = Join-Path $packageRoot "payload/src"
$appExe = Join-Path $payloadApp "ZhangdengV2.exe"
$migrationExe = Join-Path $payloadMigration "MigrationWizard.exe"

function Assert-OrdinaryAncestor([string]$Path) {
    $current = [IO.DirectoryInfo]::new([IO.Path]::GetFullPath($Path))
    while ($null -ne $current) {
        if ($current.Exists -and ($current.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "安装路径包含重解析点；没有开始安装。"
        }
        $current = $current.Parent
    }
}

function Assert-OrdinaryPayload([string]$Path) {
    $pending = [Collections.Generic.Stack[string]]::new()
    $pending.Push($Path)
    while ($pending.Count -gt 0) {
        $entry = Get-Item -LiteralPath $pending.Pop() -Force
        if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "安装包包含重解析点；没有开始安装。"
        }
        if ($entry.PSIsContainer) {
            foreach ($child in Get-ChildItem -LiteralPath $entry.FullName -Force) {
                if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                    throw "安装包包含重解析点；没有开始安装。"
                }
                if ($child.PSIsContainer) { $pending.Push($child.FullName) }
            }
        }
    }
}

if ($env:OS -ne "Windows_NT") { throw "此安装包仅支持 Windows。" }
if ($installLeaf -ne "ZhangdengV2" -or $installFull -eq [IO.Path]::GetPathRoot($installFull)) {
    throw "当前用户的安装位置无效；没有复制任何文件。"
}
if ((-not (Test-Path -LiteralPath $appExe -PathType Leaf)) -or (-not (Test-Path -LiteralPath $migrationExe -PathType Leaf))) {
    throw "安装包内容不完整；尚未开始安装。"
}
if (-not (Test-Path -LiteralPath (Join-Path $payloadSource "super_brain/storage.py") -PathType Leaf)) {
    throw "安装所需的本地运行组件不完整；尚未开始安装。"
}
if (Test-Path -LiteralPath $installFull) {
    throw "安装目标已存在。为避免覆盖或合并现有内容，安装已停止：$installFull"
}
Assert-OrdinaryAncestor (Split-Path -Parent $installFull)
foreach ($payloadPath in @($payloadApp, $payloadMigration, $payloadSource,
    (Join-Path $packageRoot "Uninstall-V2.ps1"), (Join-Path $packageRoot "THIRD_PARTY_NOTICES.txt"),
    (Join-Path $packageRoot "licenses"), (Join-Path $packageRoot "sbom.cdx.json"))) {
    Assert-OrdinaryPayload $payloadPath
}
$startMenuFull = [IO.Path]::GetFullPath((Join-Path $env:APPDATA "Microsoft/Windows/Start Menu/Programs/掌灯 V2"))
$desktopFull = [IO.Path]::GetFullPath([Environment]::GetFolderPath("Desktop"))
$shortcutPaths = @(
    (Join-Path $startMenuFull "掌灯 V2.lnk"),
    (Join-Path $startMenuFull "迁移旧版资料.lnk"),
    (Join-Path $desktopFull "掌灯 V2.lnk")
)
if ($shortcutPaths | Where-Object { Test-Path -LiteralPath $_ }) {
    throw "同名快捷方式已存在。为避免覆盖，安装已停止。"
}

$stageFull = Join-Path (Split-Path -Parent $installFull) (".ZhangdengV2-install-" + [Guid]::NewGuid().ToString("N"))
$published = $false
New-Item -ItemType Directory -Path $stageFull -ErrorAction Stop | Out-Null
try {
    # Publish only after all application files have been staged. Directory.Move
    # refuses an existing destination, including one created after the check.
    Copy-Item -LiteralPath $payloadApp -Destination (Join-Path $stageFull "app") -Recurse
    Copy-Item -LiteralPath $payloadMigration -Destination (Join-Path $stageFull "migration") -Recurse
    Copy-Item -LiteralPath $payloadSource -Destination (Join-Path $stageFull "src") -Recurse
    Copy-Item -LiteralPath (Join-Path $packageRoot "Uninstall-V2.ps1") -Destination (Join-Path $stageFull "Uninstall-V2.ps1")
    foreach ($notice in @("THIRD_PARTY_NOTICES.txt", "licenses", "sbom.cdx.json")) {
        Copy-Item -LiteralPath (Join-Path $packageRoot $notice) -Destination (Join-Path $stageFull $notice) -Recurse
    }
    [IO.Directory]::Move($stageFull, $installFull)
    $published = $true
    New-Item -ItemType Directory -Path $startMenuFull -Force | Out-Null
    New-Item -ItemType Directory -Path $desktopFull -Force | Out-Null

    $shell = New-Object -ComObject WScript.Shell
    try {
        $links = @(
            @{ path = $shortcutPaths[0]; target = (Join-Path $installFull "app/ZhangdengV2.exe"); description = "掌灯 V2" },
            @{ path = $shortcutPaths[1]; target = (Join-Path $installFull "migration/MigrationWizard.exe"); description = "掌灯 V2 旧版资料迁移向导" },
            @{ path = $shortcutPaths[2]; target = (Join-Path $installFull "app/ZhangdengV2.exe"); description = "掌灯 V2" }
        )
        foreach ($link in $links) {
            $shortcut = $shell.CreateShortcut($link.path)
            try {
                $shortcut.TargetPath = $link.target
                $shortcut.WorkingDirectory = Split-Path -Parent $link.target
                $shortcut.Description = $link.description
                $shortcut.IconLocation = "$($link.target),0"
                $shortcut.Save()
            }
            finally {
                if ($shortcut) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut) }
            }
        }
    }
    finally {
        if ($shell) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell) }
    }
}
catch {
    if ($published) {
        Write-Warning "程序文件已安装，但快捷方式创建未完成。个人资料未更改，请检查程序目录：$installFull"
    } else {
        Write-Warning "安装未发布；个人资料及已有安装未更改。为便于诊断，本次暂存目录已保留：$stageFull。请核对该目录身份后再手动处理；不要删除已有安装或个人资料。"
    }
    throw
}

Write-Host "已为当前 Windows 用户安装掌灯：$installFull"
Write-Host "已创建开始菜单和桌面快捷方式。现有个人资料未读取或更改。"
