param(
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$ResultsDirectory,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$BundleCommit,
    [Parameter(Mandatory=$true)][string[]]$Scopes
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$runner = Join-Path $repo 'tools/test_runner.py'
$summaryTool = Join-Path $repo 'tools/windows_acceptance_summary.py'
$resultsRoot = Join-Path ([System.IO.Path]::GetFullPath($ResultsDirectory)) $BundleCommit.ToLowerInvariant()
New-Item -ItemType Directory -Force -Path $resultsRoot | Out-Null
$seen = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)
$resultFiles = [System.Collections.Generic.List[string]]::new()

foreach ($scope in $Scopes) {
    if (-not $seen.Add($scope)) { throw "Duplicate scope requested: $scope" }
    $base = Join-Path $resultsRoot $scope
    $stdoutPath = "$base.stdout.json"
    $stderrPath = "$base.stderr.log"
    $recordPath = "$base.result.json"
    if (Test-Path -LiteralPath $recordPath) {
        try {
            $priorRaw = (Get-Content -LiteralPath $recordPath -Raw -Encoding UTF8).TrimStart([char]0xFEFF)
            $prior = $priorRaw | ConvertFrom-Json -ErrorAction Stop
            if ($prior.status -eq 'PASS' -and $prior.bundle_commit -eq $BundleCommit) {
                $resultFiles.Add($recordPath)
                continue
            }
        } catch {
            # An unreadable old record is never treated as a passing result.
        }
    }
    $started = [DateTimeOffset]::UtcNow
    $launchError = $null
    $processExitCode = $null
    try {
        $argumentLine = '"{0}" run "{1}"' -f $runner, $scope
        $process = Start-Process -FilePath $Python `
            -ArgumentList $argumentLine `
            -WorkingDirectory $repo -PassThru -Wait -RedirectStandardOutput $stdoutPath `
            -RedirectStandardError $stderrPath
        $process.WaitForExit()
        $process.Refresh()
        if ($null -eq $process.ExitCode) { throw 'Child process terminated without a readable ExitCode.' }
        $processExitCode = [int]$process.ExitCode
    } catch {
        $launchError = $_.Exception.GetType().Name
    }

    $runnerResult = $null
    if (-not $launchError) {
        try {
            $raw = Get-Content -LiteralPath $stdoutPath -Raw -Encoding UTF8
            $raw = $raw.TrimStart([char]0xFEFF)
            $runnerResult = $raw | ConvertFrom-Json -ErrorAction Stop
            if (-not $runnerResult.status) { throw 'Runner JSON has no status.' }
        } catch {
            $launchError = 'InvalidRunnerJson'
        }
    }
    $status = if ($launchError) { 'ERROR' } else { ([string]$runnerResult.status).ToUpperInvariant() }
    if ($status -notin @('PASS','FAIL','BLOCKED','SKIP')) { $status = 'ERROR' }
    $record = [ordered]@{
        scope = $scope
        bundle_commit = $BundleCommit
        status = $status
        runner_status = if ($runnerResult) { $runnerResult.status } else { $null }
        runner_exit_code = if ($runnerResult -and $runnerResult.PSObject.Properties.Name -contains 'exit_code') { $runnerResult.exit_code } else { $null }
        process_exit_code = $processExitCode
        started_utc = $started.ToString('o')
        completed_utc = [DateTimeOffset]::UtcNow.ToString('o')
        launch_error = $launchError
        runner_summary = $runnerResult
        stderr_file = [System.IO.Path]::GetFileName($stderrPath)
    }
    $record | ConvertTo-Json -Depth 40 | Set-Content -LiteralPath $recordPath -Encoding UTF8
    $resultFiles.Add($recordPath)
}

& $Python $summaryTool @resultFiles
exit $LASTEXITCODE
