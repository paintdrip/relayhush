# Inert exact Windows PowerShell prerequisite. No container, network or native media.
param([Parameter(Mandatory=$true)][string]$ProbeFile,[Parameter(Mandatory=$true)][string]$ExpectedSha256,[switch]$LegacyAmbient)
$ErrorActionPreference='Stop'
if($PSVersionTable.PSEdition -cne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or [IntPtr]::Size -ne 8){throw 'Exact x64 Windows PowerShell 5.1 required'}
if(!$LegacyAmbient){[Console]::WriteLine('RH_PS_STAGE explicit-system-import');. ([IO.Path]::Combine($PSScriptRoot,'windows_ps51_system_modules.ps1'))}
[Console]::WriteLine('RH_PS_STAGE inert-Get-FileHash')
if($ExpectedSha256 -notmatch '^[a-f0-9]{64}$' -or (Get-FileHash -LiteralPath $ProbeFile -Algorithm SHA256).Hash -ine $ExpectedSha256){throw 'Inert SHA-256 provider mismatch'}
$groups=@{'Microsoft.PowerShell.Utility'=@('Get-FileHash','ConvertFrom-Json','ConvertTo-Json','Add-Type','Write-Output','Start-Sleep','Select-Object');'Microsoft.PowerShell.Management'=@('Get-Item','Resolve-Path','Test-Path','Get-Service','Start-Service','Wait-Process','New-Item','Remove-Item','Copy-Item','Get-Content')}
foreach($module in $groups.Keys){
    $expectedRoot=$PSHOME.TrimEnd('\')+'\'
    foreach($name in $groups[$module]){
        [Console]::WriteLine('RH_PS_CMD '+$name)
        $cmd=Get-Command -Name $name -CommandType Cmdlet -ErrorAction Stop
        if($cmd.ModuleName -cne $module -or !$cmd.Module -or !$cmd.Module.Path.StartsWith($expectedRoot,[StringComparison]::OrdinalIgnoreCase)){throw 'Windows PowerShell system cmdlet module provenance mismatch'}
    }
}
foreach($name in @('Where-Object','ForEach-Object','Get-Command')){
    [Console]::WriteLine('RH_PS_CMD '+$name)
    if((Get-Command -Name $name -CommandType Cmdlet -ErrorAction Stop).ModuleName -cne 'Microsoft.PowerShell.Core'){throw 'Windows PowerShell core cmdlet provenance mismatch'}
}
Write-Output 'WINDOWS_POWERSHELL_HOST_PRECHECK_PASS x64-5.1 system-modules actual-inert-sha256'
