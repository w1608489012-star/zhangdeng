# Safe preflight. Default is read-only tool inventory; no install, no network, no V1 access.
# Option: -RunContracts executes ONLY memory-only model contract tests and stores logs under this lab.
param([switch]$RunContracts,[switch]$RunSourceBuilds)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Lab = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RunDir = Join-Path $Lab ('evidence\windows_validation_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -Path $RunDir -ItemType Directory -Force | Out-Null
$Inventory = [ordered]@{ Timestamp=(Get-Date).ToString('o');Computer=$env:COMPUTERNAME; Windows=$([Environment]::OSVersion.VersionString); Arch=$env:PROCESSOR_ARCHITECTURE; Pwsh=$PSVersionTable.PSVersion.ToString(); Lab=$Lab; Tools=@{}; Runs=@{}; Note='NO V1 touched; do not confuse compilation with GUI UAT.' }
$Names=@('python','node','npm','tsc','dotnet','cargo','rustc')
foreach($name in $Names){
  $cmd=Get-Command $name -ErrorAction SilentlyContinue
  if($null -eq $cmd){$Inventory.Tools[$name]='MISSING'}else{$Inventory.Tools[$name]=$cmd.Source}
}
function Record-Command([string]$Name,[string]$Exe,[string[]]$CliArgs,[string]$LogFile){
  try{
    $lines = & $Exe @CliArgs 2> ($LogFile + ".stderr.txt")
    $lines | Out-File -LiteralPath $LogFile -Encoding utf8
    if($LASTEXITCODE -eq 0){$Inventory.Runs[$Name]='PASS'}else{$Inventory.Runs[$Name]="FAIL exit=$LASTEXITCODE"}
  }catch{
    $Inventory.Runs[$Name]='FAIL: '+$_.Exception.Message
    $_ | Out-File -LiteralPath $LogFile -Encoding utf8
  }
}
$Py = Get-Command python -ErrorAction SilentlyContinue
$Node = Get-Command node -ErrorAction SilentlyContinue
$Dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
$Npm = Get-Command npm -ErrorAction SilentlyContinue
$Cargo = Get-Command cargo -ErrorAction SilentlyContinue
if($RunContracts){
  if($Py){Record-Command 'PythonContract' $Py.Source @((Join-Path $Lab 'tools\run_python_contract.py')) (Join-Path $RunDir 'python_contract.json')}
  else{$Inventory.Runs['PythonContract']='NOT RUN - python missing'}
  if($Node){Record-Command 'TypeScriptContract' $Node.Source @((Join-Path $Lab 'tools\run_typescript_contract.cjs')) (Join-Path $RunDir 'typescript_contract.json')}
  else{$Inventory.Runs['TypeScriptContract']='NOT RUN - node missing'}
  if($Dotnet){
    $Project = Join-Path $Lab 'winui3_net10\ContractRunner\ContractRunner.csproj'
    $Assets = Join-Path $Lab 'winui3_net10\ContractRunner\obj\project.assets.json'
    if(Test-Path $Assets){
      Record-Command 'CSharpCompile' $Dotnet.Source @('build',$Project,'--no-restore','--verbosity','quiet') (Join-Path $RunDir 'csharp_build.log')
      if($Inventory.Runs['CSharpCompile'] -eq 'PASS'){
        $Dll=Join-Path $Lab 'winui3_net10\ContractRunner\bin\Debug\net10.0\ContractRunner.dll'
        Record-Command 'CSharpContract' $Dotnet.Source @($Dll) (Join-Path $RunDir 'csharp_contract.json')
      }
    }
    else{$Inventory.Runs['CSharpContract']='NOT RUN - run dotnet restore ContractRunner.csproj explicitly first'}
  }else{$Inventory.Runs['CSharpContract']='NOT RUN - dotnet missing'}
  if($Py -and $Node -and $Inventory.Runs['PythonContract'] -eq 'PASS' -and $Inventory.Runs['TypeScriptContract'] -eq 'PASS'){
    $compare=@((Join-Path $Lab 'tools\compare_snapshots.py'), (Join-Path $RunDir 'python_contract.json'),(Join-Path $RunDir 'typescript_contract.json'))
    if($Inventory.Runs['CSharpContract'] -eq 'PASS'){$compare+= (Join-Path $RunDir 'csharp_contract.json')}
    Record-Command 'SnapshotParity' $Py.Source $compare (Join-Path $RunDir 'parity.log')
  }
}
if($RunSourceBuilds){
  $QtOk=$false
  if($Py){try{$null=& $Py.Source -c 'import PySide6; print(PySide6.__version__)' 2>&1;$QtOk=($LASTEXITCODE -eq 0)}catch{$QtOk=$false}}
  if($QtOk){$Inventory.Runs['QtImport']='PASS - Python can import PySide6'}else{$Inventory.Runs['QtImport']='NOT RUN - PySide6 not available'}
  $WinUiProject = Join-Path $Lab 'winui3_net10\ZhangdengArchLab.csproj'
  $WinUiAssets=Join-Path $Lab 'winui3_net10\obj\project.assets.json'
  if($Dotnet -and (Test-Path $WinUiAssets)){
    Record-Command 'WinUIBuildNoRestore' $Dotnet.Source @('build',$WinUiProject,'-p:Platform=x64','--no-restore','-c','Debug') (Join-Path $RunDir 'winui_build.log')
  }else{$Inventory.Runs['WinUIBuildNoRestore']='NOT RUN - dotnet or restored package assets missing'}
  $NodeModules=Join-Path $Lab 'tauri_rust_ts\node_modules'
  if($Npm -and (Test-Path $NodeModules)){
    Record-Command 'TauriFrontendBuild' $Npm.Source @('--prefix',(Join-Path $Lab 'tauri_rust_ts'),'run','build') (Join-Path $RunDir 'tauri_frontend.log')
  }else{$Inventory.Runs['TauriFrontendBuild']='NOT RUN - npm or local node_modules missing'}
  if($Cargo){$Inventory.Runs['RustTauriBuild']='NOT RUN - build only after explicit dependency restore; use cargo build --offline from src-tauri'}
  else{$Inventory.Runs['RustTauriBuild']='NOT RUN - cargo missing'}
}
$Inventory | ConvertTo-Json -Depth 5 | Out-File -LiteralPath (Join-Path $RunDir 'inventory.json') -Encoding utf8
$Inventory | ConvertTo-Json -Depth 5
Write-Host "Evidence dir: $RunDir"
Write-Host 'NO WINDOWS GUI/UAT was automatically launched. Perform manual GUI tests with WINDOWS_UAT.md.'
