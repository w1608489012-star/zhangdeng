[CmdletBinding()]
param(
    [switch]$QueryNvidiaSmi
)

# Read-only preflight for a user-reviewed OpenClaw assessment.
# No files, services, settings, firewall rules, or listening ports are created.
# Only the fixed loopback GET /api/v1/models request is made, and only when requested service is reachable.

$ErrorActionPreference = 'SilentlyContinue'

$computer = Get-CimInstance Win32_ComputerSystem
$processor = Get-CimInstance Win32_Processor | Select-Object -First 1
$operatingSystem = Get-CimInstance Win32_OperatingSystem
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'" | Select-Object -First 1

$gpuRows = @()
try {
    $gpuRows = @(Get-CimInstance Win32_VideoController | ForEach-Object {
        [pscustomobject]@{
            Name = $_.Name
            AdapterMemoryMiB = if ($_.AdapterRAM) { [math]::Round($_.AdapterRAM / 1MB, 0) } else { $null }
        }
    })
} catch { }

$featureStates = @()
if (Get-Command Get-WindowsOptionalFeature -ErrorAction SilentlyContinue) {
    foreach ($featureName in @('Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform')) {
        try {
            $feature = Get-WindowsOptionalFeature -Online -FeatureName $featureName -ErrorAction Stop
            $featureStates += [pscustomobject]@{ Feature = $featureName; State = [string]$feature.State }
        } catch {
            $featureStates += [pscustomobject]@{ Feature = $featureName; State = 'unknown (read-only query unavailable)' }
        }
    }
} else {
    $featureStates = @(
        [pscustomobject]@{ Feature = 'Microsoft-Windows-Subsystem-Linux'; State = 'unknown (query command unavailable)' },
        [pscustomobject]@{ Feature = 'VirtualMachinePlatform'; State = 'unknown (query command unavailable)' }
    )
}

$wslQuery = [pscustomobject]@{ Available = $false; DistroListQuery = 'unknown'; ExitCode = $null }
$wslCommand = Get-Command wsl.exe -ErrorAction SilentlyContinue
if ($wslCommand) {
    try {
        # Listing is read-only and does not start a distribution. Output names are discarded.
        $null = & $wslCommand.Source --list --quiet 2>$null
        $wslExitCode = $LASTEXITCODE
        $wslQuery = [pscustomobject]@{
            Available = ($wslExitCode -eq 0)
            DistroListQuery = if ($wslExitCode -eq 0) { 'completed; names omitted' } else { 'failed or no distro confirmed' }
            ExitCode = $wslExitCode
        }
    } catch {
        $wslQuery = [pscustomobject]@{ Available = $true; DistroListQuery = 'unknown (query failed)'; ExitCode = $null }
    }
}

$nodeVersion = 'not found'
$nodeCommand = Get-Command node -ErrorAction SilentlyContinue
if ($nodeCommand -and $nodeCommand.CommandType -eq 'Application') {
    try { $nodeVersion = (& $nodeCommand.Source --version 2>$null | Select-Object -First 1) } catch { $nodeVersion = 'present; version query failed' }
}

$openClawPresent = [bool](Get-Command openclaw -ErrorAction SilentlyContinue)

$tcpReachable = $false
$tcpClient = $null
try {
    $tcpClient = New-Object System.Net.Sockets.TcpClient
    $connectTask = $tcpClient.ConnectAsync('127.0.0.1', 1234)
    $tcpReachable = $connectTask.Wait(1500) -and $tcpClient.Connected
} catch { $tcpReachable = $false } finally {
    if ($tcpClient) { $tcpClient.Dispose() }
}

$modelCheck = [pscustomobject]@{
    Status = if ($tcpReachable) { 'TCP reachable; GET not yet checked' } else { 'unavailable' }
    ExpectedModelFound = $false
    ModelKey = $null
    AdvertisedMaximumContext = $null
    ToolTrained = $null
    LoadedInstanceCount = $null
    LoadedContextLengths = @()
}

