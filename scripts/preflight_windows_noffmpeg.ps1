# Read-only hosted runner capacity report. Does not install, delete, sync or build anything.
param([int]$MinimumGiB = 60)
$ErrorActionPreference = 'Stop'
if ($MinimumGiB -lt 60) { throw 'No-FFmpeg preflight requires >=60 GiB engineering reserve.' }
if ([string]::IsNullOrWhiteSpace($env:GITHUB_WORKSPACE) -or [string]::IsNullOrWhiteSpace($env:RUNNER_TEMP)) { throw 'Hosted runner workspace and temp are required.' }
function Get-AvailableGiB([string]$Path) {
    $root = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($Path))
    $drive = [System.IO.DriveInfo]::new($root)
    if (-not $drive.IsReady) { throw 'Runner disk unavailable.' }
    return [math]::Floor($drive.AvailableFreeSpace / 1GB)
}
$workspaceGiB = Get-AvailableGiB $env:GITHUB_WORKSPACE
$tempGiB = Get-AvailableGiB $env:RUNNER_TEMP
Write-Host "NOFFMPEG_PREFLIGHT_WORKSPACE_FREE_GIB=$workspaceGiB"
Write-Host "NOFFMPEG_PREFLIGHT_TEMP_FREE_GIB=$tempGiB"
Write-Host "NOFFMPEG_PREFLIGHT_LOGICAL_CPU=$([Environment]::ProcessorCount)"
$memory = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
Write-Host "NOFFMPEG_PREFLIGHT_RAM_GIB=$([math]::Floor($memory / 1GB))"
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf)) { throw 'NOFFMPEG_PREFLIGHT_VSWHERE_MISSING' }
$vsVersion = & $vswhere -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion
if ($LASTEXITCODE -ne 0 -or -not $vsVersion) { throw 'NOFFMPEG_PREFLIGHT_VS2022_CPP_MISSING' }
Write-Host "NOFFMPEG_PREFLIGHT_VS2022=$vsVersion"
$sdkInclude = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\Include'
$sdk = @(Get-ChildItem -LiteralPath $sdkInclude -Directory | Where-Object {
    (Test-Path (Join-Path $_.FullName 'um\Windows.h')) -and (Test-Path (Join-Path $_.FullName 'ucrt\stdio.h'))
} | Select-Object -ExpandProperty Name | Sort-Object)
if ($sdk.Count -eq 0) { throw 'NOFFMPEG_PREFLIGHT_WINDOWS_SDK_MISSING' }
Write-Host "NOFFMPEG_PREFLIGHT_WINDOWS_SDK=$($sdk -join ',')"
# Do not invoke rustc via rustup's auto-installing proxy. Listing existing toolchains
# is enough for the preflight and cannot trigger a toolchain install.
if (Get-Command rustup -ErrorAction SilentlyContinue) { & rustup toolchain list } else { Write-Host 'NOFFMPEG_PREFLIGHT_RUSTUP_NOT_INSTALLED' }
if ($workspaceGiB -lt $MinimumGiB -or $tempGiB -lt 8) { throw 'NOFFMPEG_PREFLIGHT_DISK_INSUFFICIENT; no build attempted' }
Write-Host 'NOFFMPEG_PREFLIGHT_CAPACITY_CANDIDATE_ONLY; no build attempted'
