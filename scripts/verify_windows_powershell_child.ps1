# Inert exact Windows PowerShell prerequisite. No container, network or native media.
param([Parameter(Mandatory=$true)][string]$ProbeFile,[Parameter(Mandatory=$true)][string]$ExpectedSha256,[switch]$LegacyAmbient)
$ErrorActionPreference='Stop'
if($PSVersionTable.PSEdition -cne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or [IntPtr]::Size -ne 8){throw 'Exact x64 Windows PowerShell 5.1 required'}
if(!$LegacyAmbient){
    [Console]::WriteLine('RH_PS_STAGE explicit-system-import')
    . ([IO.Path]::Combine($PSScriptRoot,'windows_ps51_system_modules.ps1')) -ReportCommands
}
[Console]::WriteLine('RH_PS_STAGE inert-Get-FileHash')
try {
    $actual = (Get-FileHash -LiteralPath $ProbeFile -Algorithm SHA256).Hash
} catch [System.Management.Automation.CommandNotFoundException] {
    if ($_.Exception.CommandName -ceq 'Get-FileHash') { [Console]::WriteLine('RH_PS_MISSING Get-FileHash') }
    throw
}
if ($ExpectedSha256 -notmatch '^[a-f0-9]{64}$' -or $actual -ine $ExpectedSha256) {throw 'Inert SHA-256 provider mismatch'}
if ($LegacyAmbient) {return}
Write-Output 'WINDOWS_POWERSHELL_HOST_PRECHECK_PASS x64-5.1 system-modules actual-inert-sha256'