if ($tcpReachable) {
    $handler = $null
    $client = $null
    try {
        $handler = New-Object System.Net.Http.HttpClientHandler
        $handler.UseProxy = $false
        $client = New-Object System.Net.Http.HttpClient($handler)
        $client.Timeout = [TimeSpan]::FromSeconds(3)
        # Fixed loopback metadata GET only: no completion or prompt is sent.
        $body = $client.GetStringAsync('http://127.0.0.1:1234/api/v1/models').GetAwaiter().GetResult()
        $catalog = $body | ConvertFrom-Json
        $entry = $catalog.models | Where-Object { $_.key -eq 'qwen3.5-4b' -or $_.key -match '/qwen3\.5-4b$' } | Select-Object -First 1
        if ($entry) {
            $loadedInstances = @($entry.loaded_instances)
            $loadedContexts = @($loadedInstances | ForEach-Object { $_.config.context_length } | Where-Object { $null -ne $_ })
            $toolTrained = $null
            if ($null -ne $entry.capabilities) { $toolTrained = $entry.capabilities.trained_for_tool_use }
            $modelCheck = [pscustomobject]@{
                Status = 'GET /api/v1/models succeeded'
                ExpectedModelFound = $true
                ModelKey = $entry.key
                AdvertisedMaximumContext = $entry.max_context_length
                ToolTrained = $toolTrained
                LoadedInstanceCount = $loadedInstances.Count
                LoadedContextLengths = $loadedContexts
            }
        } else {
            $modelCheck.Status = 'GET succeeded; expected model key not found'
        }
    } catch {
        $modelCheck.Status = 'GET failed or response shape unknown'
    } finally {
        if ($client) { $client.Dispose() }
        if ($handler) { $handler.Dispose() }
    }
}

$listenerWorkingSetMiB = $null
try {
    $owners = @(Get-NetTCPConnection -State Listen -LocalPort 1234 -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique)
    if ($owners.Count -gt 0) {
        $bytes = 0.0
        foreach ($owner in $owners) {
            try { $bytes += (Get-Process -Id ([int]$owner) -ErrorAction Stop).WorkingSet64 } catch { }
        }
        if ($bytes -gt 0) { $listenerWorkingSetMiB = [math]::Round($bytes / 1MB, 0) }
    }
} catch { }

$nvidiaMemory = 'not queried (use -QueryNvidiaSmi to run the fixed read-only query)'
if ($QueryNvidiaSmi) {
    $nvidiaCommand = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
    if ($nvidiaCommand) {
        try {
            $line = & $nvidiaCommand.Source --query-gpu=memory.total,memory.used,utilization.gpu --format=csv,noheader,nounits 2>$null | Select-Object -First 1
            if ($line) { $nvidiaMemory = [string]$line }
        } catch { $nvidiaMemory = 'query failed' }
    } else {
        $nvidiaMemory = 'nvidia-smi not found; no installation attempted'
    }
}

$result = [pscustomobject]@{
    ReadOnlyNotice = 'No files or settings changed; no prompt/inference sent; no result uploaded.'
    Host = [pscustomobject]@{
        Manufacturer = $computer.Manufacturer
        Model = $computer.Model
        OS = $operatingSystem.Caption
        OSVersion = $operatingSystem.Version
        OSArchitecture = $operatingSystem.OSArchitecture
        CPU = $processor.Name
        PhysicalMemoryGiB = if ($computer.TotalPhysicalMemory) { [math]::Round($computer.TotalPhysicalMemory / 1GB, 1) } else { $null }
        AvailableMemoryGiB = if ($operatingSystem.FreePhysicalMemory) { [math]::Round($operatingSystem.FreePhysicalMemory / 1MB, 2) } else { $null }
        GPUs = $gpuRows
        HypervisorPresent = $computer.HypervisorPresent
        CpuVirtualizationFirmwareEnabled = $processor.VirtualizationFirmwareEnabled
        CpuSLAT = $processor.SecondLevelAddressTranslationExtensions
    }
    CDrive = [pscustomobject]@{
        TotalGiB = if ($disk.Size) { [math]::Round($disk.Size / 1GB, 1) } else { $null }
        FreeGiB = if ($disk.FreeSpace) { [math]::Round($disk.FreeSpace / 1GB, 1) } else { $null }
    }
    WindowsFeatureStates = $featureStates
    WSLReadOnlyStatus = $wslQuery
    NodeVersion = $nodeVersion
    OpenClawCommandPresent = $openClawPresent
    LMStudioListenerWorkingSetMiB = $listenerWorkingSetMiB
    LMStudio = [pscustomobject]@{
        LoopbackTcp1234Reachable = $tcpReachable
        ModelMetadata = $modelCheck
    }
    NvidiaSmiMemoryCsv = $nvidiaMemory
} 

$result | ConvertTo-Json -Depth 6
