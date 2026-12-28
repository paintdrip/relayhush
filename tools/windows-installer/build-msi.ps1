# Maintainer-only build; not run by an end user. No network or tool acquisition.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Source,
      [Parameter(Mandatory)][string]$Output)
$ErrorActionPreference = 'Stop'
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$outputPath = [IO.Path]::GetFullPath($Output)
if ((Test-Path -LiteralPath $outputPath) -or [IO.Path]::GetExtension($outputPath) -ne '.msi') { throw 'Output must be a fresh .msi file' }
# Only the image-provided exact WiX toolset, never the PATH or a download.
$wix = Join-Path ${env:ProgramFiles(x86)} 'WiX Toolset v3.14\bin'
$toolLock = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'wix-toolchain-lock.json') -Raw | ConvertFrom-Json
foreach ($file in @('candle.exe','light.exe','WixUIExtension.dll')) {
    $path = Join-Path $wix $file
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Pinned hosted WiX tool missing: $file" }
    $v = (Get-Item -LiteralPath $path).VersionInfo
    if ($v.FileVersion -notmatch '^3\.14\.1\.8722(?:\s|$)') { throw "Unreviewed WiX $file version: $($v.FileVersion)" }
    $digest = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($digest -cne $toolLock.sha256.$file) { throw "Pinned hosted WiX $file hash mismatch; review the new toolchain" }
    Write-Host "$file version=$($v.FileVersion) SHA256=$digest"
}
$obj = [IO.Path]::ChangeExtension($outputPath, '.wixobj')
if (Test-Path -LiteralPath $obj) { throw 'Refusing to overwrite installer object' }
& (Join-Path $wix 'candle.exe') -nologo -arch x64 -out $obj $sourcePath
if ($LASTEXITCODE) { throw "WiX candle exited $LASTEXITCODE" }
& (Join-Path $wix 'light.exe') -nologo -ext (Join-Path $wix 'WixUIExtension.dll') -cultures:en-us -out $outputPath $obj
if ($LASTEXITCODE -or !(Test-Path -LiteralPath $outputPath -PathType Leaf)) { throw "WiX light failed ($LASTEXITCODE)" }
Write-Host "LOCAL INSTALLER SHA256 $((Get-FileHash -LiteralPath $outputPath -Algorithm SHA256).Hash)"
