[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "High")]
param(
    [Parameter(Mandatory = $true)]
    [string]$TestRoot
)

$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT") { throw "此清理脚本只可在 Windows 运行。" }
$tempRoot = [System.IO.Path]::GetFullPath($env:TEMP).TrimEnd('\') + '\'
$resolved = [System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $TestRoot).Path)
$resolvedWithSlash = $resolved.TrimEnd('\') + '\'
if (-not $resolvedWithSlash.StartsWith($tempRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "只允许清理 TEMP 目录内本脚本创建的 G6A 沙箱。"
}
if ((Split-Path -Leaf $resolved) -notmatch '^SuperBrain-G6A-[0-9a-fA-F]{32}$') {
    throw "目录名称不是 G6A 隔离测试目录。"
}
$rootItem = Get-Item -LiteralPath $resolved -Force
if (($rootItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "测试根目录是重解析点，拒绝删除。"
}
$marker = Join-Path $resolved ".superbrain-g6a-test-owned"
$expected = "SB-008B-G6A isolated synthetic test data; not user production data.`n"
if (-not (Test-Path -LiteralPath $marker -PathType Leaf)) {
    throw "未找到 G6A 测试标记，拒绝删除。"
}
$markerItem = Get-Item -LiteralPath $marker -Force
if (($markerItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "测试标记是重解析点，拒绝读取或删除。"
}
if ([System.IO.File]::ReadAllText($marker, [System.Text.Encoding]::UTF8) -cne $expected) {
    throw "G6A 测试标记不匹配，拒绝删除。"
}
$pending = [System.Collections.Generic.Stack[object]]::new()
$pending.Push([pscustomobject]@{ Path = $resolved; Depth = 0 })
$itemCount = 0
$totalBytes = [long]0
while ($pending.Count -gt 0) {
    $current = $pending.Pop()
    if ($current.Depth -gt 32) { throw "测试目录深度超过 32 层；拒绝递归删除。" }
    foreach ($child in Get-ChildItem -LiteralPath $current.Path -Force -ErrorAction Stop) {
        $itemCount += 1
        if ($itemCount -gt 10000) { throw "测试目录项目数超过 10000；拒绝递归删除。" }
        if (($child.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "测试目录内发现重解析点，拒绝递归删除。"
        }
        if ($child.PSIsContainer) {
            $pending.Push([pscustomobject]@{ Path = $child.FullName; Depth = $current.Depth + 1 })
        }
        else {
            $totalBytes += [long]$child.Length
            if ($totalBytes -gt 5368709120) { throw "测试目录总文件量超过 5 GiB；拒绝递归删除。" }
        }
    }
}

if ($PSCmdlet.ShouldProcess($resolved, "删除已标记的 G6A 合成测试数据")) {
    Remove-Item -LiteralPath $resolved -Recurse -Force
    Write-Host "已删除经标记且位于 TEMP 内的 G6A 合成测试目录。"
}
