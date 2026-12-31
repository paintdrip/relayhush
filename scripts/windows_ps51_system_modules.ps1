# Canonical Windows PowerShell modules, never a user/PowerShell 7 module fallback.
param([switch]$ReportCommands)
if($PSVersionTable.PSEdition -cne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or [IntPtr]::Size -ne 8){throw 'Exact x64 Windows PowerShell 5.1 required'}
$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')
foreach($rhModule in @('Microsoft.PowerShell.Utility','Microsoft.PowerShell.Management')){
    $rhManifest=[IO.Path]::Combine($PSHOME,'Modules',$rhModule,($rhModule+'.psd1'))
    if(![IO.File]::Exists($rhManifest)){throw 'Canonical Windows PowerShell module manifest absent'}
    Import-Module -Name $rhManifest -Force -ErrorAction Stop
}

# Check what a bare invocation resolves to, before hashing even the inert file.
# Filtering Get-Command by type could hide an alias taking precedence.
function Assert-RelayhushSystemFileHash {
    $utility = 'Microsoft.PowerShell.Utility'
    $base = [IO.Path]::Combine($PSHOME, 'Modules', $utility, $utility)
    $command = Microsoft.PowerShell.Core\Get-Command -Name Get-FileHash -ErrorAction Stop
    if ($command.ModuleName -cne $utility -or !$command.Module -or
        $command.Module.Path -ine ($base + '.psd1') -or
        ($command.CommandType -ne 'Cmdlet' -and
         !($command.CommandType -eq 'Function' -and $command.ScriptBlock.File -ieq ($base + '.psm1')))) {
        throw 'Get-FileHash provenance mismatch'
    }
}

# The preflight and the held media child resolve the same host commands.
function Assert-RelayhushHostCommands {
    $groups = [ordered]@{
        'Microsoft.PowerShell.Utility' = @('Get-FileHash','ConvertFrom-Json','ConvertTo-Json','Add-Type',
            'Write-Output','Start-Sleep','Select-Object','Sort-Object','Compare-Object')
        'Microsoft.PowerShell.Management' = @('Get-Item','Resolve-Path','Test-Path','Get-Service','Start-Service',
            'Wait-Process','New-Item','Remove-Item','Copy-Item','Get-Content','Split-Path','Join-Path','Set-Content')
        'Microsoft.PowerShell.Core' = @('Where-Object','ForEach-Object','Get-Command','Out-Null')
    }
    foreach ($module in $groups.Keys) {
        $manifest = [IO.Path]::Combine($PSHOME, 'Modules', $module, ($module + '.psd1'))
        foreach ($name in $groups[$module]) {
            if ($ReportCommands) { [Console]::WriteLine('RH_PS_CMD ' + $name) }
            if ($name -ceq 'Get-FileHash') {
                Assert-RelayhushSystemFileHash
                continue
            }
            $cmd = Microsoft.PowerShell.Core\Get-Command -Name $name -ErrorAction Stop
            if ($cmd.CommandType -ne 'Cmdlet' -or $cmd.ModuleName -cne $module -or
                ($module -cne 'Microsoft.PowerShell.Core' -and (!$cmd.Module -or $cmd.Module.Path -ine $manifest))) {
                throw 'Windows PowerShell system cmdlet provenance mismatch'
            }
        }
    }
}
Assert-RelayhushHostCommands
