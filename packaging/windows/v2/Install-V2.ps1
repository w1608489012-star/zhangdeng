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

if ($env:OS -ne "Windows_NT") { throw "This setup package is for Windows only." }
if ($installLeaf -ne "ZhangdengV2" -or $installFull -eq [IO.Path]::GetPathRoot($installFull)) {
    throw "The per-user installation location is invalid; no files were copied."
}
if ((-not (Test-Path -LiteralPath $appExe -PathType Leaf)) -or (-not (Test-Path -LiteralPath $migrationExe -PathType Leaf))) {
    throw "Package payload is incomplete; no install was started."
}
if (-not (Test-Path -LiteralPath (Join-Path $payloadSource "super_brain/storage.py") -PathType Leaf)) {
    throw "Inherited local engine payload is incomplete; no install was started."
}
if (Test-Path -LiteralPath $installFull) {
    throw "Install destination already exists; refusing to overwrite or merge: $installFull"
}
$startMenuFull = [IO.Path]::GetFullPath((Join-Path $env:APPDATA "Microsoft/Windows/Start Menu/Programs/掌灯 V2"))
$desktopFull = [IO.Path]::GetFullPath([Environment]::GetFolderPath("Desktop"))
$shortcutPaths = @(
    (Join-Path $startMenuFull "掌灯 V2.lnk"),
    (Join-Path $startMenuFull "迁移旧版资料.lnk"),
    (Join-Path $desktopFull "掌灯 V2.lnk")
)
if ($shortcutPaths | Where-Object { Test-Path -LiteralPath $_ }) {
    throw "A shortcut with the same name already exists; refusing to overwrite it."
}

New-Item -ItemType Directory -Path $installFull | Out-Null
try {
    Copy-Item -LiteralPath $payloadApp -Destination (Join-Path $installFull "app") -Recurse
    Copy-Item -LiteralPath $payloadMigration -Destination (Join-Path $installFull "migration") -Recurse
    Copy-Item -LiteralPath $payloadSource -Destination (Join-Path $installFull "src") -Recurse
    Copy-Item -LiteralPath (Join-Path $packageRoot "Uninstall-V2.ps1") -Destination (Join-Path $installFull "Uninstall-V2.ps1")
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
    Write-Error "Installation stopped. No profile data was changed. Review the newly created user-space folder before retrying: $installFull"
    throw
}

Write-Host "Installed for the current Windows user: $installFull"
Write-Host "Created Start Menu and Desktop shortcuts. Existing V2 profile data was not read or changed."
