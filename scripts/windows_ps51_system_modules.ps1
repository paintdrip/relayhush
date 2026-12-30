# Canonical Windows PowerShell modules, never a user/PowerShell 7 module fallback.
if($PSVersionTable.PSEdition -cne 'Desktop' -or $PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or [IntPtr]::Size -ne 8){throw 'Exact x64 Windows PowerShell 5.1 required'}
foreach($rhModule in @('Microsoft.PowerShell.Utility','Microsoft.PowerShell.Management')){
    $rhManifest=[IO.Path]::Combine($PSHOME,'Modules',$rhModule,($rhModule+'.psd1'))
    if(![IO.File]::Exists($rhManifest)){throw 'Canonical Windows PowerShell module manifest absent'}
    Import-Module -Name $rhManifest -Force -ErrorAction Stop
}
